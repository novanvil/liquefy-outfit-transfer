# 用途: 黑兔女郎模型空间差异研究——为液化场 Φ 映射建立空间变换基础
#       测 A) 对象空间 B) 归一化比例空间 C) 局部几何空间(PCA/对称面) D) 骨骼空间 E) 语义部位差
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/verify/research_model_space.py
import bpy, os, sys, json, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils import bvhtree
import bmesh

BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
OUT = os.path.join(REPO, 'manifests', 'research_model_space.json')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

def mw(o):
    return o.matrix_world.copy()

def local_verts(o):
    me = o.data
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', V)
    return V.reshape(-1, 3)

def world_verts(o):
    V = local_verts(o)
    M = np.array(mw(o).to_3x3().transposed())
    return V @ M + np.array(mw(o).translation)

def pca_axes(V):
    """返回 PCA 主轴（按方差降序）与各轴方差占比"""
    c = V.mean(axis=0)
    X = V - c
    C = X.T @ X / max(len(X) - 1, 1)
    w, v = np.linalg.eigh(C)
    order = np.argsort(w)[::-1]
    w = w[order]; v = v[:, order]
    tot = w.sum()
    return c, v, (w / tot if tot > 1e-12 else w)

def sym_plane_error(V):
    """对称面误差：以 X=0 为对称面，量 |x| 分布与镜像匹配度"""
    x = V[:, 0]
    # 镜像后与自身最近点的距离（KDTree）
    from mathutils import kdtree
    kd = kdtree.KDTree(len(V))
    for i, p in enumerate(V):
        kd.insert(Vector(p), i)
    kd.balance()
    err = []
    for i in range(0, len(V), max(1, len(V) // 400)):
        p = V[i].copy()
        p[0] = -p[0]
        co, idx, dist = kd.find(Vector(p))
        err.append(dist)
    return dict(median_mm=round(float(np.median(err)) * 1000, 2),
                p90_mm=round(float(np.percentile(err, 90)) * 1000, 2),
                x_mean_mm=round(float(np.abs(x).mean()) * 1000, 2))

def analyse(tag, blend_path, body_name, coll_root, keys):
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    for h in list(bpy.app.handlers.load_post):
        try: bpy.app.handlers.load_post.remove(h)
        except Exception: pass
    body = bpy.data.objects.get(body_name)
    Vb = world_verts(body)
    H = float(Vb[:, 2].max() - Vb[:, 2].min())
    z0 = float(Vb[:, 2].min())
    P('')
    P('=' * 78)
    P('【%s】素体 %s  v=%d  身高=%.4f m  脚底z=%.4f' % (tag, body_name, len(Vb), H, z0))
    P('=' * 78)

    # ---- A) 对象空间 ----
    root = bpy.data.collections.get(coll_root) if coll_root else None
    found = []
    if root:
        def walk(c):
            for o in c.objects:
                if o.type == 'MESH':
                    found.append(o)
            for ch in c.children:
                walk(ch)
        walk(root)
    else:
        # 无集合根：全场景按 keys 过滤（Hina 侧件散在多个集合）
        found = [o for o in bpy.data.objects if o.type == 'MESH']
    objs = [o for o in found if any(k in o.name for k in keys)]
    seen = set(); uniq = []
    for o in objs:
        if o.name in seen: continue
        seen.add(o.name); uniq.append(o)
    uniq.sort(key=lambda x: -len(x.data.vertices))

    rec = {}
    P('')
    P('--- A) 对象空间（matrix_world / 原点 / bbox）---')
    for o in uniq:
        M = mw(o)
        loc = np.array(M.translation)
        eul = np.degrees(np.array(M.to_euler()))
        scl = np.array(M.to_scale())
        V = local_verts(o)
        lo, hi = V.min(axis=0), V.max(axis=0)
        rec[o.name] = dict(
            v=len(V),
            mw_translation=[round(float(x), 5) for x in loc],
            mw_euler_deg=[round(float(x), 3) for x in eul],
            mw_scale=[round(float(x), 5) for x in scl],
            local_bbox_min=[round(float(x), 4) for x in lo],
            local_bbox_max=[round(float(x), 4) for x in hi],
            local_center=[round(float(x), 4) for x in (lo + hi) / 2],
            colls=[c.name for c in o.users_collection][:2],
        )
        P('  %-30s v=%-6d origin=[%8.4f %8.4f %8.4f] rot=[%7.2f %7.2f %7.2f]° scale=[%.4f %.4f %.4f]' % (
            o.name, len(V), loc[0], loc[1], loc[2], eul[0], eul[1], eul[2], scl[0], scl[1], scl[2]))

    # ---- B) 归一化比例空间（相对素体）----
    P('')
    P('--- B) 归一化比例空间（件相对素体：位置/身高，尺寸/身高）---')
    norm = {}
    for o in uniq:
        V = world_verts(o)
        lo, hi = V.min(axis=0), V.max(axis=0)
        c = (lo + hi) / 2
        size = hi - lo
        norm[o.name] = dict(
            c_rel=[round(float(c[i] / H), 5) for i in range(3)],
            c_rel_z0=[round(float((c[2] - z0) / H), 5)],
            size_rel=[round(float(size[i] / H), 5) for i in range(3)],
            z_lo_rel=round(float((lo[2] - z0) / H), 5),
            z_hi_rel=round(float((hi[2] - z0) / H), 5),
        )
        P('  %-30s 质心/H=[%7.4f %7.4f %7.4f]  尺寸/H=[%7.4f %7.4f %7.4f]  z相对=[%.4f %.4f]' % (
            o.name, *norm[o.name]['c_rel'], *norm[o.name]['size_rel'],
            norm[o.name]['z_lo_rel'], norm[o.name]['z_hi_rel']))

    # ---- C) 局部几何空间（PCA / 对称面）----
    P('')
    P('--- C) 局部几何空间（PCA 主轴 + 方差占比 + 对称面误差）---')
    geo = {}
    for o in uniq:
        V = world_verts(o)
        if len(V) < 20: continue
        c, axes, var = pca_axes(V)
        sp = sym_plane_error(V)
        geo[o.name] = dict(
            pca_center=[round(float(x), 5) for x in c],
            pca_ax0=[round(float(x), 4) for x in axes[:, 0]],
            pca_ax1=[round(float(x), 4) for x in axes[:, 1]],
            pca_ax2=[round(float(x), 4) for x in axes[:, 2]],
            pca_var=[round(float(x), 4) for x in var],
            sym=sp,
        )
        P('  %-30s ax0=[%6.3f %6.3f %6.3f] 方差=[%5.3f %5.3f %5.3f]  对称误差中位=%.2fmm' % (
            o.name, *geo[o.name]['pca_ax0'], *geo[o.name]['pca_var'], sp['median_mm']))

    # ---- D) 骨骼空间 ----
    P('')
    P('--- D) 骨骼空间（件的顶点组 → 骨架 rest 骨位置）---')
    rig = None
    for o in uniq:
        for m in o.modifiers:
            if m.type == 'ARMATURE' and m.object:
                rig = m.object; break
        if rig: break
    if rig is None and body.parent and body.parent.type == 'ARMATURE':
        rig = body.parent
    bone_rec = {}
    if rig:
        P('  骨架: %s (%d 骨)' % (rig.name, len(rig.data.bones)))
        for o in uniq[:6]:
            vgs = [g.name for g in o.vertex_groups]
            hit = [(bn, [round(float(x), 4) for x in np.array(rig.data.bones[bn].head_local)])
                   for bn in vgs if bn in rig.data.bones]
            bone_rec[o.name] = dict(n_vg=len(vgs), bones=hit[:8])
            P('  %-30s 顶点组=%d  命中骨=%d' % (o.name, len(vgs), len(hit)))
            for bn, hd in hit[:4]:
                P('      %-14s head=[%8.4f %8.4f %8.4f]' % (bn, *hd))
    return dict(H=H, z0=z0, body_v=len(Vb), obj=rec, norm=norm, geo=geo,
                rig=(rig.name if rig else None), rig_bones=bone_rec)

# ---------- 主流程 ----------
ARIS = analyse('ARIS 黑兔', BASE + r'\aris.blend', '006_Body_Aris_Mark2',
               'Aris_Bunny_Mark2', ['Bunny', 'RevBunny'])
HINA = analyse('HINA 黑兔', BASE + r'\hi1.blend', '00A_Body_Hina_Hi.006',
               '', ['RevBunny', 'Bunny_Sleeve', 'Bunny_Collar', 'Bunny_NeckRibbon'])

# ---- E) 语义部位差（同一语义件族的位置/尺寸比）----
P('')
P('=' * 78)
P('【E】语义部位差（同族件：Aris vs Hina，全部比值 = Aris / Hina）')
P('=' * 78)
FAM = {
    '手套 Glove':      ('01N_RevBunny_Glove.002',      '01F_RevBunny_Glove_Hi'),
    '上衣 Top':        ('01O_RevBunny_Top.002',        '01J_RevBunny_Top_Hi'),
    '下装 Under':      ('01P_RevBunny_Under.002',      '01N_RevBunny_Under_Hi'),
    '项圈 Collar':     ('015_Bunny_Collar_Low.001',    '00P_Bunny_Collar_Low.002'),
    '颈饰1 Ribbon1':   ('016_Bunny_NeckRibbon1_Low.001','00R_Bunny_NeckRibbon1_Low.002'),
    '颈饰2 Ribbon2':   ('018_Bunny_NeckRibbon2_Hi.002','00V_Bunny_NeckRibbon2_Hi.002'),
    '袖 Sleeve':       ('01L_Bunny_Sleeve_Low.001',    '01B_Bunny_Sleeve_Low.002'),
    '袖扣 Button':     ('01M_Bunny_Sleeve_Button_Low.001','01D_Bunny_Sleeve_Button_Low.002'),
}
sem = {}
for label, (an, hn) in FAM.items():
    a = ARIS['norm'].get(an); h = HINA['norm'].get(hn)
    ag = ARIS['geo'].get(an);  hg = HINA['geo'].get(hn)
    if a is None or h is None:
        P('  %-18s 缺失（Aris=%s Hina=%s）' % (label, a is not None, h is not None))
        continue
    rec = dict(aris=an, hina=hn,
               c_rel_ratio=[round(a['c_rel'][i] / h['c_rel'][i], 4) if abs(h['c_rel'][i]) > 1e-6 else None
                            for i in range(3)],
               size_rel_ratio=[round(a['size_rel'][i] / h['size_rel'][i], 4) if abs(h['size_rel'][i]) > 1e-6 else None
                               for i in range(3)],
               z_lo_delta=round(a['z_lo_rel'] - h['z_lo_rel'], 4),
               z_hi_delta=round(a['z_hi_rel'] - h['z_hi_rel'], 4))
    if ag and hg:
        rec['pca_var_ratio'] = [round(ag['pca_var'][i] / hg['pca_var'][i], 4) if abs(hg['pca_var'][i]) > 1e-9 else None
                                for i in range(3)]
        rec['sym_median_mm'] = dict(aris=ag['sym']['median_mm'], hina=hg['sym']['median_mm'])
    sem[label] = rec
    P('  %-18s 质心比=[%s]  尺寸比=[%s]  z差=[%+.4f %+.4f]' % (
        label, rec['c_rel_ratio'], rec['size_rel_ratio'],
        rec['z_lo_delta'], rec['z_hi_delta']))

# ---- F) 全球空间变换候选（相似变换拟合）----
P('')
P('=' * 78)
P('【F】全球相似变换拟合：Hina 件质心 → Aris 件质心（最小二乘 s, t）')
P('=' * 78)
src_pts, dst_pts, labels = [], [], []
for label, (an, hn) in FAM.items():
    a = ARIS['norm'].get(an); h = HINA['norm'].get(hn)
    if a is None or h is None:
        continue
    src_pts.append(h['c_rel'])
    dst_pts.append(a['c_rel'])
    labels.append(label)
if len(src_pts) >= 3:
    S = np.array(src_pts); D = np.array(dst_pts)
    # 无旋转、纯缩放+平移（各轴独立缩放，用于诊断各向异性）
    sc_axis = []
    for i in range(3):
        A = np.vstack([S[:, i], np.ones(len(S))]).T
        sol, *_ = np.linalg.lstsq(A, D[:, i], rcond=None)
        sc_axis.append(round(float(sol[0]), 5))
    # 全局各向同性缩放（SVD 无旋转约束）
    Sc = S - S.mean(axis=0); Dc = D - D.mean(axis=0)
    num = float(np.sum(Sc * Dc)); den = float(np.sum(Sc * Sc))
    s_iso = num / den if den > 1e-12 else 1.0
    resid = np.linalg.norm(Dc - s_iso * Sc, axis=1)
    P('  样本 %d 件' % len(labels))
    P('  各轴独立缩放: X=%.5f  Y=%.5f  Z=%.5f' % tuple(sc_axis))
    P('  各向同性缩放 s = %.5f' % s_iso)
    P('  残差: 中位=%.5f  p90=%.5f  max=%.5f（占身高比例）' % (
        float(np.median(resid)), float(np.percentile(resid, 90)), float(resid.max())))
    P('  逐件残差:')
    for lb, r in sorted(zip(labels, resid), key=lambda x: -x[1]):
        P('      %-18s %.5f' % (lb, float(r)))
    fit = dict(n=len(labels), scale_axis=sc_axis, scale_iso=round(s_iso, 5),
               resid_median=round(float(np.median(resid)), 5),
               resid_p90=round(float(np.percentile(resid, 90)), 5),
               resid_max=round(float(resid.max()), 5),
               per_part={lb: round(float(r), 5) for lb, r in zip(labels, resid)})
else:
    fit = dict(n=len(labels), note='样本不足')

# ---- G) 素体比例空间（身高/臂展/体深/关键围度比值）----
P('')
P('=' * 78)
P('【G】素体比例空间（Aris / Hina 各量比值）')
P('=' * 78)
def body_metrics(blend, name):
    bpy.ops.wm.open_mainfile(filepath=blend)
    for h_ in list(bpy.app.handlers.load_post):
        try: bpy.app.handlers.load_post.remove(h_)
        except Exception: pass
    o = bpy.data.objects.get(name)
    V = world_verts(o)
    lo, hi = V.min(axis=0), V.max(axis=0)
    H_ = float(hi[2] - lo[2])
    # 关键 z 比例处的水平截面宽度（用 X 范围，排除手臂：取 |x|<0.25 的顶点）
    sect = {}
    for pct in (0.10, 0.25, 0.40, 0.50, 0.55, 0.62, 0.70, 0.78, 0.85, 0.92):
        z = lo[2] + H_ * pct
        m = (np.abs(V[:, 2] - z) < H_ * 0.012) & (np.abs(V[:, 0]) < 0.25)
        if m.sum() < 5:
            continue
        Pv = V[m]
        sect[pct] = dict(w=round(float(Pv[:, 0].max() - Pv[:, 0].min()), 4),
                         d=round(float(Pv[:, 1].max() - Pv[:, 1].min()), 4),
                         n=int(m.sum()))
    return dict(v=len(V), H=round(H_, 5), lo=[round(float(x), 5) for x in lo],
                hi=[round(float(x), 5) for x in hi],
                x_span=round(float(hi[0] - lo[0]), 5), y_span=round(float(hi[1] - lo[1]), 5),
                sect=sect)

BA = body_metrics(BASE + r'\aris.blend', '006_Body_Aris_Mark2')
BH = body_metrics(BASE + r'\hi1.blend', '00A_Body_Hina_Hi.006')
P('  %-24s %10s %10s %10s' % ('量', 'Aris', 'Hina', '比值'))
for k in ('H', 'x_span', 'y_span'):
    P('  %-24s %10.5f %10.5f %10.5f' % (k, BA[k], BH[k], BA[k] / BH[k] if BH[k] else 0))
P('  截面（宽度比 / 深度比）:')
sect_ratio = {}
for pct in sorted(set(BA['sect']) & set(BH['sect'])):
    a = BA['sect'][pct]; h_ = BH['sect'][pct]
    rw = a['w'] / h_['w'] if h_['w'] else 0
    rd = a['d'] / h_['d'] if h_['d'] else 0
    sect_ratio[pct] = dict(w_ratio=round(rw, 4), d_ratio=round(rd, 4),
                           aris=dict(w=a['w'], d=a['d']), hina=dict(w=h_['w'], d=h_['d']))
    P('     z=%3.0f%%  宽 %.4f→%.4f (×%.3f)   深 %.4f→%.4f (×%.3f)' % (
        pct * 100, h_['w'], a['w'], rw, h_['d'], a['d'], rd))

# ---- 汇总落盘 ----
payload = dict(
    aris=ARIS, hina=HINA, semantics=sem, simfit=fit,
    body=dict(aris=BA, hina=BH, sect_ratio={str(k): v for k, v in sect_ratio.items()}),
)
json.dump(payload, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
open(os.path.join(REPO, 'manifests', 'research_model_space_log.txt'), 'w',
     encoding='utf-8').write('\n'.join(lines))
P('')
P('-> research_model_space.json')
sys.stdout.flush()
