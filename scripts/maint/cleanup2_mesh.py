# 清理 2 — 网格件清尾：配色实例/壁件/其他套装件收进"库存"集合
# 规则：B0 九件 + B 类装饰（已场迁移）保留在原集合；其余网格件移入 99_库存 集合并隐藏
# 用户口径：不删（guarantee 可回溯），只整理
import os
import bpy, sys, json, re

BASE = os.environ.get('LBT_DATA', '')
import glob
fin = sorted(glob.glob(BASE + r'\hina_on_aris_FULL_*.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=fin)

# ---- 白名单（保留在原集合）----
# 1) B0 九件终态（含 .00N 尾）
b0_bases = ['01B_Jacket', '013_Button', '01S_Skirt_Hi', '01N_Panty_Hi', '00Z_Belt',
            '01F_NeckBelt_Low', '022_Coat', '01R_Shose_Hina_Hi', '00K_Glove_Hi',
            '01T_Skirt_Hi']  # 裙（P5 补）
# 2) B1 装饰（b1_classes.json B 类，已场迁移）
b1_classes = json.load(open(BASE + r'\b1_classes.json', encoding='utf-8'))
b1_bases = set(b1_classes['B'])
# 3) B3 发件（b3_manifest.json bases）
b3_bases = set(json.load(open(BASE + r'\b3_manifest.json', encoding='utf-8'))['bases'])

keep_pred = lambda nm: (
    any(nm == b or nm.startswith(b + '.') for b in b0_bases) or
    any(nm.split('.')[0] in b1_bases for _ in [0]) and nm.split('.')[0] in b1_bases or
    any(nm.split('.')[0] in b3_bases for _ in [0])
)
def keep(nm):
    base = nm.split('.')[0]
    return (any(base == b or base.startswith(b) for b in b0_bases if nm.startswith(b)) or
            base in b1_bases or base in b3_bases or
            any(nm.startswith(b) for b in b0_bases))

# Aris 素体相关（不动）
ARIS_PAT = ('Aris', 'Body_Aris', '臨戦', 'Jacket_Armed')

# 库存集合
inv = bpy.data.collections.get('99_库存')
if inv is None:
    inv = bpy.data.collections.new('99_库存')
    bpy.context.scene.collection.children.link(inv)

moved = 0
kept = 0
for o in bpy.data.objects:
    if o.type != 'MESH' or len(o.data.vertices) == 0:
        continue
    nm = o.name
    # Aris 素体/目标件：不动
    if any(p in nm for p in ARIS_PAT):
        kept += 1
        continue
    if keep(nm):
        kept += 1
        continue
    # 其余 → 库存
    for c in list(o.users_collection):
        c.objects.unlink(o)
    inv.objects.link(o)
    o.hide_viewport = o.hide_render = True
    moved += 1

print('[清理2] 保留 %d / 移入库存 %d' % (kept, moved))
print('[清理2] 库存集合 99_库存（隐藏）——可随时取回')

# 骨架显示线关闭（视口干净）
for a in bpy.data.objects:
    if a.type == 'ARMATURE':
        try:
            a.hide_viewport = False
            a.data.show_axes = False
            a.show_in_front = False
        except Exception:
            pass

# QA 相机删除（qa_ 前缀）
for o in list(bpy.data.objects):
    if o.name.startswith(('qa_', 'qb_', 'qc_')) and o.type == 'CAMERA':
        bpy.data.objects.remove(o, do_unlink=True)
        print('  QA 相机删 %s' % o.name)

bpy.ops.wm.save_mainfile()
print('[已保存]')
sys.stdout.flush()
