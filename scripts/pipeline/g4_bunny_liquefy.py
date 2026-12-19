# 用途: 兔女郎 31 件用完整液化场（kot_liquefy）迁移到 Aris 裸素体
#       Φ 骨引导 + W2 骨混合 + Laplacian 平滑 + 乳头锚 + 重建 p'=q'+h·s·n
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/pipeline/g4_bunny_liquefy.py
import bpy, os, sys, glob, json, time, importlib.util
import numpy as np

BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
LOG = os.path.join(REPO, 'manifests', 'g4_bunny_liquefy_log.txt')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

# 31 件全名（Hina 兔女郎套，上一轮确认的真 Hina 件）
G31 = [
    '00P_Bunny_Collar_Low.002', '00Q_Bunny_Collar_Low.003',
    '00R_Bunny_NeckRibbon1_Low.002', '00S_Bunny_NeckRibbon1_Low.003',
    '00T_Bunny_NeckRibbon1_Low.002', '00U_Bunny_NeckRibbon1_Low.004',
    '00V_Bunny_NeckRibbon2_Hi.002', '00W_Bunny_NeckRibbon2_Hi.003',
    '00X_Bunny_NeckRibbon2_Hi.002', '00Y_Bunny_NeckRibbon2_Hi.004',
    '01B_Bunny_Sleeve_Low.002', '01C_Bunny_Sleeve_Low.003',
    '01D_Bunny_Sleeve_Button_Low.002', '01E_Bunny_Sleeve_Button_Low.003',
    '01F_RevBunny_Glove_Hi', '01G_RevBunny_Glove_Hi.001',
    '01H_RevBunny_Glove_Low.001', '01I_RevBunny_Glove_Low.002',
    '01J_RevBunny_Top_Hi', '01K_RevBunny_Top_Hi.001',
    '01L_RevBunny_Top_Low.002', '01M_RevBunny_Top_Low.003',
    '01N_RevBunny_Under_Hi', '01O_RevBunny_Under_Hi.001',
    '01P_RevBunny_Under_Low.002', '01Q_RevBunny_Under_Low.003',
    '01D_バニー耳親.010', '01E_バニー耳1.L.010', '01F_バニー耳2.L.010',
    '01G_バニー耳1.R.010', '01H_バニー耳2.R.010',
]

spec = importlib.util.spec_from_file_location('lq', os.path.join(REPO, 'src', 'kot_liquefy.py'))
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

cfg = dict(
    GARMENTS=G31,
    SRC_BLEND=os.path.join(BASE, 'hi1.blend'),
    DST_BLEND=os.path.join(BASE, 'aris.blend'),
    SRC_BODY='00A_Body_Hina_Hi.006',
    DST_BODY='006_Body_Aris_Mark2',
    DST_RIG='Armature.022',
    PHI_SMOOTH_ROUNDS=20, PHI_SMOOTH_LAMBDA=0.5,
    BONE_MIX_K=4, BONE_MIX_SIGMA=0.02,
    WV_K=8, WV_SIGMA=0.03,
    S_BLEND=0.02, GLOBAL_SCALE=1.083,
)
P('[配置] GARMENTS=%d 件' % len(G31))

lq = kl.Liquefy(cfg=cfg, verbose=True)
lq.load()
P('[load] src=%d dst=%d garments=%d' % (
    len(lq.src_bare.data.vertices), len(lq.dst_bare.data.vertices), len(lq.garments)))
lq.sample()
lq.build_phi()
lq.apply_anchors()
t0 = time.time()
res = lq.warp(apply=True, live=None)
P('[warp] %.0fs 完成 %d 件' % (time.time() - t0, len(res)))

# 落笔验证 + 贴合量测
import bmesh
from mathutils import Vector
from mathutils import bvhtree
tb = bpy.data.objects.get('006_Body_Aris_Mark2')
_b = bmesh.new(); _b.from_mesh(tb.data)
tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
Mi = tb.matrix_world.inverted()

table = {}
for g in lq.garments:
    V = kl._verts(g)
    d = np.empty(len(V))
    for i, pv in enumerate(V):
        loc, nrm, _ix, dist = tree.find_nearest(Mi @ Vector(pv))
        if loc is None:
            d[i] = np.nan; continue
        v = (Mi @ Vector(pv)) - loc
        d[i] = dist if v.dot(nrm) >= 0 else -dist
    ok = ~np.isnan(d)
    p = g.name.split('.')[0]
    table[g.name] = dict(
        v=len(V),
        d50=round(float(np.nanmedian(d)) * 1000, 1),
        clip=round(float((d[ok] < -0.001).mean()) * 100, 1),
        gap20=round(float((d[ok] > 0.020).mean()) * 100, 1))
    P('[贴合] %-30s d50=%7.1fmm 穿模=%5.1f%% 空鼓(>20)=%5.1f%%' % (
        g.name, table[g.name]['d50'], table[g.name]['clip'], table[g.name]['gap20']))

# 集合整理：31 件入 Hina_Bunny_迁移
hina_c = bpy.data.collections.get('Hina_Bunny_迁移')
if hina_c is None:
    hina_c = bpy.data.collections.new('Hina_Bunny_迁移')
    bpy.context.scene.collection.children.link(hina_c)
moved = 0
for g in lq.garments:
    for c in list(g.users_collection):
        if c != hina_c:
            c.objects.unlink(g)
    if g.name not in hina_c.objects:
        hina_c.objects.link(g)
    g.hide_viewport = False; g.hide_render = False
    moved += 1
P('[集合] %d 件入 Hina_Bunny_迁移' % moved)

# 保存
out = BASE + r'\g4_bunny_liquefy.blend'
bpy.ops.wm.save_as_mainfile(filepath=out)
P('[档]', out)
json.dump(dict(garments=G31, fit=table, archive=out, warp=res),
          open(os.path.join(REPO, 'manifests', 'g4_bunny_liquefy.json'), 'w',
               encoding='utf-8'), ensure_ascii=False, indent=1)
open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))
P('-> g4_bunny_liquefy.json')
sys.stdout.flush()
