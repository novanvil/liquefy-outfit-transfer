# 用途: 对比研究 v2——Aris 黑兔 vs Hina 黑兔（射线法围度，避开手臂干扰）
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/verify/research_bunny_diff.py
import bpy, os, sys, json, math
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh

BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
OUTJ = os.path.join(REPO, 'manifests', 'research_bunny_diff.json')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

def verts_world(o):
    me = o.data
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', V)
    return V.reshape(-1, 3)

def tri_count(me):
    return sum(max(0, len(p.vertices) - 2) for p in me.polygons)

def edge_stats(me):
    if len(me.edges) == 0:
        return 0.0, 0.0
    e = np.empty(len(me.edges) * 2)
    me.edges.foreach_get('vertices', e)
    e = e.reshape(-1, 2).astype(np.int64)
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1, 3)
    L = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1)
    return float(np.median(L)), float(np.percentile(L, 95))

def make_tree(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    t = bvhtree.BVHTree.FromBMesh(bm); bm.free()
    return t

# ---------- 射线法围度：从中心轴向外打 72 条射线，取首个命中 ----------
def ray_circum(tree, Mi, M, cx, cy, z, nray=72):
    """返回 (周长, 命中率, 平均半径, 最大半径)"""
    center = Mi @ Vector((cx, cy, z))
    radii = []
    for k in range(nray):
        th = 2 * math.pi * k / nray
        d = Vector((math.cos(th), math.sin(th), 0.0))
        hit = tree.ray_cast(center, d, 2.0)
        if hit[0] is not None:
            radii.append(hit[3])
        else:
            radii.append(None)
    good = [r for r in radii if r is not None]
    if not good:
        return None
    per = sum(r * (2 * math.pi / nray) for r in good)
    return dict(circum=round(per, 4), hit_rate=round(len(good) / nray * 100, 0),
                r_mean=round(float(np.mean(good)), 4), r_max=round(float(max(good)), 4))

def dist_to_body(o, body_tree, body_Mi):
    V = verts_world(o)
    d = np.empty(len(V))
    for i, pv in enumerate(V):
        pl = body_Mi @ Vector(pv)
        loc, nrm, _ix, dist = body_tree.find_nearest(pl)
        if loc is None:
            d[i] = np.nan; continue
        v = pl - loc
        d[i] = dist if v.dot(nrm) >= 0 else -dist
    ok = ~np.isnan(d)
    return dict(d50=round(float(np.nanmedian(d)) * 1000, 1),
                d90=round(float(np.nanpercentile(d[ok], 90)) * 1000, 1),
                dmin=round(float(np.nanmin(d)) * 1000, 1),
                dmax=round(float(np.nanmax(d)) * 1000, 1),
                clip=round(float((d[ok] < 0).mean()) * 100, 1),
                gap20=round(float((d[ok] > 0.020).mean()) * 100, 1))

def mat_info(o):
    out = []
    for s in o.material_slots:
        m = s.material
        if m is None:
            continue
        imgs = []
        if m.use_nodes:
            for nd in m.node_tree.nodes:
                if nd.type == 'TEX_IMAGE' and nd.image:
                    imgs.append(nd.image.name)
        out.append(dict(name=m.name[:28],
                        base=[round(float(x), 3) for x in m.diffuse_color[:3]],
                        alpha=round(float(m.diffuse_color[3]), 2),
                        imgs=imgs[:2]))
    return out

def analyse_side(tag, blend, body_name, part_names, coll_root=None):
    bpy.ops.wm.open_mainfile(filepath=blend)
    for h in list(bpy.app.handlers.load_post):
        try: bpy.app.handlers.load_post.remove(h)
        except Exception: pass
    body = bpy.data.objects.get(body_name)
    if body is None:
        P('[ERR %s] 素体缺失 %s' % (tag, body_name)); return None
    Vb = verts_world(body)
    tree = make_tree(body)
    Mi = body.matrix_world.inverted()
    zmin, zmax = float(Vb[:, 2].min()), float(Vb[:, 2].max())
    H = zmax - zmin
    P('=== %s 素体 %s ===' % (tag, body_name))
    P('  v=%d  z=[%.3f, %.3f]  身高=%.4f m' % (len(Vb), zmin, zmax, H))
    P('  X总宽(含手臂)=%.4f  Y总深=%.4f' % (
        Vb[:, 0].max() - Vb[:, 0].min(), Vb[:, 1].max() - Vb[:, 1].min()))

    # 解剖高度：胸/腰/臀/大腿（相对身高比例，按人体比例常识）
    PROPORTIONS = [('胸 0.72', 0.72), ('腰 0.62', 0.62), ('臀 0.55', 0.55),
                   ('大腿 0.42', 0.42), ('颈 0.82', 0.82)]
    body_sect = {}
    for label, pct in PROPORTIONS:
        z = zmin + H * pct
        r = ray_circum(tree, Mi, body.matrix_world, 0.0, 0.0, z)
        if r:
            body_sect[label] = dict(ray_circum=r['circum'], hit=r['hit_rate'],
                                    r_mean=r['r_mean'], r_max=r['r_max'], z=round(z, 3))
            P('  %s (z=%.3f): 周长=%.4f 命中=%.0f%% r均=%.4f r最大=%.4f' % (
                label, z, r['circum'], r['hit_rate'], r['r_mean'], r['r_max']))

    parts = {}
    if coll_root:
        root = bpy.data.collections.get(coll_root)
        found = []
        if root:
            def walk(c):
                for o in c.objects:
                    if o.type == 'MESH' and any(k in o.name for k in part_names):
                        found.append(o)
                for ch in c.children:
                    walk(ch)
            walk(root)
        objs = found
    else:
        objs = [o for o in bpy.data.objects
                if o.type == 'MESH' and any(k in o.name for k in part_names)]
    # 去重（按名字）
    seen = set()
    uniq = []
    for o in objs:
        if o.name in seen:
            continue
        seen.add(o.name)
        uniq.append(o)

    P('=== %s 黑兔件 %d ===' % (tag, len(uniq)))
    for o in sorted(uniq, key=lambda x: -len(x.data.vertices)):
        V = verts_world(o)
        meE, p95E = edge_stats(o.data)
        rec = dict(name=o.name, colls=[c.name for c in o.users_collection][:3],
                   v=len(V), tris=tri_count(o.data),
                   bbox=[round(float(V[:, i].max() - V[:, i].min()), 4) for i in range(3)],
                   z=[round(float(V[:, 2].min()), 3), round(float(V[:, 2].max()), 3)],
                   edge_med_mm=round(meE * 1000, 2), edge_p95_mm=round(p95E * 1000, 2),
                   mats=mat_info(o), body=dist_to_body(o, tree, Mi))
        # 件自身围度（在其 z 跨度的 0.3/0.6 处）
        zc = (V[:, 2].min() + V[:, 2].max()) / 2
        cx, cy = float(V[:, 0].mean()), float(V[:, 1].mean())
        r2 = ray_circum(tree, Mi, o.matrix_world, cx, cy, float(zc))
        rec['self_circum_mid'] = r2
        parts[o.name] = rec
        P('  %-32s v=%-6d tri=%-6d bbox=%s z=%s' % (
            o.name, rec['v'], rec['tris'], rec['bbox'], rec['z']))
        P('       离体 d50=%7.1f d90=%7.1f dmin=%7.1f dmax=%7.1f 穿模=%5.1f%% 空鼓>20=%5.1f%%' % (
            rec['body']['d50'], rec['body']['d90'], rec['body']['dmin'],
            rec['body']['dmax'], rec['body']['clip'], rec['body']['gap20']))
        P('       棱中=%5.2fmm 棱p95=%6.2fmm  材质=%s' % (
            rec['edge_med_mm'], rec['edge_p95_mm'], [m['name'] for m in rec['mats']][:2]))
    return dict(body=body_name, body_v=len(Vb),
                body_z=[round(zmin, 3), round(zmax, 3)], body_h=round(H, 4),
                body_sect=body_sect, parts=parts)

ARIS = analyse_side('A) Aris 黑兔', BASE + r'\aris.blend', '006_Body_Aris_Mark2',
                    ['Bunny', 'RevBunny'], coll_root='Aris_Bunny_Mark2')
HINA = analyse_side('B) Hina 黑兔', BASE + r'\hi1.blend', '00A_Body_Hina_Hi.006',
                    ['RevBunny', 'Bunny_Sleeve', 'Bunny_Collar', 'Bunny_NeckRibbon'])

json.dump(dict(aris=ARIS, hina=HINA), open(OUTJ, 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
open(os.path.join(REPO, 'manifests', 'research_bunny_diff_log.txt'), 'w',
     encoding='utf-8').write('\n'.join(lines))
P('-> research_bunny_diff.json')
sys.stdout.flush()
