# 用途: 修复 parent 剥离方式——清 parent 后 matrix_world 归单位阵（顶点已是迁移后坐标）
#       此前错误：烘旧世界矩阵进 local = 保留旧位置
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/pipeline/g4_fix_parent.py
import bpy, os, sys, json
import numpy as np
from mathutils import Vector, Matrix
from mathutils import bvhtree
import bmesh

BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
LOG = os.path.join(REPO, 'manifests', 'g4_fix_parent_log.txt')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

# ★从液化场原始产物重做（不用上一轮烘错的 fixed 档）
bpy.ops.wm.open_mainfile(filepath=BASE + r'\g4_bunny_liquefy.blend')
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass

hina_c = bpy.data.collections.get('Hina_Bunny_迁移')

# ---- 1) 先记录 Aris 素体 z 范围作为参照 ----
tgt = bpy.data.objects.get('006_Body_Aris_Mark2')
Va = np.empty(len(tgt.data.vertices) * 3)
tgt.data.vertices.foreach_get('co', Va)
Va = Va.reshape(-1, 3)
P('[Aris 素体] z范围=[%.3f, %.3f] 质心z=%.3f' %
  (Va[:, 2].min(), Va[:, 2].max(), Va[:, 2].mean()))

# ---- 2) 剥 parent + 骨架修改器，matrix_world 归单位阵 ----
fixed = 0
for o in list(hina_c.objects):
    if o.type != 'MESH':
        continue
    had = o.parent is not None or any(m.type == 'ARMATURE' for m in o.modifiers)
    if not had:
        continue
    for m in list(o.modifiers):
        if m.type == 'ARMATURE':
            o.modifiers.remove(m)
    o.parent = None
    o.matrix_parent_inverse = Matrix.Identity(4)
    o.matrix_world = Matrix.Identity(4)   # ★不烘旧矩阵：顶点已是迁移后坐标
    fixed += 1
P('[1] 剥 parent+归单位阵: %d 件' % fixed)

# ---- 3) 重新量测（现在 matrix=Identity，local=world）----
_b = bmesh.new(); _b.from_mesh(tgt.data)
tgt_tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
Mti = tgt.matrix_world.inverted()

table = {}
for o in sorted(hina_c.objects, key=lambda x: x.name):
    if o.type != 'MESH':
        continue
    me = o.data
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1, 3)
    M = np.array(o.matrix_world.to_3x3().transposed())
    Vw = V @ M + np.array(o.matrix_world.translation)
    d = np.empty(len(Vw))
    for i, pv in enumerate(Vw):
        pl = Mti @ Vector(pv)
        loc, nrm, _ix, dist = tgt_tree.find_nearest(pl)
        if loc is None:
            d[i] = np.nan; continue
        v = pl - loc
        d[i] = dist if v.dot(nrm) >= 0 else -dist
    ok = ~np.isnan(d)
    table[o.name] = dict(
        v=len(Vw),
        d50=round(float(np.nanmedian(d)) * 1000, 1),
        clip=round(float((d[ok] < -0.001).mean()) * 100, 1),
        gap20=round(float((d[ok] > 0.020).mean()) * 100, 1),
        zrange=[round(float(Vw[:, 2].min()), 3), round(float(Vw[:, 2].max()), 3)])
    P('[贴合] %-30s d50=%7.1fmm 穿模=%5.1f%% 空鼓(>20)=%5.1f%% z=%s' % (
        o.name, table[o.name]['d50'], table[o.name]['clip'],
        table[o.name]['gap20'], table[o.name]['zrange']))

out = BASE + r'\g4_bunny_liquefy_fixed.blend'
bpy.ops.wm.save_as_mainfile(filepath=out)
P('[档]', out)
json.dump(table, open(os.path.join(REPO, 'manifests', 'g4_bunny_eval_fit.json'),
                      'w', encoding='utf-8'), ensure_ascii=False, indent=1)
open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))
P('-> g4_bunny_eval_fit.json')
sys.stdout.flush()
