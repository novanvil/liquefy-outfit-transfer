# 地标实测：在两具素体（hina/aris）上量用户差异表的五个维度，验证数据 + 提取变换参数
# 地标定义（自动化口径）：
#   肩高     = 肩峰点 z（左右平均）—— 用锁骨末端上方最近点近似：x=±锁骨半宽, 找 z 峰
#   锁骨宽   = 左右肩峰 x 距离
#   乳头间距 = 胸部区域左右极值点 x 距离（z 在胸峰带内）
#   臂长     = 肩峰到中指指尖：臂下垂时 = 肩峰 z − 手部最低点 z
#   躯干前长 = 锁骨中点 z − 裆部最低点 z（近似阴部裂缝）
import os
import bpy, sys, json
import numpy as np
from mathutils import Vector
from mathutils import kdtree as mkdt

BASE = os.environ.get('LBT_DATA', '')
OUT = BASE + r'\body_diff_measured.json'

bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')

# append Hina 身体
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n in ('00A_Body_Hina_Hi.006',)]
hb = bpy.data.objects.get('00A_Body_Hina_Hi.006')
if hb.name not in bpy.context.scene.objects:
    bpy.context.scene.collection.objects.link(hb)
ab = bpy.data.objects.get('006_Body_Aris_Mark2')

def verts(o):
    vs = np.empty(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get('co', vs)
    return vs.reshape(-1, 3)

def landmarks(V):
    """V: Nx3（rest datablock）。"""
    r = {}
    zmin, zmax = V[:, 2].min(), V[:, 2].max()
    H = zmax - zmin
    # 肩峰：在 z ∈ [0.72H, 0.85H] 带内找 |x| 极大（每侧取该带内 x 外缘中位）
    band = V[(V[:, 2] > zmin + 0.72 * H) & (V[:, 2] < zmin + 0.85 * H)]
    xs = band[:, 0]
    r['shoulder_half'] = float(np.median(np.abs(xs[np.abs(xs) > np.percentile(np.abs(xs), 97)])))
    r['shoulder_w'] = 2 * r['shoulder_half']
    r['shoulder_z'] = float(np.median(band[np.abs(band[:, 0]) > r['shoulder_half'] * 0.97][:, 2]))
    # 乳头间距：z ∈ [0.55H, 0.68H] 的左右极值
    b2 = V[(V[:, 2] > zmin + 0.55 * H) & (V[:, 2] < zmin + 0.68 * H)]
    # 前面（y 更小为前/作者建模惯例 y-前）——取 |x| 双峰
    r['nipple_w'] = float(np.percentile(np.abs(b2[:, 0]), 99.5) * 2)
    # 臂长：肩峰 z − 手最低 z（手在 z < 0.45H 段）
    handz = V[V[:, 2] < zmin + 0.45 * H]
    r['hand_zmin'] = float(handz[:, 2].min())
    r['arm_len'] = r['shoulder_z'] - r['hand_zmin']
    # 躯干前长：锁骨中点（x≈0, z=shoulder_z）到 裆底（z 最低的 y 后半段中 x≈0 带）
    crotch = V[(np.abs(V[:, 0]) < 0.02) & (V[:, 2] > zmin + 0.35 * H) & (V[:, 2] < zmin + 0.55 * H)]
    r['crotch_z'] = float(crotch[:, 2].min()) if len(crotch) else float('nan')
    r['torso_len'] = r['shoulder_z'] - r['crotch_z']
    r['height_z'] = float(H)
    return r

hv, av = verts(hb), verts(ab)
# 对齐基准：两身高（头顶/脚底）归一后比——先量各自原值
Lh, La = landmarks(hv), landmarks(av)

diff = {k: round((La[k] - Lh[k]) * 100, 1) for k in ('shoulder_w', 'nipple_w', 'arm_len', 'torso_len', 'height_z')}
report = dict(hina={k: round(v * 100, 1) for k, v in Lh.items()},
              aris={k: round(v * 100, 1) for k, v in La.items()},
              diff_cm=diff,
              user_table=dict(shoulder_h=10.0, clavicle_w=2.0, nipple_w=2.0, arm=3.0, torso=3.0))
json.dump(report, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(report, ensure_ascii=False, indent=1))
sys.stdout.flush()
bpy.ops.wm_quit_blender()
