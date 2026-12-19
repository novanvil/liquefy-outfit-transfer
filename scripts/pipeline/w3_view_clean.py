# W3-T2 — 视图清理：爱丽丝素体面部以外的件全部隐藏（九件+装备+发饰外露物）
# 保留：006_Body_Aris_Mark2（裸素体）+ 九件 Hina 服装
# 隐藏：Aris 自带的头部/发/眼/装饰件 + Armed 装备（飞行器/武器翼/臂甲/腿甲等）
import bpy, glob, os, json

BASE = os.environ.get('LBT_DATA', '')
fin = sorted(glob.glob(BASE + r'\w3_armed_v2_*.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=fin)

G9 = ['01B_Jacket.007', '013_Button.006', '01S_Skirt_Hi.001', '01N_Panty_Hi.001',
      '00Z_Belt.004', '01F_NeckBelt_Low.003', '022_Coat', '01R_Shose_Hina_Hi',
      '00K_Glove_Hi']
BODY = '006_Body_Aris_Mark2'

hidden, shown = 0, 0
for o in bpy.data.objects:
    if o.type not in ('MESH', 'CURVE', 'SURFACE', 'EMPTY', 'ARMATURE', 'CAMERA', 'LIGHT'):
        continue
    keep = (o.name == BODY or o.name in G9 or o.name.startswith(('01B_Jacket', '013_Button',
            '01S_Skirt', '01N_Panty', '00Z_Belt', '01F_NeckBelt', '022_Coat',
            '01R_Shose', '00K_Glove')))
    if keep:
        o.hide_viewport = False
        o.hide_render = False
        shown += 1
    else:
        o.hide_viewport = True
        o.hide_render = True
        hidden += 1
print('[隐藏] %d / [保留] %d' % (hidden, shown))

# 同步集合开关：99_库存/其他集合排除出视图
for c in bpy.data.collections:
    if c.name not in ('Scene Collection',):
        pass  # 对象级 hide 已覆盖

bpy.ops.wm.save_mainfile()
print('[已保存]')
sys.stdout.flush()
