# 用途: 兔女郎完整套装配方——黑兔 26 + 白兔 12，排除 5 件刚体，重跑液化场
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/pipeline/g4_bunny_full_liquefy.py
import bpy, os, sys, json, time, importlib.util
import numpy as np
from mathutils import Vector, Matrix
from mathutils import bvhtree
import bmesh

BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
LOG = os.path.join(REPO, 'manifests', 'g4_bunny_full_log.txt')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

# ---------- 配方（v 值已核验，排除刚体）----------
BLACK = [  # 黑兔（RevBunny Hi/Low）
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
]
WHITE = [  # 白兔（hi1.blend 真实存在的 BunnySuit/Shose/Band 族）
    '017_BunnySuit_Hi',             # 白兔连体衣 Hi 7525v
    '018_BunnySuit_Hi.001',         # 白兔连体衣 Hi 7525v
    '019_BunnySuit_Low.001',        # 白兔连体衣 Low 1922v
    '01A_BunnySuit_Low.003',        # 白兔连体衣 Low 1922v
    '013_BunnyShose_Hi',            # 白兔鞋 Hi 3666v
    '014_BunnyShose_Hi.001',        # 白兔鞋 Hi 3666v
    '015_BunnyShose_Low.002',       # 白兔鞋 Low 930v
    '016_BunnyShose_Low.003',       # 白兔鞋 Low 930v
    '00Z_BunnyBand.002',            # 白兔发带 138v
    '010_BunnyBand.003',            # 白兔发带 138v
    '011_BunnyBand_Ear_Hi.001',     # 白兔发带耳 Hi 562v
    '012_BunnyBand_Ear_Hi.003',     # 白兔发带耳 Hi 562v
]
RIGID_EXCLUDE = [
    '01D_バニー耳親.010', '01E_バニー耳1.L.010', '01F_バニー耳2.L.010',
    '01G_バニー耳1.R.010', '01H_バニー耳2.R.010',
]
GARMENTS = BLACK + WHITE
P('[配方] 黑兔 %d + 白兔 %d = %d 件服装；排除刚体 %d' %
  (len(BLACK), len(WHITE), len(GARMENTS), len(RIGID_EXCLUDE)))

# ---------- 1) 开 aris.blend（目标场景）----------
bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass

# ---------- 2) append 38 件服装 + Hina 素体 ----------
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    want = [n for n in src.objects if n in GARMENTS or n == '00A_Body_Hina_Hi.006']
    dst.objects = list(want)
in_scene = set(bpy.context.scene.objects.keys())
linked = 0
for n in want:
    o = bpy.data.objects.get(n)
    if o is not None and o.name not in in_scene:
        bpy.context.scene.collection.objects.link(o)
        linked += 1
P('[append] %d（link %d）' % (len(want), linked))
miss = [n for n in GARMENTS if bpy.data.objects.get(n) is None]
if miss:
    P('[缺] %s' % miss)

# ---------- 3) 液化场迁移 ----------
spec = importlib.util.spec_from_file_location('lq', os.path.join(REPO, 'src', 'kot_liquefy.py'))
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

cfg = dict(
    GARMENTS=[n for n in GARMENTS if bpy.data.objects.get(n)],
    SRC_BLEND=os.path.join(BASE, 'hi1.blend'),
    DST_BLEND=os.path.join(BASE, 'aris.blend'),
    SRC_BODY='00A_Body_Hina_Hi.006',
    DST_BODY='006_Body_Aris_Mark2',
    DST_RIG='Armature.022',
    PHI_SMOOTH_ROUNDS=20, PHI_SMOOTH_LAMBDA=0.5,
    BONE_MIX_K=4, BONE_MIX_SIGMA=0.02,
    WV_K=8, WV_SIGMA=0.03, S_BLEND=0.02, GLOBAL_SCALE=1.083,
)
lq = kl.Liquefy(cfg=cfg, verbose=True)
lq.load(); lq.sample(); lq.build_phi(); lq.apply_anchors()
t0 = time.time()
res = lq.warp(apply=True, live=None)
P('[warp] %.0fs / %d 件' % (time.time() - t0, len(res)))

# ---------- 4) 剥 parent + matrix_world 归单位阵（顶点已是迁移后坐标）----------
fixed = 0
for g in lq.garments:
    had = g.parent is not None or any(m.type == 'ARMATURE' for m in g.modifiers)
    for m in list(g.modifiers):
        if m.type == 'ARMATURE':
            g.modifiers.remove(m)
    g.parent = None
    g.matrix_parent_inverse = Matrix.Identity(4)
    g.matrix_world = Matrix.Identity(4)
    if had:
        fixed += 1
P('[剥parent] %d 件' % fixed)

# ---------- 5) 集合整理 ----------
hina_c = bpy.data.collections.get('Hina_Bunny_迁移')
if hina_c is None:
    hina_c = bpy.data.collections.new('Hina_Bunny_迁移')
    bpy.context.scene.collection.children.link(hina_c)
for g in lq.garments:
    for c in list(g.users_collection):
        if c != hina_c:
            c.objects.unlink(g)
    if g.name not in hina_c.objects:
        hina_c.objects.link(g)
    g.hide_viewport = False
    g.hide_render = False
P('[集合] Hina_Bunny_迁移 = %d 件' % len(hina_c.objects))

# 刚体 5 件：确保不进迁移集合、隐藏
for n in RIGID_EXCLUDE:
    o = bpy.data.objects.get(n)
    if o is None: continue
    if o.name in hina_c.objects:
        hina_c.objects.unlink(o)
    o.hide_viewport = True
    o.hide_render = True
P('[刚体] 5 件已排除并隐藏')

# ---------- 6) 贴合量测（matrix=Identity，local=world）----------
tgt = bpy.data.objects.get('006_Body_Aris_Mark2')
_b = bmesh.new(); _b.from_mesh(tgt.data)
tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
Mti = tgt.matrix_world.inverted()

table = {}
for g in lq.garments:
    V = kl._verts(g)
    d = np.empty(len(V))
    for i, pv in enumerate(V):
        pl = Mti @ Vector(pv)
        loc, nrm, _ix, dist = tree.find_nearest(pl)
        if loc is None:
            d[i] = np.nan; continue
        v = pl - loc
        d[i] = dist if v.dot(nrm) >= 0 else -dist
    ok = ~np.isnan(d)
    p = g.name.split('.')[0]
    table[g.name] = dict(
        v=len(V), d50=round(float(np.nanmedian(d)) * 1000, 1),
        clip=round(float((d[ok] < -0.001).mean()) * 100, 1),
        gap20=round(float((d[ok] > 0.020).mean()) * 100, 1),
        z=[round(float(V[:, 2].min()), 3), round(float(V[:, 2].max()), 3)])
    P('[贴合] %-32s d50=%7.1fmm 穿模=%5.1f%% 空鼓(>20)=%5.1f%% z=%s' % (
        g.name, table[g.name]['d50'], table[g.name]['clip'],
        table[g.name]['gap20'], table[g.name]['z']))

out = BASE + r'\g4_bunny_full.blend'
bpy.ops.wm.save_as_mainfile(filepath=out)
P('[档]', out)
json.dump(dict(black=BLACK, white=WHITE, rigid_excluded=RIGID_EXCLUDE,
               fit=table, archive=out),
          open(os.path.join(REPO, 'manifests', 'g4_bunny_full.json'), 'w',
               encoding='utf-8'), ensure_ascii=False, indent=1)
open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))
P('-> g4_bunny_full.json')
sys.stdout.flush()
