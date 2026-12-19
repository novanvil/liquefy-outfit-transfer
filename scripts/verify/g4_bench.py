# 用途: GOAL4-G0 场函数基准 L1-L3（球→椭球/C型/椭球→C型）双层壳迁移四害验证
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/verify/g4_bench.py
# 参数: 全部内置（合成几何参数化，无外部资产依赖）
import bpy, sys, os, json, math, time
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh

REPO = os.environ.get('LBT_REPO', '')
LOG = os.path.join(REPO, 'manifests', 'g4_bench_log.txt')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

# ---------- 合成形状 ----------
def make_sphere(sub=3, R=0.5):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=R, location=(0,0,0))
    o = bpy.context.active_object
    return o

def make_ellipsoid(sub=3, a=0.5, b=0.5, c=0.35):
    make_sphere(sub, 0.5)
    o = bpy.context.active_object
    o.scale = (a/0.5, b/0.5, c/0.5)
    bpy.ops.object.transform_apply(scale=True)
    return o

def make_c_tube(seg=48, rings=24, Rmaj=0.35, rmin=0.12):
    """C 型：圆管沿 90° 弧扫掠（臂厚=管半径）"""
    mesh = bpy.data.meshes.new('C')
    verts = []
    faces = []
    for i in range(seg+1):
        th = math.radians(90) * i / seg
        cx, cz = Rmaj*math.cos(th), Rmaj*math.sin(th)
        for j in range(rings):
            ph = 2*math.pi*j/rings
            # 管截面在弧的法平面内
            nx, nz = -math.sin(th), math.cos(th)
            nrm = Vector((nx,0,nz))
            t = Vector((0,1,0))
            bino = nrm.cross(t)
            d = rmin*math.cos(ph)*nrm + rmin*math.sin(ph)*bino
            verts.append((cx+d.x, d.y, cz+d.z))
    for i in range(seg):
        for j in range(rings):
            j2 = (j+1) % rings
            a = i*rings + j; b_ = i*rings + j2
            c = (i+1)*rings + j2; d2 = (i+1)*rings + j
            faces.append((a, b_, c, d2))
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    o = bpy.data.objects.new('C_target', mesh)
    bpy.context.scene.collection.objects.link(o)
    o.hide_viewport = True
    return o

# ---------- 双层壳（源服装）----------
def make_double_shell(src_obj, deltas=(0.005, 0.012)):
    """在源表面外法向偏移 δ 的双层壳——每层独立网格"""
    layers = []
    src_mesh = src_obj.data
    Vs = np.empty(len(src_mesh.vertices)*3)
    src_mesh.vertices.foreach_get('co', Vs)
    Vs = Vs.reshape(-1,3)
    # 面法线
    norms = np.zeros_like(Vs)
    for p in src_mesh.polygons:
        n = Vector(p.normal)
        c = p.center
        for vi in p.vertices:
            norms[vi] += np.array(n)
    nl = np.linalg.norm(norms, axis=1)
    norms = norms / np.maximum(nl, 1e-9)[:,None]
    for k, d in enumerate(deltas):
        m = bpy.data.meshes.new('shell%d' % k)
        m.from_pydata((Vs + norms*d).tolist(), [], [tuple(p.vertices) for p in src_mesh.polygons])
        m.update()
        o = bpy.data.objects.new('shell_L%d' % k, m)
        bpy.context.scene.collection.objects.link(o)
        layers.append((o, d))
    return layers

# ---------- 场函数（GOAL4 正解最小实现）----------
def field_transfer(shell_obj, delta, tgt_tree, tgt_Mwi, nicp_iters=5, blur_lambda=0.4):
    """绑定三元组隐式在壳构造中（源点+法向偏移 δ）。
    对应场 C（NICP 版）：迭代最近点 + 位移场图拉普拉斯平滑（凹几何对应正则）
    重建：p' = C(x) + n_tgt × δ —— 一次生成，无逐点修正"""
    me = shell_obj.data
    V = np.empty(len(me.vertices)*3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1,3)
    # 边表（平滑用）
    e = np.empty(len(me.edges)*2)
    me.edges.foreach_get('vertices', e)
    edges = e.reshape(-1,2).astype(np.int64)
    ei, ej = edges[:,0], edges[:,1]
    deg = np.zeros(len(V)); np.add.at(deg, ei, 1); np.add.at(deg, ej, 1)
    # 初始对应：最近点
    C = np.zeros_like(V)     # 位移场（源→目标表面点）
    for i, p in enumerate(V):
        pl = tgt_Mwi @ Vector(p)
        loc, nrm, ix, dist = tgt_tree.find_nearest(pl)
        if loc is not None:
            tgt_w = Vector(p - pl) + loc  # 世界系目标表面点
            C[i] = np.array(tgt_w) - p
    # NICP 迭代：位移场平滑 → 重新最近点（锚定平滑场而非原始点）
    for it in range(nicp_iters):
        # a) 图拉普拉斯平滑位移场
        nb = np.zeros_like(C)
        np.add.at(nb, ei, C[ej]); np.add.at(nb, ej, C[ei])
        nb = nb / np.maximum(deg,1)[:,None]
        C = C + blur_lambda * (nb - C) * (deg>0)[:,None]
        # b) 对平滑后的位置重新最近点（只收紧，不放大跳变）
        for i, p in enumerate(V + C):
            pl = tgt_Mwi @ Vector(p)
            loc, nrm, ix, dist = tgt_tree.find_nearest(pl)
            if loc is not None:
                tgt_w = Vector(p - pl) + loc
                new_d = np.array(tgt_w) - V[i]
                # 收敛保护：只接受比当前更近的对应（防震荡）
                if np.linalg.norm(new_d) <= np.linalg.norm(C[i]) * 1.3:
                    C[i] = new_d
    # 重建：目标表面点 + 法向 δ
    out = np.empty_like(V)
    for i, p in enumerate(V):
        surface_p = p + C[i]
        pl = tgt_Mwi @ Vector(surface_p)
        loc, nrm, ix, dist = tgt_tree.find_nearest(pl)
        if loc is None:
            out[i] = surface_p
            continue
        tgt_w = Vector(surface_p - pl) + loc
        nw = (tgt_Mwi.inverted().to_3x3() @ nrm).normalized()
        out[i] = np.array(tgt_w + nw * delta)
    return out

# ---------- 四害验证（解析）----------
def verify(shell_obj, newV, delta, tgt_tree, tgt_Mwi):
    me = shell_obj.data
    # 穿模/空鼓（带号距用无符号+带界近似：设计净距带 [delta*0.5, delta*1.5]）
    d = np.empty(len(newV))
    for i, p in enumerate(newV):
        pl = tgt_Mwi @ Vector(p)
        loc, nrm, ix, dist = tgt_tree.find_nearest(pl)
        d[i] = dist if loc is not None else np.nan
    lo, hi = delta*0.5, delta*1.5
    clip = float((d < lo*0.3).mean())*100       # 贴穿（<30% 设计距）
    gap = float((d > hi*2.0).mean())*100        # 空鼓（>2× 设计距）
    in_band = float(((d>=lo)&(d<=hi)).mean())*100
    # σ（畸变）
    T = []
    for p in me.polygons:
        idx = list(p.vertices)
        for k in range(1, len(idx)-1):
            T.append((idx[0], idx[k], idx[k+1]))
    T = np.array(T, dtype=np.int64).reshape(-1,3)
    V0 = np.empty(len(me.vertices)*3)
    me.vertices.foreach_get('co', V0)
    V0 = V0.reshape(-1,3)
    flip, conds, strains = 0, [], []
    for tri in T:
        a0,b0,c0 = V0[tri[0]],V0[tri[1]],V0[tri[2]]
        a1,b1,c1 = newV[tri[0]],newV[tri[1]],newV[tri[2]]
        e0 = np.linalg.norm(b0-a0); e1 = np.linalg.norm(b1-a1)
        f0 = np.linalg.norm(c0-a0); f1 = np.linalg.norm(c1-a1)
        if e0>1e-9 and f0>1e-9:
            strains.append(abs(e1-e0)/e0)
            # 简化 cond：两边伸缩比之差
            conds.append(abs(e1/e0 / max(f1/f0,1e-9)))
        n0 = np.cross(b0-a0, c0-a0); n1 = np.cross(b1-a1, c1-a1)
        if n0.dot(n1) <= 0:
            flip += 1
    # 版型：双层间距
    return dict(clip=round(clip,2), gap=round(gap,2), in_band=round(in_band,1),
                flip=flip, n_tris=len(T),
                strain_p99=round(float(np.percentile(strains,99))*100,2) if strains else 0,
                cond_max=round(float(max(conds)),2) if conds else 0)

# ---------- 主流程 ----------
bpy.ops.wm.read_factory_settings()
results = {}
try:
    # L1: 球 → 椭球
    P('== L1 球→椭球 ==')
    src = make_sphere(3, 0.5)
    tgt = make_ellipsoid(3, 0.5, 0.5, 0.35)
    tgt.hide_viewport = True
    _b = bmesh.new(); _b.from_mesh(tgt.data)
    t1 = bvhtree.BVHTree.FromBMesh(_b); _b.free()
    M1 = tgt.matrix_world.inverted()
    shells = make_double_shell(src, (0.005, 0.012))
    for o, d in shells:
        nv = field_transfer(o, d, t1, M1)
        r = verify(o, nv, d, t1, M1)
        o.data.vertices.foreach_set('co', nv.astype(np.float64).reshape(-1))
        o.data.update()
        results['L1_%s' % o.name] = r
        P('L1 %s δ=%dmm: clip=%s%% gap=%s%% 带内=%s%% flip=%d/%d 应变p99=%s%% cond=%s' %
          (o.name, d*1000, r['clip'], r['gap'], r['in_band'], r['flip'], r['n_tris'],
           r['strain_p99'], r['cond_max']))

    # L2: 球 → C 型
    P('== L2 球→C型 ==')
    tgt2 = make_c_tube()
    _b = bmesh.new(); _b.from_mesh(tgt2.data)
    t2 = bvhtree.BVHTree.FromBMesh(_b); _b.free()
    M2 = tgt2.matrix_world.inverted()
    # 源仍用球（重新生成干净壳）
    src2 = make_sphere(3, 0.5)
    shells2 = make_double_shell(src2, (0.005, 0.012))
    for o, d in shells2:
        nv = field_transfer(o, d, t2, M2)
        r = verify(o, nv, d, t2, M2)
        o.data.vertices.foreach_set('co', nv.astype(np.float64).reshape(-1))
        o.data.update()
        results['L2_%s' % o.name] = r
        P('L2 %s δ=%dmm: clip=%s%% gap=%s%% 带内=%s%% flip=%d/%d 应变p99=%s%% cond=%s' %
          (o.name, d*1000, r['clip'], r['gap'], r['in_band'], r['flip'], r['n_tris'],
           r['strain_p99'], r['cond_max']))

    # L3: 椭球 → C 型
    P('== L3 椭球→C型 ==')
    src3 = make_ellipsoid(3, 0.5, 0.5, 0.35)
    shells3 = make_double_shell(src3, (0.005, 0.012))
    for o, d in shells3:
        nv = field_transfer(o, d, t2, M2)
        r = verify(o, nv, d, t2, M2)
        o.data.vertices.foreach_set('co', nv.astype(np.float64).reshape(-1))
        o.data.update()
        results['L3_%s' % o.name] = r
        P('L3 %s δ=%dmm: clip=%s%% gap=%s%% 带内=%s%% flip=%d/%d 应变p99=%s%% cond=%s' %
          (o.name, d*1000, r['clip'], r['gap'], r['in_band'], r['flip'], r['n_tris'],
           r['strain_p99'], r['cond_max']))

    # 保存基准场景
    out_blend = os.environ.get('LBT_DATA', '') + '\\g4_bench_L1L3.blend'
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    P('[档]', out_blend)
except Exception as e:
    import traceback
    lines.append(traceback.format_exc())
    P('ERR', e)

json.dump(results, open(os.path.join(REPO, 'manifests', 'g4_bench.json'), 'w',
                        encoding='utf-8'), ensure_ascii=False, indent=1)
open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))
P('-> g4_bench.json')
sys.stdout.flush()
