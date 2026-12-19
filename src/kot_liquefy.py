# kot_liquefy v0.1 — 法向方位场液化（LIQUEFY.md P1）
# 依 PAPERS.md：P-A1(变形传递)/P-A3(拉普拉斯平滑)/P-B3 式(7)(扩散权重 w(v))/
#              P-C1(法向局部标架)/P-C3(DRAPE 因子化, s 缩放)
# 设计: liquefy_research.md v2 (T1/T5) + liquefy_math.md M1-M4
#
# 场定义（对服装顶点 p）:
#   ① 投影  q, h = p 在 B_src 的法向方位（部位+带号偏距）           [M1]
#   ② 迁移  q' = Φ(q)：骨引导初始 + 拉普拉斯平滑 + 乳头锚           [M2/M3/M4]
#   ③ 重建  p' = q' + h·s(q')·n(q')                                [M1/M4]
# B1: SRC/DST 两侧显式；B2b: datablock 读、服装保留开键组合。
import bpy, sys, os, json, time
import numpy as np
from mathutils import Vector, Matrix
from mathutils import bvhtree
from mathutils import kdtree as mkdt

# ============ B1 配置区（一行换素体） ============
CONFIG = dict(
    SRC_BLEND=os.environ.get('LBT_DATA', '') + '\\hi1.blend',
    DST_BLEND=os.environ.get('LBT_DATA', '') + '\\aris.blend',
    SRC_BODY='00A_Body_Hina_Hi.006',      # 原素体（含蒙皮权重=部位划分）
    SRC_RIG='Armature.081',
    DST_BODY='006_Body_Aris_Mark2',       # 新素体
    DST_RIG='Armature.022',
    # 全套服装（SRC blend 侧件名；append 进场）
    GARMENTS=['01B_Jacket.003',   # 夹克 Low（P2 用最小件=手套，先留夹克做全套）
              '00K_Glove_Hi'],    # 手套 Hi（P1 干跑/P2 验证件）
    # 平滑/权重参数（P1 首跑值，风险账 #1/#5）
    PHI_SMOOTH_ROUNDS=20,     # v0.3：bug 修复后平滑终于可用——用它压服装位移场的骨域边界跳变
    PHI_SMOOTH_LAMBDA=0.5,    # 邻居均值式正确后恢复标准参数
    BONE_MIX_K=4,             # v0.4 W2：每顶点混合的近骨数
    BONE_MIX_SIGMA=0.02,      # v0.4 W2：距离衰减 σ=2cm
    WV_K=8,                   # w(v) 扩散权重：k 近素体顶点
    WV_SIGMA=0.03,            # 反距离高斯衰减 3cm
    S_BLEND=0.02,             # s(q') 分区过渡带 2cm（风险 #5）
    GLOBAL_SCALE=1.083,       # 全局层（body_diff_verified）
    # ---- 刚性簇（离体装饰件）处理：h 大的连通单元整体刚体变换，不逐点法向重建 ----
    # 实测定案（2026-10-26）：兔耳 h p50=48.8mm / 鞋 h p50=27.0mm / 袖扣 h p50=12.7mm
    # 逐点法向重建在头顶极点区把 172mm 高的耳朵沿径向撑平成 12mm（塌 93%）。
    # AGENTS.md S4：刚体位移烘进网格坐标，保持形状。
    RIGID_H_MM=10.0,          # |h| p50 超此值且连通域独立 → 按刚性簇处理
    RIGID_MIN_VERTS=20,       # 连通域最小顶点数（防碎片误判）
)
# 骨长比 s 分区表（bone_map_check 实测；离骨远区回落全局层）
S_BONES = {'センター': 1.07, '下半身': 1.08, '上半身': 1.01, '上半身2': 1.08,
           '首': 1.07, '頭': 1.07,
           '肩.L': 1.10, '肩.R': 1.10, '腕.L': 1.06, '腕.R': 1.06,
           'ひじ.L': 1.06, 'ひじ.R': 1.06, '手首.L': 1.07, '手首.R': 1.07,
           '足.L': 1.14, '足.R': 1.14, 'ひざ.L': 1.08, 'ひざ.R': 1.08,
           '足首.L': 0.99, '足首.R': 0.99}
DEFAULT_S = 1.083


def _verts(o):
    """B2b: datablock 读（evaluated 对 copy 数据块返回旧几何——F2-1）。"""
    vs = np.empty(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get('co', vs)
    return vs.reshape(-1, 3)


def _world(o, vs):
    M = np.array(o.matrix_world.to_3x3().transposed())
    return vs @ M + np.array(o.matrix_world.translation)


def _signed(bvh, Mi, M, pts, up=Vector((0, 1, 0))):
    """M1: 带号距离（BVH 面距 + Y 射线奇偶）。"""
    out = np.empty(len(pts))
    for i, p in enumerate(pts):
        pl = Mi @ Vector(p)
        loc, _n, _ix, dist = bvh.find_nearest(pl)
        if loc is None:
            out[i] = np.nan
            continue
        cnt, ro = 0, pl.copy()
        for _ in range(16):
            hit = bvh.ray_cast(ro, up)
            if hit[0] is None:
                break
            cnt += 1
            ro = hit[0] + up * 1e-6
        out[i] = -dist if (cnt % 2) else dist
    return out


class Liquefy:
    def __init__(self, cfg=None, verbose=True):
        self.cfg = dict(CONFIG, **(cfg or {}))
        self.verbose = verbose
        self.S = {}   # per-garment python-side store (bpy.Object 不吃动态属性)

    def log(self, *a):
        if self.verbose:
            print(*a)

    # ---------- SRC/DST 两侧装载（B1） ----------
    def load(self):
        c = self.cfg
        bpy.ops.wm.open_mainfile(filepath=c['DST_BLEND'])
        self.dst_body = bpy.data.objects[c['DST_BODY']]
        with bpy.data.libraries.load(c['SRC_BLEND'], link=False) as (src, dst):
            want = [n for n in src.objects if n in set(c['GARMENTS'] + [c['SRC_BODY']])]
            dst.objects = want
        for n in c['GARMENTS'] + [c['SRC_BODY']]:
            o = bpy.data.objects.get(n)
            if o and o.name not in bpy.context.scene.objects:
                bpy.context.scene.collection.objects.link(o)
        self.src_body = bpy.data.objects[c['SRC_BODY']]
        self.garments = [bpy.data.objects[n] for n in c['GARMENTS']
                         if bpy.data.objects.get(n)]
        # B2b: 身体副本剥光修改器归零键（素体 rest 态），服装保留作者开键
        self.src_bare = self._bare(self.src_body, 'LQ_src_body')
        self.dst_bare = self._bare(self.dst_body, 'LQ_dst_body')
        # 服装剥修改器前先记下 SRC 骨架（剥后 _rig_of 找不到）
        self.src_rig_obj = self._rig_of(self.src_body)
        self.dst_rig_obj = self._rig_of(self.dst_body)
        # 服装剥修改器（权重/键保留在原 datablock；解算只动几何）
        for g in self.garments:
            for m in list(g.modifiers):
                g.modifiers.remove(m)
        bpy.context.view_layer.update()
        self.log('[load] src=%dv dst=%dv garments=%d' %
                 (len(self.src_bare.data.vertices), len(self.dst_bare.data.vertices), len(self.garments)))

    def _bare(self, src, name):
        o = src.copy(); o.data = src.data.copy(); o.name = name
        bpy.context.scene.collection.objects.link(o)
        for m in list(o.modifiers):
            o.modifiers.remove(m)
        if o.data.shape_keys:
            for k in o.data.shape_keys.key_blocks:
                k.value = 0.0
        o.data.update()
        return o

    # ---------- 步① 法向方位采样（M1） ----------
    def sample(self):
        Vs = _world(self.src_bare, _verts(self.src_bare))
        bm = bvhtree.BVHTree.FromBMesh(_bm_from(self.src_bare))
        Ms = self.src_bare.matrix_world.copy(); Msi = Ms.inverted()
        self.BVH_src, self.Ms, self.Msi = bm, Ms, Msi
        self.Vs = Vs
        self.N = len(Vs)
        for g in self.garments:
            V = _world(g, _verts(g))
            h = np.empty(len(V)); q = np.empty((len(V), 3)); nrm = np.empty((len(V), 3))
            for i, p in enumerate(V):
                pl = self.Msi @ Vector(p)
                loc, n, _ix, _d = bm.find_nearest(pl)
                if loc is None:
                    h[i] = np.nan; q[i] = np.nan; nrm[i] = np.nan
                    continue
                qw = self.Ms @ loc
                nw = (self.Ms.to_3x3() @ n).normalized()
                q[i] = qw; nrm[i] = nw
                h[i] = float((Vector(p) - qw).dot(nw))   # 带号法向偏距（嵌肉<0）
            # Python 侧挂件（bpy.Object 不吃自定义属性——用类内字典）
            self.S.setdefault(g.name, {})['M1'] = dict(V=V, h=h, q=q, n=nrm)
            self.log('[sample] %-16s h p10/p50/p90 = %.1f/%.1f/%.1f mm (nan %d)' %
                     (g.name, *np.nanpercentile(h, [10, 50, 90]) * 1000, np.isnan(h).sum()))

    def _rig_of(self, mesh_obj):
        """diag_rigs 定案：DST 场景有同名残量骨架——必须按 ARMATURE 修改器指向找真 SRC 骨架。"""
        for m in mesh_obj.modifiers:
            if m.type == 'ARMATURE' and m.object:
                return m.object
        return mesh_obj.parent if (mesh_obj.parent and mesh_obj.parent.type == 'ARMATURE') else None

    # ---------- 步② Φ 构建：骨引导 + 平滑 + 锚（M2/M3/M4） ----------
    def build_phi(self):
        # 1a 骨变换表：同名骨 src→dst 的相似变换（缩放+平移，无旋转——rest 同帧）
        # diag_frames 定案：两骨架世界原点重合、head_local 即世界系（matrix_world=I）。
        # diag_rigs 定案：SRC_RIG 名在 DST 场景同样存在（aris.blend 自带 081/078 等残量），
        # 必须用 load() 阶段记下的 ARMATURE 修改器指向（剥光后仍可用）。
        rigs = (self.src_rig_obj, self.dst_rig_obj)
        self.log('[phi] rigs: src=%s dst=%s' %
                 (rigs[0].name if rigs[0] else None, rigs[1].name if rigs[1] else None))
        pairs = {}
        if rigs[0] and rigs[1]:
            for b in rigs[0].data.bones:
                b2 = rigs[1].data.bones.get(b.name)
                if b2 is None:
                    continue
                h1 = np.array(b.head_local); t1 = np.array(b.tail_local)
                h2 = np.array(b2.head_local); t2 = np.array(b2.tail_local)
                l1 = float(np.linalg.norm(t1 - h1)); l2 = float(np.linalg.norm(t2 - h2))
                s = l2 / l1 if l1 > 1e-9 else 1.0
                pairs[b.name] = (h1, h2, s, t1)   # +tail（世界系）
        self.bone_pairs = pairs
        self.log('[phi] 骨对 %d（缩放 p50=%.3f）' %
                 (len(pairs), float(np.median([p[2] for p in pairs.values()]))))
        # 素体顶点 → 初始 Φ：v0.4 **W2 距离衰减混合**（liquefy §3 表）。
        # P2 实测：one-hot 最近骨在指缝/腕界产生横向位移跳变——
        # 穿模 10.3%/应变 p99 146% 同源于此。修法：每顶点取 k 近骨加权平均变换
        # w_b ∝ exp(−d/σ)，σ=BONE_MIX_SIGMA——场横向连续化。
        names = list(pairs)
        # 预组装骨段数组（向量化最近距）
        segA = np.array([pairs[n][0] for n in names])          # heads (K,3)
        segB = np.array([pairs[n][3] for n in names])          # tails (K,3)
        segAB = segB - segA
        segDD = np.maximum(np.einsum('ij,ij->i', segAB, segAB), 1e-12)
        K = len(names)
        kmix = min(self.cfg.get('BONE_MIX_K', 4), K)
        sigma = self.cfg.get('BONE_MIX_SIGMA', 0.02)
        phi = np.zeros((self.N, 3))
        t0 = time.time()
        for i, v in enumerate(self.Vs):
            vv = v - segA                                            # (K,3)
            tpar = np.clip(np.einsum('ij,ij->i', vv, segAB) / segDD, 0, 1)
            proj = segA + tpar[:, None] * segAB
            d = np.linalg.norm(v - proj, axis=1)                     # (K,)
            if kmix < K:
                sel = np.argpartition(d, kmix)[:kmix]
            else:
                sel = np.arange(K)
            w = np.exp(-(d[sel] - d[sel].min()) / max(sigma, 1e-6))
            w = w / w.sum()
            acc = np.zeros(3)
            for wi, ki in zip(w, sel):
                h1, h2, s, _t1 = pairs[names[ki]]
                acc += wi * (h2 + (v - h1) * s)
            phi[i] = acc
        self.log('[phi] W2 混合(k=%d,σ=%.0fmm) %d 顶点 %.1fs' %
                 (kmix, sigma * 1000, self.N, time.time() - t0))
        self.phi = phi
        # 1b M3 拉普拉斯平滑——v0.3 修 bug：旧版 nb 含自身再除 deg，
        # deg=1 边界点 nb=φi+φj 直接翻倍爆炸（均值漂移 263mm 实锤）。
        # 正确式：邻居均值（不含自身）。
        edges = _edges_of(self.src_bare)
        ei, ej = edges[:, 0], edges[:, 1]
        deg = np.zeros(self.N)
        np.add.at(deg, ei, 1); np.add.at(deg, ej, 1)
        lam = self.cfg['PHI_SMOOTH_LAMBDA']
        ctr0 = self.phi.mean(axis=0)
        for _ in range(self.cfg['PHI_SMOOTH_ROUNDS']):
            nb = np.zeros_like(phi)
            np.add.at(nb, ei, phi[ej])
            np.add.at(nb, ej, phi[ei])
            nb = nb / np.maximum(deg, 1)[:, None]   # 纯邻居均值
            m = deg > 0
            phi[m] = phi[m] + lam * (nb[m] - phi[m])
        drift = float(np.linalg.norm(phi.mean(axis=0) - ctr0))
        if drift > 0.002:
            self.log('[phi] !! 平滑仍漂移 %.1fmm，回退 Φ0' % (drift * 1000))
            phi = self.phi
        else:
            self.log('[phi] 平滑 %d 轮 λ=%.2f，均值漂移 %.2fmm（安全）' %
                     (self.cfg['PHI_SMOOTH_ROUNDS'], lam, drift * 1000))
        self.phi_smooth = phi
        # 平滑度自查（B3）：Φ 梯度 p99 + 平滑后对 DST 距离（v0.2 新增主判据）
        dif = np.linalg.norm(phi[ei] - phi[ej], axis=1)
        dif0 = np.linalg.norm(self.Vs[ei] - self.Vs[ej], axis=1)
        ratio = dif / np.maximum(dif0, 1e-9)
        self.log('[phi] 平滑 %d 轮；边梯度比 p99=%.2f（≤~2 为平滑）' %
                 (self.cfg['PHI_SMOOTH_ROUNDS'], float(np.percentile(ratio, 99))))

    # ---------- 步②b 乳头锚（M4 锚层，body_diff_verified） ----------
    def apply_anchors(self):
        # 乳首凸键位移场热点=乳头（nipple_v3 法，实测 Hina ∓5.5 / Aris ∓6.5, z106.4→114.4）
        for body, side, tag in ((self.src_body, 'src', 'H'), (self.dst_body, 'dst', 'A')):
            kb = body.data.shape_keys
            k = kb.key_blocks.get('乳首凸') if kb else None
            if k is None:
                continue
            base = np.array([p.co.copy() for p in kb.key_blocks[0].points])
            arr = np.array([p.co.copy() for p in k.points])
            disp = np.linalg.norm(arr - base, axis=1)
            hot = np.where(disp > np.percentile(disp, 99.5))[0]
            bw = _world(body, base)
            L = bw[hot][bw[hot][:, 0] < 0].mean(axis=0)
            R = bw[hot][bw[hot][:, 0] > 0].mean(axis=0)
            setattr(self, 'nip_' + side, (L, R))
            self.log('[anchor %s] 乳头 L%s R%s' % (side, np.round(L * 100, 1), np.round(R * 100, 1)))
        # 锚修正：src 乳头点在 Φ 后应落到 dst 乳头——对胸部邻域做 Shepard 拉推
        if hasattr(self, 'nip_src') and hasattr(self, 'nip_dst'):
            for (ls, ld) in ((self.nip_src[0], self.nip_dst[0]),
                             (self.nip_src[1], self.nip_dst[1])):
                delta = ld - ls
                d = np.linalg.norm(self.Vs - ls, axis=1)
                wgt = np.exp(-(d / 0.06) ** 2)      # 6cm 影响球
                self.phi_smooth += wgt[:, None] * delta
            self.log('[anchor] 乳头对已拉（6cm Shepard 球）')

    # ---------- 步③ 重建 p' = q' + h·s(q')·n(q') ----------
    def warp(self, apply=False, live=None):
        bmD = bvhtree.BVHTree.FromBMesh(_bm_from(self.dst_bare))
        Md = self.dst_bare.matrix_world.copy(); Mdi = Md.inverted()
        self.BVH_dst, self.Md, self.Mdi = bmD, Md, Mdi
        Vd = _world(self.dst_bare, _verts(self.dst_bare))
        self.Vd = Vd
        # s(q') 分区场：素体顶点 → 最近骨（DST 侧）→ S_BONES 缩放，过渡 S_BLEND
        # v0.2 修正：用 _rig_of(dst_body) 拿真 DST 骨架（同 _rig_of 理由）
        names = list(self.bone_pairs)
        sfield = np.full(len(Vd), DEFAULT_S)
        rig = self.dst_rig_obj
        self.log('[warp] dst rig: %s' % (rig.name if rig else None))
        for i, v in enumerate(Vd):
            best, bn = 1e9, None
            for n in names:
                b = rig.data.bones.get(n)
                if b is None:
                    continue
                a = np.array(b.head_local); e = np.array(b.tail_local)
                ab = e - a
                t = np.clip(np.dot(v - a, ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
                d = np.linalg.norm(v - (a + t * ab))
                if d < best:
                    best, bn = d, n
            sfield[i] = S_BONES.get(bn, DEFAULT_S) if bn else DEFAULT_S
        self.sfield = sfield
        # 每件重建
        results = {}
        for g in self.garments:
            D = self.S[g.name]['M1']
            V, h, q = D['V'], D['h'], D['q']
            ok = ~np.isnan(h)
            # q → q'：素体顶点 q 的最近点在 phi_smooth 里取（q 是面点，取 k 近顶点均值）
            kdS = mkdt.KDTree(self.N)
            for i in range(self.N):
                kdS.insert(Vector(self.Vs[i]), i)
            kdS.balance()
            qphi = np.empty((len(V), 3))
            sAt = np.empty(len(V))
            kdD = mkdt.KDTree(len(Vd))
            for i in range(len(Vd)):
                kdD.insert(Vector(Vd[i]), i)
            kdD.balance()
            for i in range(len(V)):
                if not ok[i]:
                    qphi[i] = V[i]; sAt[i] = DEFAULT_S
                    continue
                # k 近素体顶点的 Φ 均值（w(v) 扩散，ISP 式 7 精神）
                hits = kdS.find_n(Vector(q[i]), self.cfg['WV_K'])
                ws, acc = [], np.zeros(3)
                for co, idx, dist in hits:
                    wgt = np.exp(-(dist / self.cfg['WV_SIGMA']) ** 2)
                    ws.append(wgt); acc += wgt * self.phi_smooth[idx]
                qphi[i] = acc / max(sum(ws), 1e-12)
                # s(q')：q' 最近 DST 顶点的分区缩放
                co, idx, _ = kdD.find(Vector(qphi[i]))
                sAt[i] = sfield[idx] if co is not None else DEFAULT_S
            # 法向 n(q')：BVH 面法向
            new = np.empty((len(V), 3))
            for i in range(len(V)):
                if not ok[i]:
                    new[i] = qphi[i]
                    continue
                pl = self.Mdi @ Vector(qphi[i])
                loc, n, _ix, _d = bmD.find_nearest(pl)
                nw = (self.Md.to_3x3() @ n).normalized() if loc is not None else Vector((0, 0, 1))
                new[i] = qphi[i] + h[i] * sAt[i] * np.array(nw)
            # ---- 刚性簇修正（AGENTS S4）：离体装饰件按整体刚体变换 ----
            # 判定：连通域 |h| p50 > RIGID_H_MM 且顶点数 >= RIGID_MIN_VERTS
            # 做法：该域内所有顶点共用「簇中心 q' 的对应 + 簇中心法向」，即平移+统一缩放，
            #       保留簇自身形状（耳朵 172mm 高不会被撑平）
            rigid_h_mm = self.cfg.get('RIGID_H_MM', 10.0)
            rigid_min_v = self.cfg.get('RIGID_MIN_VERTS', 20)
            rigid_report = []
            if rigid_h_mm > 0 and len(V) > rigid_min_v:
                # 边表（连通域用）
                me = g.data
                if len(me.edges) > 0:
                    ea = np.empty(len(me.edges) * 2, dtype=np.int64)
                    me.edges.foreach_get('vertices', ea)
                    me_edges = ea.reshape(-1, 2)
                else:
                    me_edges = np.zeros((0, 2), dtype=np.int64)
                # 连通域：并查集
                parent = np.arange(len(V))
                def _find(x):
                    while parent[x] != x:
                        parent[x] = parent[parent[x]]
                        x = parent[x]
                    return x
                for e in me_edges:
                    ra, rb = _find(int(e[0])), _find(int(e[1]))
                    if ra != rb:
                        parent[rb] = ra
                roots = np.array([_find(i) for i in range(len(V))])
                for rt in np.unique(roots):
                    idx = np.where(roots == rt)[0]
                    if len(idx) < rigid_min_v:
                        continue
                    hh = np.abs(h[idx])
                    hh = hh[~np.isnan(hh)]
                    if len(hh) == 0 or float(np.percentile(hh, 50)) * 1000 <= rigid_h_mm:
                        continue
                    # 簇质心（源位置）
                    c_src = V[idx].mean(axis=0)
                    # 簇的代表法向：簇内逐点法向的均值（不受极点单点翻转影响）
                    vn = new[idx] - qphi[idx]
                    vn_len = np.linalg.norm(vn, axis=1)
                    good_vn = vn_len > 1e-9
                    if good_vn.sum() == 0:
                        continue
                    c_n = (vn[good_vn] / vn_len[good_vn, None]).mean(axis=0)
                    nl = np.linalg.norm(c_n)
                    c_n = c_n / nl if nl > 1e-9 else np.array([0., 0., 1.])
                    # 代表缩放 + 代表 h（带号，簇内均值）
                    s_rep = float(np.median(sAt[idx][ok[idx]])) if ok[idx].any() else DEFAULT_S
                    h_rep = float(np.nanmean(h[idx]))
                    # ---- 目标质心：源的「骨变换」而非最近点 ----
                    # 最近点对离体件无效（兔耳悬在头顶 177-349mm，最近点只能找到脖子）
                    # 正解：源质心最近骨 → 该骨 src→dst 的相似变换（h1→h2 平移 + 缩放 s）
                    bone_disp = None
                    best_b = None
                    if self.bone_pairs:
                        best_d = 1e9
                        for bn_src, (h1, h2, sc, t1) in self.bone_pairs.items():
                            ab_ = t1 - h1
                            tt = np.clip(np.dot(c_src - h1, ab_) / max(np.dot(ab_, ab_), 1e-12), 0, 1)
                            d_ = np.linalg.norm(c_src - (h1 + tt * ab_))
                            if d_ < best_d:
                                best_d, best_b = d_, bn_src
                        if best_b is not None:
                            h1, h2, sc, t1 = self.bone_pairs[best_b]
                            # 骨段相似变换：相对骨头的局部位移按 s 缩放 + 骨头平移
                            rel = c_src - h1
                            c_target = h2 + rel * sc
                            bone_disp = c_target - c_src
                    if bone_disp is None:
                        # 回退：q' 均值 + h·s·n
                        c_target = qphi[idx][ok[idx]].mean(axis=0) + h_rep * s_rep * c_n
                    # 刚体：形心相对位置 × 均匀缩放（簇自身形状完整保留）
                    new[idx] = c_target + (V[idx] - c_src) * s_rep
                    rigid_report.append(dict(n=len(idx), h50=round(float(np.percentile(hh, 50)) * 1000, 1),
                                             s=round(s_rep, 4),
                                             bone=(best_b if bone_disp is not None else 'nearest')))
                if rigid_report:
                    self.log('[warp] %-16s 刚性簇 %d 个: %s' % (
                        g.name, len(rigid_report),
                        [(r['n'], r['h50'], r['s']) for r in rigid_report[:4]]))
            disp = new - V
            dn = np.linalg.norm(disp[ok], axis=1)
            results[g.name] = dict(
                n=int(ok.sum()), nan=int((~ok).sum()),
                p50=float(np.percentile(dn, 50) * 1000),
                p90=float(np.percentile(dn, 90) * 1000),
                max=float(dn.max() * 1000))
            self.S[g.name]['new'] = new
            self.log('[warp] %-16s disp p50/p90/max = %.1f/%.1f/%.1f mm' %
                     (g.name, results[g.name]['p50'], results[g.name]['p90'], results[g.name]['max']))
            if live:
                live(g, new, 0)
            if apply:
                _bake(g, new)
        return results


def _bm_from(o):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    return bm


def _edges_of(o):
    me = o.data
    e = np.empty(len(me.edges) * 2)
    me.edges.foreach_get('vertices', e)
    return e.reshape(-1, 2).astype(np.int64)


def _bake(g, newV):
    """T3: 直写顶点。5.3 注意：key_blocks[0].points.foreach_set 已与 mesh.co
    解耦（写入静默丢弃），有键网格也必须直写 data.vertices（Basis 由引擎同步）。"""
    local = np.linalg.inv(np.array(g.matrix_world)) @ np.hstack([newV, np.ones((len(newV), 1))]).T
    local = local[:3].T
    g.data.vertices.foreach_set('co', local.astype(np.float64).reshape(-1))
    g.data.update()


def main(dry=True, cfg=None):
    lq = Liquefy(cfg)
    lq.load()
    lq.sample()
    lq.build_phi()
    lq.apply_anchors()
    res = lq.warp(apply=not dry)
    out = os.path.join(os.path.dirname(__file__), 'liquefy_p1_report.json')
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('->', out)
    return lq, res


if __name__ == '__main__':
    main(dry='--apply' not in sys.argv)
