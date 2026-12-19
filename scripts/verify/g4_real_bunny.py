# 用途: G0-真模型打样 — Hina 兔女郎服装 → Aris_BaseBody_Mark2 裸素体
#       场函数（G0 验证版）：源间隙签名 → 目标表面 + 矢量扩散
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/verify/g4_real_bunny.py
import bpy, os, glob, json, time, sys
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh

BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
LOG = os.path.join(REPO, 'manifests', 'g4_bunny_log.txt')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

# ---------- 1) 开 aris.blend（目标场景：BaseBody 集合 + 裸素体）----------
bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass

# tgt 引用延迟到 BVH 阶段统一按名取（防 StructRNA 失效）

# ---------- 2) 找 Hina 兔女郎服装件 ----------
# hi1.blend 里 Bunny 系：Bunny_Hi / RevBunny_Glove / Bunny 等集合
# 用 gap 审计确认过的件名（w3_armed_v2 的 D 类 Bunny 系列）
bpy.ops.wm.open_mainfile(filepath=BASE + r'\hi1.blend')
bunny_pats = ['Bunny_Hi', 'RevBunny', 'Bunny_Sleeve', 'Bunny_', 'バニー']
bunny_names = []
for p in bunny_pats:
    for o in bpy.data.objects:
        if o.type == 'MESH' and p in o.name and o.name not in [x.split('.')[0] for x in bunny_names]:
            # 只取每族最大实例
            base = o.name.split('.')[0]
            if not any(base == b for b in [x.split('.')[0] for x in bunny_names]):
                bunny_names.append(o.name)
# 补充：Bunny 集合件
bb = bpy.data.collections.get('Bunny_Hi')
if bb:
    for o in bb.objects:
        if o.type == 'MESH' and o.name not in bunny_names:
            bunny_names.append(o.name)
bunny_names = sorted(set(bunny_names))
P('[兔女郎件] %d: %s' % (len(bunny_names), bunny_names[:12]))

# ---------- 3) 开 aris.blend，append 兔女郎件 ----------
bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    want_list = [n for n in src.objects if n in bunny_names]
    dst.objects = list(want_list)
in_scene = set(bpy.context.scene.objects.keys())
linked = 0
for n in want_list:
    o = bpy.data.objects.get(n)
    if o is not None and o.name not in in_scene:
        bpy.context.scene.collection.objects.link(o)
        linked += 1
P('[append] %d（link %d）' % (len(want_list), linked))
garments = sorted(set(n for n in want_list if n in bpy.data.objects))

# ---------- 4) 源 h 签名（Hina 素体）+ 目标表面 ----------
# Hina 素体 = 00A_Body_Hina_Hi.006（在 hi1.blend 里，需再次 append）
# ★此时当前场景 = aris.blend（非空），00A_Body_Hina_Hi.006 可能撞名
import time
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    dst.objects = ['00A_Body_Hina_Hi.006']
hina = None
for o in bpy.data.objects:
    if o.name.startswith('00A_Body_Hina_Hi') and o.type == 'MESH':
        hina = o
        break
if hina is None:
    P('[ERR] Hina 素体 append 失败'); sys.stdout.flush(); raise SystemExit(0)
if hina.name not in bpy.context.scene.objects:
    bpy.context.scene.collection.objects.link(hina)
P('[Hina 素体]', hina.name, len(hina.data.vertices), 'v')

_b = bmesh.new(); _b.from_mesh(hina.data)
src_tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
Msi = hina.matrix_world.inverted()
Ms = hina.matrix_world.copy()

# ---------- 5) 场迁移（G0 验证版）----------
# ★tgt_ref 统一按名取（BG3 教训：BVH 前后不复用旧引用）
tgt_ref = bpy.data.objects.get('006_Body_Aris_Mark2')

_b = bmesh.new(); _b.from_mesh(tgt_ref.data)
tgt_tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
Mti = tgt_ref.matrix_world.inverted()
Mt = tgt_ref.matrix_world.copy()
Mtn = np.array(Mt.to_3x3().transposed())

results = {}
for n in garments:
    g = bpy.data.objects.get(n)
    if g is None:
        continue
    me = g.data
    V = np.empty(len(me.vertices)*3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1,3)
    t0 = time.time()

    # 步1：源间隙签名 sig_i（到 Hina 素体的带号距）
    sig = np.empty(len(V))
    for i, pv in enumerate(V):
        pl = Msi @ Vector(pv)
        loc, nrm, _ix, dist = src_tree.find_nearest(pl)
        if loc is None:
            sig[i] = np.nan; continue
        v = pl - loc
        s = v.dot(nrm)
        sig[i] = dist if s >= 0 else -dist

    # 步2：目标最近点 + 目标间隙 = 源间隙（保版型）
    edges = np.empty(len(me.edges)*2)
    me.edges.foreach_get('vertices', edges)
    edges = edges.reshape(-1,2).astype(np.int64)
    ei, ej = edges[:,0], edges[:,1]
    deg = np.zeros(len(V)); np.add.at(deg, ei, 1); np.add.at(deg, ej, 1)

    new = np.empty_like(V)
    for i in range(len(V)):
        pl = Mti @ Vector(V[i])
        loc, nrm, _ix, dist = tgt_tree.find_nearest(pl)
        if loc is None:
            new[i] = V[i]; continue
        surf_w = np.array(Mt @ loc)
        nw = np.array((Mt.to_3x3() @ nrm).normalized())
        gap_i = abs(float(sig[i])) if not np.isnan(sig[i]) else 0.003
        # 源间隙为负（嵌肉）→ 推到 0.002 正间隙
        gap_use = max(gap_i, 0.002)
        new[i] = surf_w + nw * gap_use

    # 步3：矢量扩散 3 轮（平滑，消逐点跳变）
    Dvec = new - V
    for _ in range(3):
        nb = np.zeros_like(Dvec)
        np.add.at(nb, ei, Dvec[ej]); np.add.at(nb, ej, Dvec[ei])
        nb = nb / np.maximum(deg, 1)[:, None]
        Dvec = Dvec + 0.3 * (nb - Dvec) * (deg > 0)[:, None]
    Vnew = V + Dvec

    # 步4：限长（防撕裂）
    dn = np.linalg.norm(Dvec, axis=1)
    limit = 0.030  # 30mm/轮（粗对齐阶段大位移正常）
    scale = np.ones(len(Dvec))
    over = dn > limit
    scale[over] = limit / np.maximum(dn[over], 1e-9)
    Vnew = V + Dvec * scale[:, None]

    me.vertices.foreach_set('co', Vnew.astype(np.float64).reshape(-1))
    me.update()
    el = time.time() - t0

    # 验收：到目标素体的带号距
    d = np.empty(len(Vnew))
    for i, pv in enumerate(Vnew):
        pl = Mti @ Vector(pv)
        loc, nrm, _ix, dist = tgt_tree.find_nearest(pl)
        if loc is None:
            d[i] = np.nan; continue
        v = pl - loc
        s = v.dot(nrm)
        d[i] = dist if s >= 0 else -dist
    ok = ~np.isnan(d)
    clip = round(float((d[ok] < -0.001).mean()) * 100, 1)
    d50 = round(float(np.nanmedian(d)) * 1000, 1)
    gap20 = round(float((d[ok] > 0.020).mean()) * 100, 1)
    p = n.split('.')[0]
    results[n] = dict(d50=d50, clip=clip, gap20=gap20, elapsed=round(el, 1), verts=len(V))
    P('[迁移] %-28s d50=%7.1fmm 穿模=%5.1f%% 空鼓(>20mm)=%5.1f%%  %.1fs' %
      (p, d50, clip, gap20, el))
    sys.stdout.flush()

# ---------- 6) 隐藏 BaseBody 以外全部（纯视图）----------
bb = bpy.data.collections.get('Aris_BaseBody_Mark2')
in_bb = set(bb.objects.keys()) if bb else set()
keep = in_bb | set(garments) | {'006_Body_Aris_Mark2'}
for o in bpy.data.objects:
    if o.type == 'MESH' and o.name not in keep:
        o.hide_viewport = True
        o.hide_render = True
P('[视图] BaseBody + 兔女郎可见，其余隐藏')

# ---------- 7) 保存 ----------
out = BASE + r'\g4_bunny_on_aris.blend'
bpy.ops.wm.save_as_mainfile(filepath=out)
P('[档]', out)
json.dump(dict(garments=garments, results=results, archive=out),
          open(os.path.join(REPO, 'manifests', 'g4_bunny.json'), 'w',
               encoding='utf-8'), ensure_ascii=False, indent=1)
open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))
P('-> g4_bunny.json')
sys.stdout.flush()
