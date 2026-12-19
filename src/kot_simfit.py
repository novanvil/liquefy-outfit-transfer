# kot_simfit v0.1 —— v2 框架 §3 的 numpy 实现（跨边一致性 + 初始距离偏置 + 势垒 + rim 曲线）
# 这是独立工地版：不进 kei_outfit_transfer.py，先在作者 Blend 工程上验证算法本身。
# 输入契约：
#   garment  : 服装网格对象（rest 空间，matrix_world≈I）
#   body_src : 源身体网格（作者身体，服装穿在它身上）
#   body_dst : 目标身体网格（同一骨架 rest，顶点可不同拓扑）
# 输出：位移场 u（Nx3，rest 空间），写到 garment 的新形态键 'simfit'（value=0 可回退）
import bpy, bmesh, math, time, json, os, sys
import numpy as np
from mathutils import Vector
from mathutils import kdtree as mkdt


def _eval_verts(obj):
    """读顶点。diag4 实锤：copy 出的副本即使剥光修改器、改 datablock、归零键，
    evaluated_get().to_mesh() 仍返回**原始**几何（5.3 depsgraph 对 copy 数据块不重烘）。
    所以这里直接读 datablock（v.co==Basis；调用方负责先剥修改器+确认键 value=0），
    world 变换由 matrix_world 施加。"""
    vs = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get('co', vs)
    vs = vs.reshape(-1, 3)
    M = np.array(obj.matrix_world.to_3x3().transposed())
    vs = vs @ M + np.array(obj.matrix_world.translation)
    return vs


def _tris_of(me):
    tris = []
    for p in me.polygons:
        idx = list(p.vertices)
        for k in range(1, len(idx) - 1):
            tris.append((idx[0], idx[k], idx[k + 1]))
    return np.array(tris, dtype=np.int64).reshape(-1, 3)


def _bary4(P):
    """三角形 4 个样点（重心 + 三边中点），权重 w（cloth-fit 的 P/weights 同源）。"""
    return (np.array([[1/3, 1/3, 1/3], [1/2, 1/2, 0], [1/2, 0, 1/2], [0, 1/2, 1/2]]),
            np.array([-9/16, 3/16, 3/16, 3/16]))


def _signed_dist(pts, proxy_trees):
    """点到多块水密代理的最近距离（带号：外正内负）。proxy_trees=[(kdtree, inside_fn)]"""
    d = np.full(len(pts), np.nan)
    for kd, inside in proxy_trees:
        for i, p in enumerate(pts):
            co, idx, dist = kd.find(Vector(p))
            if co is None:
                continue
            s = inside(co) and -dist or dist
            if np.isnan(d[i]) or abs(s) < abs(d[i]):
                d[i] = s
    return d


class SimFit:
    """一次解算。能量见 solver_framework.md §3.1（v2）。"""

    def __init__(self, garment, body_src, body_dst, slack=0.002,
                 lam_sim=1.0, lam_fit=2.0, lam_bar=100.0, lam_cc=0.01,
                 K=20, tol=1e-4, verbose=True, zero_keys=True, prescale=None):
        self.g, self.bs, self.bd = garment, body_src, body_dst
        self.slack, self.K, self.tol = slack, K, tol
        self.lam = dict(sim=lam_sim, fit=lam_fit, bar=lam_bar, cc=lam_cc)
        self.verbose = verbose
        # F4 定案（f4_verify 实测）：身体 A=B（评估链 rest 恒等、身体无开键）、
        # 夹克开 大_尻=1.0——**作者穿法=开键态**。
        # v0.5 语义修正：V0 与 d0 都量「作者穿法」（开键态夹克→身体），
        # 位移场叠加在作者形态上，形态键本身不动（结果另写 simfit 键）。
        self._g_keyvals = []
        if garment.data.shape_keys is not None:
            self._g_keyvals = [(k, k.value) for k in garment.data.shape_keys.key_blocks]
        for ob in (body_src, body_dst):
            if zero_keys and ob.data.shape_keys is not None:
                for k in ob.data.shape_keys.key_blocks:
                    k.value = 0.0
        self.me = garment.data
        self.V0 = _eval_verts(garment)                    # 开键态（作者穿法）
        # v0.7 prescale：体形差场 warm start（body_diff_verified.md 实测
        # Aris/Hina ≈ 等比 +8.3%，肩区 +1%）。绕目标体质心等比预缩 V0，
        # 解算从"已大致对齐"起步——比纯靠逐轮 CG 收敛快且稳。
        if prescale is not None:
            dstc = _eval_verts(body_dst).mean(axis=0)
            self.V0 = dstc + (self.V0 - dstc) * prescale
        self.tris = _tris_of(self.me)                     # T×3
        self._build_topology()
        self._build_targets()

    # ---- 拓扑：内部边 + 两侧三角 + 仿射系数 ----
    def _build_topology(self):
        e2f = {}
        for ti, (a, b, c) in enumerate(self.tris):
            for u, v in ((a, b), (b, c), (c, a)):
                k = (min(u, v), max(u, v))
                e2f.setdefault(k, []).append(ti)
        self.edges = []          # (u, v, f0, f1)  f1=-1 边界
        for (u, v), fs in e2f.items():
            self.edges.append((u, v, fs[0], fs[1] if len(fs) > 1 else -1))
        self.edges = np.array(self.edges, dtype=np.int64)
        self.E = np.array([(u, v) for u, v, _, _ in self.edges], dtype=np.int64)
        # 边界环（rim）：度为 1 的边串成环
        bl = [(u, v) for u, v, f0, f1 in self.edges if f1 < 0]
        adj = {}
        for u, v in bl:
            adj.setdefault(u, []).append(v)
            adj.setdefault(v, []).append(u)
        rings, seen = [], set()
        for s in adj:
            if s in seen:
                continue
            ring, cur, prev = [s], s, -1
            while True:
                nxt = [x for x in adj[cur] if x != prev]
                if not nxt or nxt[0] in ring:
                    break
                ring.append(nxt[0]); prev, cur = cur, nxt[0]
            if len(ring) >= 4:
                rings.append(ring)
                seen |= set(ring)
        self.rings = rings
        # rim 顶点集合（锚定权重降为 0）
        self.rim = set()
        for r in rings:
            self.rim |= set(r)

    # ---- 目标：d0（源姿态签名）+ 代理树 ----
    def _build_targets(self):
        from mathutils import bvhtree
        import bmesh as _bm

        def mk(obj):
            vs = _eval_verts(obj)
            kd = mkdt.KDTree(len(vs))
            for i, p in enumerate(vs):
                kd.insert(Vector(p), i)
            kd.balance()
            return kd, vs
        self.kd_src, self.Vs = mk(self.bs)
        self.kd_dst, self.Vd = mk(self.bd)
        # d0：服装初始态到**源身体**的带号距离（=作者穿法签名）。
        # v0.5 关键修正：d0 与 d 必须同口径（BVH 面距+奇偶符号）——
        # kd 无号距离恒正，内部点（作者衣料嵌肉常态）会被误判"变紧"，恒等测试
        # deeper=2349 的实锤。对源身体也建 BVH。
        bm2 = _bm.new()
        bm2.from_mesh(self.bs.data)
        self.bvh_src = bvhtree.BVHTree.FromBMesh(bm2)
        self._src_M = self.bs.matrix_world.copy()
        self._src_Minv = self._src_M.inverted()
        bm2.free()
        self.d0 = self._signed(self.bvh_src, self._src_Minv, self._src_M, self.V0)
        # 目标 BVH（带号距离用；局部系=bmesh 原位，查询侧用 matrix 换算）
        bm = _bm.new()
        bm.from_mesh(self.bd.data)
        self.bvh_dst = bvhtree.BVHTree.FromBMesh(bm)
        self._bvh_M = self.bd.matrix_world.copy()
        self._bvh_Minv = self._bvh_M.inverted()
        bm.free()
        # 边界环的原始几何（角度/周长，验收用）
        self.ring_len0 = [sum((self.V0[r[i]] - self.V0[r[(i+1) % len(r)]]).__abs__().__len__() * 0 + np.linalg.norm(self.V0[r[i]] - self.V0[r[(i+1) % len(r)]])) for i in [0]] if False else None

    @staticmethod
    def _signed(bvh, Mi, M, pts):
        """通用带号距离：BVH 面距 + +Y 射线奇偶。"""
        d = np.empty(len(pts))
        up = Vector((0, 1, 0))
        for i, p in enumerate(pts):
            pl = Mi @ Vector(p)
            loc, _n, _ix, dist = bvh.find_nearest(pl)
            if loc is None:
                d[i] = np.nan
                continue
            cnt, ro = 0, pl.copy()
            for _ in range(16):
                hit = bvh.ray_cast(ro, up)
                if hit[0] is None:
                    break
                cnt += 1
                ro = hit[0] + up * 1e-6
            d[i] = -dist if (cnt % 2) else dist
        return d

    def _dst_dist(self, pts):
        """带号距离（目标身体）。"""
        return self._signed(self.bvh_dst, self._bvh_Minv, self._bvh_M, pts)

    # ---- 主解（v0.3：全局线性解替代 Jacobi 步进——实测 v0.2 极限环：active 恒 1680、
    #      穿模随轮加深。改为每轮解一次 (λL + W_act + W_bar) u = W·t 的稀疏线性系，
    #      CG 求解。单边拟合通过权重掩码进 W，平滑进 L——同一系统内不再打架。）----
    def solve(self, live=None):
        """live=回调(u, k)：每轮解算后调用——GUI 实时展示钩子（用户口径：
        每一次算法优化都要在 GUI 里看见，好及时反馈）。"""
        N = len(self.V0)
        u = np.zeros((N, 3))
        lam, E = self.lam, self.E
        w_v = np.ones(N)
        w_v[list(self.rim)] = 0.01
        deg = np.zeros(N)
        np.add.at(deg, E[:, 0], 1)
        np.add.at(deg, E[:, 1], 1)
        ei, ej = E[:, 0], E[:, 1]
        hist = []
        nworse = 0
        for k in range(self.K):
            V = self.V0 + u
            d = self._dst_dist(V)
            valid = ~np.isnan(d)
            dmin_now = float(d[valid].min()) if valid.any() else 0.0
            need = (d < self.d0 - self.tol) & (w_v > 0.5) & valid
            tight = (d < self.slack) & valid & (w_v > 0.5)
            # 目标位移：fit 点沿"目标身体最近点方向"推/收到**距离 d0**（不是走到 kd 点——
            # 那会横向滑移，v0.3 实测 active 涨 1670→2253 的根因）。
            tgt = np.zeros((N, 3))
            wgt = np.zeros(N)
            Mi = self._bvh_Minv
            for i in np.where(need | tight)[0]:
                # v0.6c：方向统一走 BVH 面最近点（kd 点距在放大/跨腔场景会把
                # 袖筒内侧点的"最近"跳到躯干——×1.03 剩 -6.1mm 穿模的根因）
                pl = Mi @ Vector(V[i])
                loc, _n, _ix, _dd = self.bvh_dst.find_nearest(pl)
                if loc is None:
                    continue
                pw = self._bvh_M @ loc
                dirv = pw - Vector(V[i])
                L = dirv.length
                if L > 1e-9:
                    nv = np.array(dirv / L)
                    if need[i]:
                        tgt[i] = V[i] + nv * (self.d0[i] - d[i])   # 差值步：到 d0 即止
                        wgt[i] = 1.0
                    else:
                        tgt[i] = V[i] + nv * max(self.slack - d[i], 0.0)
                        wgt[i] = 2.0
            # 解 (λ_sim·L + W·diag + W_anchor·I) Δ = W·(tgt−V)，CG。
            # v0.6 关键修正（恒等测试实锤）：非活动点权重全 0 时，λL 平滑核在
            # 「常值位移」子空间零能——CG 最小范数解仍把整壳拖向活动点排列
            # （恒等 disp_p50=5.7mm 的来源）。加**保位锚**：每点都有 w_reg
            # 回归当前位（活动点小、非活动点大）——这就是 cloth-fit SimilarityForm
            # 的对应物（保持局部形状=不让平滑自由平移）。
            w_reg = np.where(wgt > 0, 0.1, 1.0) * lam['sim'] * 0.5
            w_reg[list(self.rim)] *= 4.0     # rim 更硬（周长保形）

            def mv(x):
                y = lam['sim'] * deg[:, None] * x
                np.add.at(y, ei, -lam['sim'] * x[ej])
                np.add.at(y, ej, -lam['sim'] * x[ei])
                return y + (wgt * self.lam['fit'])[:, None] * x + w_reg[:, None] * x
            rhs = (wgt * self.lam['fit'])[:, None] * (tgt - V)
            # CG（3 分量一起——矩阵对角结构允许）
            delta = np.zeros((N, 3))
            r = rhs - mv(delta)
            p = r.copy()
            rs = float((r * r).sum())
            for _it in range(200):
                if rs < 1e-10:
                    break
                mp = mv(p)
                alpha = rs / float((p * mp).sum())
                delta = delta + alpha * p
                r = r - alpha * mp
                rs2 = float((r * r).sum())
                p = r + (rs2 / rs) * p
                rs = rs2
            # 逐点限幅（v0.6）：活动点=到目标距离；非活动点=纯平滑传播 2mm/轮
            # （保位锚在场，非活动点本就该几乎不动）
            dn = np.linalg.norm(delta, axis=1)
            cap = np.where(wgt > 0,
                           np.linalg.norm(tgt - V, axis=1) + 0.002,
                           0.002)
            capr = np.minimum(1.0, cap / np.maximum(dn, 1e-9))
            delta = delta * capr[:, None]
            # v0.6e safeguard（计数版）：deeper_than_author 是群体指标（比 dmin 单点
            # 稳）。恶化 = 计数上升且超过初始 5% ——回退停。v0.6d 放宽版实测全面发散
            # （恒等 -14mm），说明恶化是真实发散不是穿越路径，必须立即拦。
            dnew = self._dst_dist(self.V0 + u + delta)
            dn2 = dnew[~np.isnan(dnew)]
            deeper_new = int((dn2 < self.d0[~np.isnan(dnew)] - 0.002).sum())
            if k >= 2 and deeper_new > max(24, int(0.05 * N)):
                if self.verbose:
                    print('  it%02d  safeguard: deeper %d→%d 发散，回退停' %
                          (k + 1, int((d[valid] < self.d0[valid] - 0.002).sum()), deeper_new))
                break
            u = u + delta
            stepmax = float((dn * capr).max())
            hist.append(dict(iter=k + 1, active=int(need.sum()), barrier=int(tight.sum()),
                             stepmax=stepmax, deeper=deeper_new))
            if self.verbose:
                print('  it%02d  active=%5d  barrier=%5d  stepmax=%.1fmm  deeper=%d' %
                      (k + 1, need.sum(), tight.sum(), stepmax * 1000, deeper_new))
            if live is not None:
                try:
                    live(u.copy(), k + 1)
                except Exception as _e:
                    print('  [live 回调异常(忽略)] %s' % _e)
            if stepmax < 5e-5:
                break
        self.u, self.hist = u, hist
        return u

    # ---- 验收 ----
    def audit(self):
        V = self.V0 + self.u
        d = self._dst_dist(V)
        rep = dict(
            verts=len(V),
            deeper_than_author=int((d < self.d0 - 0.002).sum()),
            barrier_viol=int((d < self.slack - 0.001).sum()),
            d_min_mm=float(d.min() * 1000),
            d0_p50_mm=float(np.percentile(self.d0, 50) * 1000),
            disp_p50_mm=float(np.percentile(np.linalg.norm(self.u, axis=1), 50) * 1000),
            disp_max_mm=float(np.linalg.norm(self.u, axis=1).max() * 1000),
        )
        return rep


def run(garment_name, body_src_name, body_dst_name, apply=False, live=None, **kw):
    g = bpy.data.objects[garment_name]
    bs = bpy.data.objects[body_src_name]
    bd = bpy.data.objects[body_dst_name]
    sf = SimFit(g, bs, bd, **kw)
    t0 = time.time()
    u = sf.solve(live=live)
    rep = sf.audit()
    rep['elapsed_s'] = round(time.time() - t0, 1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    if apply:
        bake(sf, g)
    return sf, rep


def bake(sf, g=None):
    """算法位移直接烘进网格顶点（用户口径：不用形态键强适配）。
    回退由调用方先存的备份件承担（backup_copy()）。"""
    g = g or sf.g
    if g.data.shape_keys is not None:
        # 有键网格直写 v.co 会被丢弃（宪法 S4 老坑）——写 key_blocks[0]（Basis）
        kb = g.data.shape_keys.key_blocks[0]
        kb.points.foreach_set('co', (sf.V0 + sf.u).astype(np.float64).reshape(-1))
        kb.data.vertices.foreach_set('co', (sf.V0 + sf.u).astype(np.float64).reshape(-1))
    else:
        g.data.vertices.foreach_set('co', (sf.V0 + sf.u).astype(np.float64).reshape(-1))
    g.data.update()
    return g


def backup_copy(g, suffix='_算法前备份'):
    """解算前留备份件（隐藏+fake_user）——替代形态键的回退角色。"""
    c = g.copy()
    c.data = g.data.copy()
    c.name = g.name + suffix
    for coll in list(c.users_collection):
        coll.objects.unlink(c)
    g.users_collection[0].objects.link(c) if g.users_collection else \
        bpy.context.scene.collection.objects.link(c)
    c.hide_viewport = c.hide_render = True
    c.data.use_fake_user = True
    return c


if __name__ == '__main__':
    # Hi1 工地自测：Jacket Low（2450 点）从 Hina 身体迁到 Hina 身体（恒等回归——算法正确性）
    # 真实用例下一步换 body_dst=Aris。
    pass
