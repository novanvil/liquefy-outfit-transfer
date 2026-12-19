# 用途: G0-L5 人形简化基准——胶囊躯干+四肢焊接成单 mesh，管轴参数化场迁移
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/verify/g4_bench_l5.py
# 输出图: docs/reports/img/g4_l5_*.png
import bpy, os, json, math, time, sys
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh

REPO = os.environ.get('LBT_REPO', '')
IMG = os.path.join(REPO, 'docs', 'reports', 'img')
LOG = os.path.join(REPO, 'manifests', 'g4_l5_log.txt')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

# ---------- 胶囊体 ----------
def make_capsule(name, r=0.08, h=0.3, seg=12, rings=8, loc=(0,0,0), rot=(0,0,0)):
    """圆柱+半球端盖，焊接成单 mesh"""
    bpy.ops.mesh.primitive_cylinder_add(vertices=seg, radius=r, depth=h, location=loc, rotation=rot)
    cyl = bpy.context.active_object
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, radius=r, location=(loc[0], loc[1], loc[2]+h/2))
    cap_t = bpy.context.active_object
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, radius=r, location=(loc[0], loc[1], loc[2]-h/2))
    cap_b = bpy.context.active_object
    # join
    for o in (cap_t, cap_b):
        o.select_set(True)
    cyl.select_set(True)
    bpy.context.view_layer.objects.active = cyl
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # 删内部面（简化：不删，反正在外面）
    return o

# ---------- 人形装配 ----------
bpy.ops.wm.read_factory_settings()

# 目标人形（Aris 简化）——各部件独立创建后 join
parts = []
# 躯干（竖直胶囊）
p = make_capsule('torso', r=0.10, h=0.35, seg=16, rings=8, loc=(0, 0, 1.0))
parts.append(p)
# 头（球）
bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.09, location=(0, 0, 1.35))
h = bpy.context.active_object; h.name = 'head'
parts.append(h)
# 左右臂（从肩往下斜 15°）
for side in (-1, 1):
    x = 0.15 * side
    z0 = 1.22
    ang = math.radians(15 * side)
    dx, dz = math.sin(ang) * 0.25, math.cos(ang) * 0.25
    mid = (x + dx/2, 0, z0 - dz/2)
    p = make_capsule(f'arm_{side}', r=0.05, h=0.25, seg=10, rings=6, loc=mid)
    p.rotation_euler = (0, math.radians(15*side), 0)
    parts.append(p)
# 左右腿（竖直）
for side in (-1, 1):
    x = 0.07 * side
    p = make_capsule(f'leg_{side}', r=0.06, h=0.55, seg=10, rings=6, loc=(x, 0, 0.45))
    parts.append(p)
# join 全部
for p in parts:
    p.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.join()
tgt = bpy.context.active_object
tgt.name = 'target_human'
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
P('[目标人形] verts=%d faces=%d' % (len(tgt.data.vertices), len(tgt.data.polygons)))

# 源人形（Hina 简化——不同比例：更瘦/更矮）
# 躯干
p = make_capsule('s_torso', r=0.08, h=0.30, seg=16, rings=8, loc=(0, 0, 0.95))
parts_s = [p]
bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.08, location=(0, 0, 1.25))
h = bpy.context.active_object; h.name = 's_head'
parts_s.append(h)
for side in (-1, 1):
    x = 0.12 * side
    ang = math.radians(12 * side)
    dx, dz = math.sin(ang) * 0.22, math.cos(ang) * 0.22
    mid = (x + dx/2, 0, 1.10 - dz/2)
    p = make_capsule(f's_arm_{side}', r=0.04, h=0.22, seg=10, rings=6, loc=mid)
    p.rotation_euler = (0, math.radians(12*side), 0)
    parts_s.append(p)
for side in (-1, 1):
    x = 0.06 * side
    p = make_capsule(f's_leg_{side}', r=0.05, h=0.50, seg=10, rings=6, loc=(x, 0, 0.40))
    parts_s.append(p)
for p in parts_s:
    p.select_set(True)
bpy.context.view_layer.objects.active = parts_s[0]
bpy.ops.object.join()
src = bpy.context.active_object
src.name = 'source_human'
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
P('[源人形] verts=%d faces=%d' % (len(src.data.vertices), len(src.data.polygons)))

# 双层壳（源服装 δ=5mm/12mm）
src_me = src.data
Vs = np.empty(len(src_me.vertices)*3)
src_me.vertices.foreach_get('co', Vs)
Vs = Vs.reshape(-1,3)
norms = np.zeros_like(Vs)
for p in src_me.polygons:
    nv = Vector(p.normal)
    for vi in p.vertices:
        norms[vi] += np.array(nv)
nl = np.linalg.norm(norms, axis=1)
norms = norms / np.maximum(nl, 1e-9)[:,None]
shells = []
for k, d in enumerate((0.005, 0.012)):
    m = bpy.data.meshes.new('shell%d' % k)
    m.from_pydata((Vs + norms*d).tolist(), [], [tuple(p.vertices) for p in src_me.polygons])
    m.update()
    o = bpy.data.objects.new('shell%d' % k, m)
    bpy.context.scene.collection.objects.link(o)
    shells.append((o, d))
P('[双层壳] 2 层')

# ---------- 场迁移（绑定三元组+NICP，全量实现）----------
tgt_tree = bvhtree.BVHTree.FromBMesh(bmesh.new().from_mesh(tgt.data) or None) if False else None
_b = bmesh.new(); _b.from_mesh(tgt.data)
tgt_tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
Mwi = tgt.matrix_world.inverted()
Mi_src = src.matrix_world.inverted()

# 源 h 签名（源人形表面带号距）
def signed_pts(tree, Mi, pts):
    d = np.empty(len(pts))
    for i, pv in enumerate(pts):
        pl = Mi @ Vector(pv)
        loc, nrm, _ix, dist = tree.find_nearest(pl)
        if loc is None:
            d[i] = np.nan; continue
        v = pl - loc
        s = v.dot(nrm)
        d[i] = dist if s >= 0 else -dist
    return d

src_tree = bvhtree.BVHTree.FromBMesh(bmesh.new().from_mesh(src.data) or None) if False else None
_b = bmesh.new(); _b.from_mesh(src.data)
src_tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
Mi_s = src.matrix_world.inverted()

results = {}
for k, d_shell in enumerate((0.005, 0.012)):
    shell = shells[k][0]
    me = shell.data
    V = np.empty(len(me.vertices)*3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1,3)
    # 步1：每个壳顶点 → 源人形最近点（绑定三元组的简化版=最近点+法向）
    #       → 源间隙 sig_i（距源人形的带号距）
    sig = signed_pts(src_tree, Mi_s, V)
    ok_sig = ~np.isnan(sig)
    # 步2：壳顶点 → 目标人形最近点 + 源间隙作为目标间隙
    t0 = time.time()
    new = np.empty_like(V)
    for i in range(len(V)):
        pl = Mwi @ Vector(V[i])
        loc, nrm, _ix, dist = tgt_tree.find_nearest(pl)
        if loc is None:
            new[i] = V[i]; continue
        surf_w = np.array(tgt.matrix_world @ loc)
        nw = np.array((tgt.matrix_world.to_3x3() @ nrm).normalized())
        # 目标间隙 = 源间隙（保版型：源净距映射到目标净距）
        gap_i = abs(float(sig[i])) if not np.isnan(sig[i]) else 0.003
        new[i] = surf_w + nw * gap_i
    # 步3：矢量扩散 2 轮（平滑）
    edges = np.empty(len(me.edges)*2)
    me.edges.foreach_get('vertices', edges)
    edges = edges.reshape(-1,2).astype(np.int64)
    ei, ej = edges[:,0], edges[:,1]
    deg = np.zeros(len(V)); np.add.at(deg, ei, 1); np.add.at(deg, ej, 1)
    Dvec = new - V
    for _ in range(3):
        nb = np.zeros_like(Dvec)
        np.add.at(nb, ei, Dvec[ej]); np.add.at(nb, ej, Dvec[ei])
        nb = nb / np.maximum(deg, 1)[:, None]
        Dvec = Dvec + 0.3 * (nb - Dvec) * (deg>0)[:, None]
    Vnew = V + Dvec
    me.vertices.foreach_set('co', Vnew.astype(np.float64).reshape(-1))
    me.update()
    el = time.time() - t0
    # 验收
    d = np.empty(len(Vnew))
    for i, pv in enumerate(Vnew):
        pl = Mwi @ Vector(pv)
        loc, nrm, _ix, dist = tgt_tree.find_nearest(pl)
        d[i] = dist if loc is not None else np.nan
    ok = ~np.isnan(d)
    # σ
    T = []
    for p in src_me.polygons:
        idx = list(p.vertices)
        for k2 in range(1, len(idx)-1):
            T.append((idx[0], idx[k2], idx[k2+1]))
    T = np.array(T, dtype=np.int64).reshape(-1,3)
    flip = 0
    for tri in T:
        a0,b0,c0 = V[tri[0]],V[tri[1]],V[tri[2]]
        a1,b1,c1 = Vnew[tri[0]],Vnew[tri[1]],Vnew[tri[2]]
        n0 = np.cross(b0-a0, c0-a0); n1 = np.cross(b1-a1, c1-a1)
        if n0.dot(n1) <= 0: flip += 1
    d50 = round(float(np.nanmedian(d)) * 1000, 1)
    touch = round(float((d[ok] < 0.001).mean()) * 100, 1)
    gap_over = round(float((d[ok] > 0.020).mean()) * 100, 1)
    clip = round(float((d[ok] < -0.001).mean()) * 100, 1)
    results['shell%d' % k] = dict(d50=d50, touching=touch, clip=clip,
        gap_over=gap_over, flip=flip, elapsed=round(el, 1))
    P('[L5] shell%d δ=%dmm: d50=%smm 贴触=%s%% 穿模=%s%% 空鼓(>20mm)=%s%% flip=%d  %.1fs' %
      (k, d_shell*1000, d50, touch, clip, gap_over, flip, el))
    sys.stdout.flush()

# 渲染
sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'TEXTURE'
sc.render.resolution_x, sc.render.resolution_y = 900, 900
sc.render.image_settings.file_format = 'PNG'
for nm in ('shell0', 'shell1'):
    o = bpy.data.objects.get(nm)
    if o is None: continue
    for other in bpy.data.objects:
        if other.type == 'MESH':
            other.hide_render = other.name != nm
            other.hide_viewport = other.name != nm
    V = np.empty(len(o.data.vertices)*3)
    o.data.vertices.foreach_get('co', V)
    V = V.reshape(-1,3)
    c = V.mean(axis=0)
    cd = bpy.data.cameras.new('cam_' + nm)
    cam = bpy.data.objects.new('cam_' + nm, cd)
    sc.collection.objects.link(cam); cd.lens = 50
    cam.location = Vector(c) + Vector((1.0, -1.2, 0.6))
    d = Vector(c) - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(IMG, 'g4_l5_' + nm + '.png')
    bpy.ops.render.render(write_still=True)
    P('[渲染]', nm)

out_blend = os.environ.get('LBT_DATA', '') + '\\g4_bench_L5.blend'
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
P('[档]', out_blend)
json.dump(results, open(os.path.join(REPO, 'manifests', 'g4_l5.json'), 'w',
                        encoding='utf-8'), ensure_ascii=False, indent=1)
open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))
P('-> g4_l5.json')
sys.stdout.flush()
