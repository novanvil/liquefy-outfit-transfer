# 用途: G0-L2' 直管→弯管（同拓扑曲率测试）——平滑弯管 vs 尖锐弯管 + 渲染证据
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/verify/g4_bench_l2p.py
# 输出图: docs/reports/img/g4_l2p_*.png（源/目标/双层壳迁移结果并排）
import bpy, sys, os, json, math
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh

REPO = os.environ.get('LBT_REPO', '')
IMG = os.path.join(REPO, 'docs', 'reports', 'img')
LOG = os.path.join(REPO, 'manifests', 'g4_l2p_log.txt')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

# ---------- 同拓扑管族 ----------
def make_tube(seg_len=32, rings=16, rmin=0.12, length=1.0, bend_deg=0.0, sharp=False, name='tube'):
    """直管（bend=0）或弯管。sharp=True 用 1 段折弯（尖角），否则圆弧扫掠（平滑）。"""
    mesh = bpy.data.meshes.new(name)
    verts, faces = [], []
    if bend_deg == 0:
        for i in range(seg_len+1):
            t = length * i / seg_len
            for j in range(rings):
                ph = 2*math.pi*j/rings
                verts.append((rmin*math.cos(ph), t, rmin*math.sin(ph)))
    else:
        rad = math.radians(bend_deg)
        if sharp:
            # 尖锐弯：两段直管在折点相接
            seg1, seg2 = seg_len//2, seg_len - seg_len//2
            for i in range(seg1+1):
                t = (length/2) * i / seg1
                for j in range(rings):
                    ph = 2*math.pi*j/rings
                    c, s = math.cos(ph), math.sin(ph)
                    verts.append((rmin*c, t, rmin*s))
            for i in range(1, seg2+1):
                t = (length/2) * i / seg2
                for j in range(rings):
                    ph = 2*math.pi*j/rings
                    c, s = math.cos(ph), math.sin(ph)
                    x = t*math.sin(rad); y = (length/2) + t*math.cos(rad)
                    verts.append((x, y, rmin*s))
        else:
            # 平滑圆弧
            Rmaj = 0.3
            arc_len = Rmaj * rad
            straight = max(length - arc_len, 0.0)
            for i in range(seg_len+1):
                t_along = length * i / seg_len
                if t_along <= straight:
                    cx, cy, th = 0.0, t_along, 0.0
                else:
                    th = (t_along - straight) / Rmaj
                    cx = Rmaj*(1-math.cos(th)); cy = straight + Rmaj*math.sin(th)
                nx, ny = -math.sin(th), math.cos(th)
                nrm = Vector((nx, 0, ny))
                bino = Vector((0, 0, 1)).cross(nrm)
                for j in range(rings):
                    ph = 2*math.pi*j/rings
                    d = rmin*math.cos(ph)*nrm + rmin*math.sin(ph)*bino
                    verts.append((cx + d.x, cy + d.y, d.z))
    for i in range(seg_len):
        for j in range(rings):
            j2 = (j+1) % rings
            a = i*rings + j; b_ = i*rings + j2
            c = (i+1)*rings + j2; d2 = (i+1)*rings + j
            faces.append((a, b_, c, d2))
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    return o

# ---------- 双层壳 ----------
def make_double_shell(src_obj, deltas=(0.005, 0.012), tag='s'):
    src_mesh = src_obj.data
    Vs = np.empty(len(src_mesh.vertices)*3)
    src_mesh.vertices.foreach_get('co', Vs)
    Vs = Vs.reshape(-1,3)
    norms = np.zeros_like(Vs)
    for p in src_mesh.polygons:
        n = Vector(p.normal)
        for vi in p.vertices:
            norms[vi] += np.array(n)
    nl = np.linalg.norm(norms, axis=1)
    norms = norms / np.maximum(nl, 1e-9)[:,None]
    layers = []
    for k, d in enumerate(deltas):
        m = bpy.data.meshes.new('sh%s%d' % (tag, k))
        m.from_pydata((Vs + norms*d).tolist(), [], [tuple(p.vertices) for p in src_mesh.polygons])
        m.update()
        o = bpy.data.objects.new('sh%s_L%d' % (tag, k), m)
        bpy.context.scene.collection.objects.link(o)
        layers.append((o, d))
    return layers

# ---------- 场函数（L1 定案版 + NICP）----------
def field_transfer(shell_obj, delta, tgt_tree, tgt_Mwi, nicp_iters=5, blur_lambda=0.4):
    me = shell_obj.data
    V = np.empty(len(me.vertices)*3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1,3)
    e = np.empty(len(me.edges)*2)
    me.edges.foreach_get('vertices', e)
    edges = e.reshape(-1,2).astype(np.int64)
    ei, ej = edges[:,0], edges[:,1]
    deg = np.zeros(len(V)); np.add.at(deg, ei, 1); np.add.at(deg, ej, 1)
    C = np.zeros_like(V)
    for i, p in enumerate(V):
        pl = tgt_Mwi @ Vector(p)
        loc, nrm, ix, dist = tgt_tree.find_nearest(pl)
        if loc is not None:
            C[i] = np.array(Vector(p - pl) + loc) - p
    for it in range(nicp_iters):
        nb = np.zeros_like(C)
        np.add.at(nb, ei, C[ej]); np.add.at(nb, ej, C[ei])
        nb = nb / np.maximum(deg,1)[:,None]
        C = C + blur_lambda * (nb - C) * (deg>0)[:,None]
        for i, p in enumerate(V + C):
            pl = tgt_Mwi @ Vector(p)
            loc, nrm, ix, dist = tgt_tree.find_nearest(pl)
            if loc is not None:
                tgt_w = Vector(p - pl) + loc
                new_d = np.array(tgt_w) - V[i]
                if np.linalg.norm(new_d) <= np.linalg.norm(C[i]) * 1.3:
                    C[i] = new_d
    out = np.empty_like(V)
    for i, p in enumerate(V):
        surface_p = p + C[i]
        pl = tgt_Mwi @ Vector(surface_p)
        loc, nrm, ix, dist = tgt_tree.find_nearest(pl)
        if loc is None:
            out[i] = surface_p; continue
        tgt_w = Vector(surface_p - pl) + loc
        nw = (tgt_Mwi.inverted().to_3x3() @ nrm).normalized()
        out[i] = np.array(tgt_w + nw * delta)
    return out

def verify(shell_obj, newV, delta, tgt_tree, tgt_Mwi):
    me = shell_obj.data
    d = np.empty(len(newV))
    for i, p in enumerate(newV):
        pl = tgt_Mwi @ Vector(p)
        loc, nrm, ix, dist = tgt_tree.find_nearest(pl)
        d[i] = dist if loc is not None else np.nan
    lo, hi = delta*0.5, delta*1.5
    clip = float((d < lo*0.3).mean())*100
    gap = float((d > hi*2.0).mean())*100
    in_band = float(((d>=lo)&(d<=hi)).mean())*100
    T = []
    for p in me.polygons:
        idx = list(p.vertices)
        for k in range(1, len(idx)-1):
            T.append((idx[0], idx[k], idx[k+1]))
    T = np.array(T, dtype=np.int64).reshape(-1,3)
    V0 = np.empty(len(me.vertices)*3)
    me.vertices.foreach_get('co', V0)
    V0 = V0.reshape(-1,3)
    flip, strains = 0, []
    for tri in T:
        a0,b0,c0 = V0[tri[0]],V0[tri[1]],V0[tri[2]]
        a1,b1,c1 = newV[tri[0]],newV[tri[1]],newV[tri[2]]
        n0 = np.cross(b0-a0, c0-a0); n1 = np.cross(b1-a1, c1-a1)
        if n0.dot(n1) <= 0: flip += 1
        e0 = np.linalg.norm(b0-a0); e1 = np.linalg.norm(b1-a1)
        if e0 > 1e-9: strains.append(abs(e1-e0)/e0)
    return dict(clip=round(clip,2), gap=round(gap,2), in_band=round(in_band,1),
                flip=flip, n=len(T),
                strain_p99=round(float(np.percentile(strains,99))*100,2) if strains else 0)

def render(name, cam_loc, target=(0,0.5,0)):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'
    sc.display.shading.color_type = 'TEXTURE'
    sc.render.resolution_x, sc.render.resolution_y = 900, 900
    sc.render.image_settings.file_format = 'PNG'
    cd = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam); cd.lens = 50
    cam.location = cam_loc
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(IMG, name + '.png')
    bpy.ops.render.render(write_still=True)
    P('[渲染]', name + '.png')

# ---------- 主流程 ----------
bpy.ops.wm.read_factory_settings()
results = {}
try:
    src = make_tube(32, 16, 0.12, 1.0, 0.0, name='src_straight')
    P('[场景] 源直管 32x16 r=0.12 L=1.0')

    cases = [('smooth90', False), ('sharp90', True)]
    for cname, sharp in cases:
        tgt = make_tube(32, 16, 0.12, 1.0, 90.0, sharp=sharp, name='tgt_%s' % cname)
        tgt.hide_render = False
        _b = bmesh.new(); _b.from_mesh(tgt.data)
        tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
        Mwi = tgt.matrix_world.inverted()
        shells = make_double_shell(src, (0.005, 0.012), tag=cname[:2])
        for o, d in shells:
            nv = field_transfer(o, d, tree, Mwi)
            r = verify(o, nv, d, tree, Mwi)
            o.data.vertices.foreach_set('co', nv.astype(np.float64).reshape(-1))
            o.data.update()
            key = '%s_%s' % (cname, o.name)
            results[key] = r
            P('L2p %s δ=%dmm: clip=%s%% gap=%s%% 带内=%s%% flip=%d/%d 应变p99=%s%%' %
              (cname, d*1000, r['clip'], r['gap'], r['in_band'], r['flip'], r['n'], r['strain_p99']))
        tgt.hide_viewport = True; tgt.hide_render = True
        for o, d in shells:
            o.hide_viewport = True; o.hide_render = True

    # 渲染组 1：源直管 + 双层壳（迁移前）
    src.hide_viewport = True; src.hide_render = True
    for o in bpy.data.objects:
        if o.name.startswith('sm') or o.name.startswith('sh'):
            o.hide_viewport = True; o.hide_render = True
    # 重新展示：源+壳
    src.hide_viewport = False; src.hide_render = False
    for o in bpy.data.objects:
        if o.name.startswith('sm'):
            o.hide_viewport = False; o.hide_render = False
    render('g4_l2p_src_straight', (1.8, 0.5, 1.4))
    src.hide_viewport = True; src.hide_render = True
    for o in bpy.data.objects:
        if o.name.startswith('sm'):
            o.hide_viewport = True; o.hide_render = True

    # 渲染组 2/3：平滑/尖锐弯管目标 + 迁移后双层壳
    for cname in ('smooth90', 'sharp90'):
        tgt = bpy.data.objects.get('tgt_%s' % cname)
        tgt.hide_viewport = False; tgt.hide_render = False
        for o in bpy.data.objects:
            if o.name.startswith(cname[:2] + '_L') or o.name.startswith('sh' + cname[:2]):
                pass
        for o in bpy.data.objects:
            if o.name.startswith('sh%s' % cname[:2]):
                o.hide_viewport = False; o.hide_render = False
        render('g4_l2p_%s_result' % cname, (1.8, 0.5, 1.4))
        tgt.hide_viewport = True; tgt.hide_render = True
        for o in bpy.data.objects:
            if o.name.startswith('sh%s' % cname[:2]):
                o.hide_viewport = True; o.hide_render = True

    out_blend = os.environ.get('LBT_DATA', '') + '\\g4_bench_L2p.blend'
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    P('[档]', out_blend)
except Exception as e:
    import traceback
    lines.append(traceback.format_exc())
    P('ERR', e)

json.dump(results, open(os.path.join(REPO, 'manifests', 'g4_l2p.json'), 'w',
                        encoding='utf-8'), ensure_ascii=False, indent=1)
open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))
P('-> g4_l2p.json')
sys.stdout.flush()
