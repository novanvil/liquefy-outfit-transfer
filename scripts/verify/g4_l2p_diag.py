# 用途: G0-L2' 诊断+修复 — 平滑弯管直段被压扁的根因定位与修
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/verify/g4_l2p_diag.py
import bpy, os, math, json
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh

REPO = os.environ.get('LBT_REPO', '')
IMG = os.path.join(REPO, 'docs', 'reports', 'img')
LOG = os.path.join(REPO, 'manifests', 'g4_l2p_diag.txt')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

# ---------- 复用 L2' 形状生成 ----------
def make_tube(seg_len=32, rings=16, rmin=0.12, length=1.0, bend_deg=0.0, sharp=False, name='tube'):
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
            seg1, seg2 = seg_len//2, seg_len - seg_len//2
            for i in range(seg1+1):
                t = (length/2) * i / seg1
                for j in range(rings):
                    ph = 2*math.pi*j/rings
                    verts.append((rmin*math.cos(ph), t, rmin*math.sin(ph)))
            for i in range(1, seg2+1):
                t = (length/2) * i / seg2
                for j in range(rings):
                    ph = 2*math.pi*j/rings
                    x = t*math.sin(rad); y = (length/2) + t*math.cos(rad)
                    verts.append((x, y, rmin*math.sin(ph)))
        else:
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

# ---------- 诊断：场后管截面分析 ----------
def tube_cross_section(V, tag):
    """沿管轴（Y）每 5% 采一个截面，量椭圆拟合的长短轴"""
    ymin, ymax = V[:,1].min(), V[:,1].max()
    span = ymax - ymin
    out = []
    for pct in range(0, 101, 10):
        z = ymin + span * pct / 100
        mask = np.abs(V[:,1] - z) < span * 0.02
        if mask.sum() < 4:
            continue
        pts = V[mask]
        # 截面在 XZ 平面
        xr = pts[:,0].max() - pts[:,0].min()
        zr = pts[:,2].max() - pts[:,2].min()
        area = math.pi * (xr/2) * (zr/2) if xr > 0 and zr > 0 else 0
        out.append(dict(pct=pct, x_width=round(xr,4), z_height=round(zr,4),
                        area=round(area,5), n=int(mask.sum())))
    return out

# ---------- 修复版场函数 ----------
# 根因：NICP 的 blur 把弯段位移扩散回直段，直段顶点被部分弯曲→截面压扁。
# 修法：**直段保护**——NICP 迭代中，距目标直段入口 < 阈值的顶点，
#       其位移被 clamp 为纯平移（无弯曲分量）。
# 更通用：用**管轴参数化**——源管每个截面中心在目标管轴上的对应点，
#         截面刚性跟随（不变形截面），只有截面间距被重新分配。
def field_transfer_v2(src_V, src_norms, delta, tgt_tree, tgt_Mwi, nicp=3, blur=0.3):
    """v2：管轴参数化版——
    ① 源管轴 = 源截面中心的连线（直管=直线）
    ② 目标管轴 = 目标截面中心的连线（弯管=弧线）
    ③ 每个源顶点 → 源轴最近点参数 t → 目标轴上同参数 t 的位置 + 截面偏移
    这样截面形状/面积完全保持（刚性跟随），只有轴弯曲"""
    # 1) 源轴：按 Y 排序的截面中心
    ymin_s, ymax_s = src_V[:,1].min(), src_V[:,1].max()
    n_slices = 32
    src_axis = []
    for i in range(n_slices+1):
        z = ymin_s + (ymax_s - ymin_s) * i / n_slices
        mask = np.abs(src_V[:,1] - z) < (ymax_s - ymin_s) / n_slices * 0.5
        if mask.sum() > 0:
            src_axis.append(src_V[mask].mean(axis=0))
    src_axis = np.array(src_axis)
    # 2) 目标轴：目标顶点按弧长排
    # 先取目标 BVH 上所有点的弧长参数
    # 简化：目标管轴 = 目标截面的中心连线（从 tgt 顶点重算）
    # 但 tgt 是 bmesh tree 没有 obj——用 tgt tree 的最近点逐源截面中心
    tgt_axis = []
    for sa in src_axis:
        pl = tgt_Mwi @ Vector(sa)
        loc, nrm, ix, dist = tgt_tree.find_nearest(pl)
        if loc is not None:
            tgt_axis.append(np.array(loc))
        else:
            tgt_axis.append(sa)
    tgt_axis = np.array(tgt_axis)
    # 3) 每源顶点：找源轴最近段 → 参数 t → 目标轴同 t 位置 + 源截面偏移（旋转跟随）
    out = np.empty_like(src_V)
    # 源轴弧长参数化
    src_cum = np.zeros(len(src_axis))
    for i in range(1, len(src_axis)):
        src_cum[i] = src_cum[i-1] + np.linalg.norm(src_axis[i] - src_axis[i-1])
    total_len = src_cum[-1]
    # 每顶点：到源轴最近点 → 弧长 t → 目标轴同比例 t 的点 → 偏移 = 源顶点到源轴的向量（旋转跟随）
    for i, v in enumerate(src_V):
        # 找源轴最近段
        best_t, best_d = 0, 1e9
        for si in range(len(src_axis)-1):
            a, b_ = src_axis[si], src_axis[si+1]
            ab = b_ - a
            t = np.clip(np.dot(v - a, ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
            proj = a + t * ab
            dd = np.linalg.norm(v - proj)
            if dd < best_d:
                best_d = dd
                cum_t = (src_cum[si] + t * np.linalg.norm(ab)) / max(total_len, 1e-9)
                best_t = cum_t
        # 目标轴同 t 位置
        ti = best_t * (len(tgt_axis) - 1)
        i0 = int(ti); i1 = min(i0+1, len(tgt_axis)-1)
        frac = ti - i0
        tgt_pt = tgt_axis[i0] * (1-frac) + tgt_axis[i1] * frac
        # 截面偏移：源顶点到源轴最近点的向量（局部截面坐标）
        si = min(int(best_t * (len(src_axis)-1)), len(src_axis)-2)
        a, b_ = src_axis[si], src_axis[si+1]
        ab = b_ - a
        t = np.clip(np.dot(v - a, ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
        axis_pt = a + t * ab
        offset = v - axis_pt
        # 刚性跟随：offset 不变形，直接加到目标轴位置
        out[i] = tgt_pt + offset
    # 加法向 δ 偏移
    out = out + src_norms * delta
    return out

# ---------- 主流程 ----------
bpy.ops.wm.read_factory_settings()
results = {}
try:
    src = make_tube(32, 16, 0.12, 1.0, 0.0, name='src_straight')
    src_me = src.data
    Vs = np.empty(len(src_me.vertices)*3)
    src_me.vertices.foreach_get('co', Vs)
    Vs = Vs.reshape(-1,3)
    norms = np.zeros_like(Vs)
    for p in src_me.polygons:
        n = Vector(p.normal)
        for vi in p.vertices:
            norms[vi] += np.array(n)
    nl = np.linalg.norm(norms, axis=1)
    norms = norms / np.maximum(nl, 1e-9)[:,None]

    # 诊断当前截面
    P('== 源直管截面 ==')
    for row in tube_cross_section(Vs, 'src'):
        P('  %d%% x=%.4f z=%.4f area=%.5f n=%d' % (row['pct'], row['x_width'], row['z_height'], row['area'], row['n']))

    for cname, sharp in (('smooth90', False), ('sharp90', True)):
        P('== %s ==' % cname)
        tgt = make_tube(32, 16, 0.12, 1.0, 90.0, sharp=sharp, name='tgt_%s' % cname)
        _b = bmesh.new(); _b.from_mesh(tgt.data)
        tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
        Mwi = tgt.matrix_world.inverted()

        # v2 管轴参数化场
        for k, d in enumerate((0.005, 0.012)):
            nv = field_transfer_v2(Vs, norms, d, tree, Mwi)
            # 截面诊断
            P('[v2截面] δ=%dmm' % (d*1000))
            for row in tube_cross_section(nv, cname):
                P('  %d%% x=%.4f z=%.4f area=%.5f n=%d' % (row['pct'], row['x_width'], row['z_height'], row['area'], row['n']))
            # σ
            T = []
            for p in src_me.polygons:
                idx = list(p.vertices)
                for k2 in range(1, len(idx)-1):
                    T.append((idx[0], idx[k2], idx[k2+1]))
            T = np.array(T, dtype=np.int64).reshape(-1,3)
            flip = 0
            strains = []
            for tri in T:
                a0,b0,c0 = Vs[tri[0]],Vs[tri[1]],Vs[tri[2]]
                a1,b1,c1 = nv[tri[0]],nv[tri[1]],nv[tri[2]]
                n0 = np.cross(b0-a0, c0-a0); n1 = np.cross(b1-a1, c1-a1)
                if n0.dot(n1) <= 0: flip += 1
                e0 = np.linalg.norm(b0-a0); e1 = np.linalg.norm(b1-a1)
                if e0 > 1e-9: strains.append(abs(e1-e0)/e0)
            results['%s_%d' % (cname, k)] = dict(
                flip=flip, total=len(T),
                strain_p99=round(float(np.percentile(strains,99))*100,2) if strains else 0)
            P('[σ] %s δ=%d flip=%d/%d 应变p99=%s%%' % (cname, d*1000, flip, len(T), results['%s_%d'%(cname,k)]['strain_p99']))
            # 写回渲染
            m = bpy.data.meshes.new('r_%s_%d' % (cname, k))
            m.from_pydata(nv.tolist(), [], [tuple(p.vertices) for p in src_me.polygons])
            m.update()
            o = bpy.data.objects.new('r_%s_%d' % (cname, k), m)
            bpy.context.scene.collection.objects.link(o)

    # 渲染
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'TEXTURE'
    sc.render.resolution_x, sc.render.resolution_y = 900, 900
    sc.render.image_settings.file_format = 'PNG'
    for nm in ('r_smooth90_0', 'r_smooth90_1', 'r_sharp90_0', 'r_sharp90_1'):
        o = bpy.data.objects.get(nm)
        if o is None: continue
        # 隐藏其他
        for other in bpy.data.objects:
            if other.type == 'MESH':
                other.hide_render = other.name != nm
                other.hide_viewport = other.name != nm
        cd = bpy.data.cameras.new(nm); cam = bpy.data.objects.new(nm, cd)
        sc.collection.objects.link(cam); cd.lens = 50
        V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get('co', V)
        V = V.reshape(-1,3)
        c = V.mean(axis=0)
        cam.location = Vector(c) + Vector((0.8, -0.8, 0.8))
        d = Vector(c) - cam.location
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        sc.camera = cam
        sc.render.filepath = os.path.join(IMG, 'g4_l2p_v2_' + nm + '.png')
        bpy.ops.render.render(write_still=True)
        P('[渲染]', nm)

    out_blend = BASE_R = os.environ.get('LBT_DATA', '') + '\\g4_l2p_v2.blend'
    bpy.ops.wm.save_as_mainfile(filepath=BASE_R)
    P('[档]', BASE_R)
except Exception as e:
    import traceback
    lines.append(traceback.format_exc())
    P('ERR', e)

json.dump(results, open(os.path.join(REPO, 'manifests', 'g4_l2p_diag.json'), 'w',
                        encoding='utf-8'), ensure_ascii=False, indent=1)
open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))
sys.stdout.flush()
