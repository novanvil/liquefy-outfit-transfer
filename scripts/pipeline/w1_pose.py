# W1 姿势终版 — v7 终态档 + Armature.022 append + 三姿势测试
# 用途: GOAL3 F4——验证九件在摆姿势后的四害表现（rest 之外的数字会变，纪律）
# 运行: SekaiBlender.exe -b --factory-startup -P scripts/pipeline/w1_pose.py
# 参数: 姿势角度进 manifests/pose_profile.json（零硬编码）
import bpy, sys, importlib.util, json, time, glob, os, math
import numpy as np
from mathutils import Vector
import bmesh
from mathutils import bvhtree

BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
spec = importlib.util.spec_from_file_location(
    'lq', os.path.join(REPO, 'src', 'kot_liquefy.py'))
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

pose_prof = json.load(open(os.path.join(REPO, 'manifests', 'pose_profile.json'),
                           encoding='utf-8')) if os.path.exists(
    os.path.join(REPO, 'manifests', 'pose_profile.json')) else {
        'arm_x_deg': 80, 'leg_x_deg': -80, 'knee_x_deg': 80}

G9 = ['01B_Jacket.007', '013_Button.006', '01S_Skirt_Hi.001', '01N_Panty_Hi.001',
      '00Z_Belt.004', '01F_NeckBelt_Low.003', '022_Coat', '01R_Shose_Hina_Hi',
      '00K_Glove_Hi']

fin = sorted(glob.glob(BASE + r'\w3_v5_hiprecision.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=fin)
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
print('[W1] 载入', os.path.basename(fin))

# 1) Armature.022 append（aris.blend 素体骨架）
with bpy.data.libraries.load(BASE + r'\aris.blend', link=False) as (src, dst):
    snapshot = [n for n in src.objects if n == 'Armature.022']
    dst.objects = list(snapshot)
arm = bpy.data.objects.get('Armature.022')
if arm and arm.name not in bpy.context.scene.objects:
    bpy.context.scene.collection.objects.link(arm)
print('[W1] Armature.022:', '在场 %d 骨' % len(arm.data.bones) if arm else 'MISSING')

# 2) body 绑定
body = bpy.data.objects.get('006_Body_Aris_Mark2')
bound = False
for m in body.modifiers:
    if m.type == 'ARMATURE':
        m.object = arm
        bound = True
        break
if not bound:
    m = body.modifiers.new('骨架', 'ARMATURE')
    m.object = arm
print('[W1] body 绑定:', bound or '新建')

# 3) 九件也绑（跟随姿势）
for n in G9:
    g = bpy.data.objects.get(n)
    if g is None:
        continue
    has = False
    for m in g.modifiers:
        if m.type == 'ARMATURE':
            m.object = arm
            has = True
            break
    if not has:
        m = g.modifiers.new('骨架', 'ARMATURE')
        m.object = arm
print('[W1] 九件已绑骨架')

def clear_pose():
    for pb in arm.pose.bones:
        pb.rotation_euler = (0, 0, 0)
        pb.location = (0, 0, 0)

def pose_arms():
    clear_pose()
    hits = 0
    for suffix in ('.L', '.R'):
        for nm in (f'腕{suffix}', f'ひじ{suffix}'):
            pb = arm.pose.bones.get(nm)
            if pb:
                pb.rotation_euler.x = math.radians(pose_prof['arm_x_deg'])
                hits += 1
    print('[W1] pose_arms 命中 %d 骨' % hits)

def pose_sit():
    clear_pose()
    hits = 0
    for suffix in ('.L', '.R'):
        for nm in (f'足{suffix}',):
            pb = arm.pose.bones.get(nm)
            if pb:
                pb.rotation_euler.x = math.radians(pose_prof['leg_x_deg'])
                hits += 1
        for nm in (f'ひざ{suffix}',):
            pb = arm.pose.bones.get(nm)
            if pb:
                pb.rotation_euler.x = math.radians(pose_prof['knee_x_deg'])
                hits += 1
    print('[W1] pose_sit 命中 %d 骨' % hits)

# 4) 三姿势量测（评估态：开骨架修改器量 evaluated 顶点）
report = {}
def audit_pose(tag):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    tb = body.evaluated_get(dg)
    _b = bmesh.new(); _b.from_mesh(tb.to_mesh())
    tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
    Mi = body.matrix_world.inverted()
    res = {}
    for n in G9:
        g = bpy.data.objects.get(n)
        if g is None:
            continue
        ge = g.evaluated_get(dg)
        me = ge.to_mesh()
        V = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', V)
        ge.to_mesh_clear()
        V = V.reshape(-1, 3)
        M = np.array(g.matrix_world.to_3x3().transposed())
        Vw = V @ M + np.array(g.matrix_world.translation)
        d = np.empty(len(Vw))
        for i, pv in enumerate(Vw):
            loc, _n, _ix, dist = tree.find_nearest(Mi @ Vector(pv))
            d[i] = dist if loc is not None else np.nan
        ok = ~np.isnan(d)
        p = n.split('.')[0]
        res[p] = dict(
            d50=round(float(np.nanmedian(d)) * 1000, 1),
            touching=round(float((d[ok] < 0.001).mean()) * 100, 1),
            deep_max=round(float(np.nanmin(d)) * 1000, 1))
    report[tag] = res
    worst = sorted(res.items(), key=lambda kv: -kv[1]['touching'])[:3]
    print('[W1] %s 最差三件: %s' % (
        tag, ['%s %.1f%%' % (k, v['touching']) for k, v in worst]))

audit_pose('P1_rest')
pose_arms(); audit_pose('P2_arms90')
pose_sit(); audit_pose('P3_sit')

# 5) 保存
out = BASE + r'\w1_posed.blend'
bpy.ops.wm.save_as_mainfile(filepath=out)
json.dump(report, open(os.path.join(REPO, 'manifests', 'w1_pose_final.json'),
                       'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('[W1] 档+JSON 落盘')
sys.stdout.flush()
