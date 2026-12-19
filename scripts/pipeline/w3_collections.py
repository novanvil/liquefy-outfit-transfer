# 集合管理重构 — 按用户口径：
#   · 爱丽丝裸体 = Aris_BaseBody_Mark2 集合（作者原生，唯一素体来源）
#   · 日奈全套服装 = 新建集合 Hina_Uniform_迁移（九件）
#   · 其余换装方案集合（Armed/Bunny/Swimsuit/Uniform/BodySuit）在视图层 exclude
#   · 不用对象级 hide 硬隐——可见性由集合层管理
import bpy, glob, os

BASE = os.environ.get('LBT_DATA', '')
fin = sorted(glob.glob(BASE + r'\w3_v4_final.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=fin)

G9 = {'01B_Jacket.007', '013_Button.006', '01S_Skirt_Hi.001', '01N_Panty_Hi.001',
      '00Z_Belt.004', '01F_NeckBelt_Low.003', '022_Coat', '01R_Shose_Hina_Hi',
      '00K_Glove_Hi'}
G9_PREFIX = ('01B_Jacket', '013_Button', '01S_Skirt_Hi', '01N_Panty_Hi',
             '00Z_Belt', '01F_NeckBelt_Low', '022_Coat', '01R_Shose_Hina_Hi',
             '00K_Glove_Hi')

def is_g9(nm):
    if nm in G9:
        return True
    for p in G9_PREFIX:
        if nm == p or nm.startswith(p + '.'):
            return True
    return False

# 1) 新建 Hina 集合
hina_c = bpy.data.collections.get('Hina_Uniform_迁移')
if hina_c is None:
    hina_c = bpy.data.collections.new('Hina_Uniform_迁移')
    bpy.context.scene.collection.children.link(hina_c)

# 2) 九件移入 Hina 集合（从 Scene Collection/其他父集合摘出）
moved = 0
for o in bpy.data.objects:
    if is_g9(o.name):
        for c in list(o.users_collection):
            c.objects.unlink(o)
        hina_c.objects.link(o)
        o.hide_viewport = False; o.hide_render = False
        moved += 1
print('[1] 九件入 Hina_Uniform_迁移: %d' % moved)

# 3) 素体在 BaseBody 集合确认 + 其余五套方案集合 exclude
view_lc = bpy.context.view_layer.layer_collection
def set_excl(lc, names, excl=True):
    hit = False
    if lc.collection.name in names:
        lc.exclude = excl
        hit = True
    for ch in lc.children:
        hit |= set_excl(ch, names, excl)
    return hit

OTHER = {'Aris_Armed_Mark2', 'Aris_Bunny_Mark2', 'Aris_SportsBra_Mark2',
         'Aris_RaceSwimsuit_Mark2', 'Aris_Uniform_Mark2', 'Aris_BodySuit_Mark2'}
excluded = set_excl(view_lc, OTHER)
print('[2] 方案集合 exclude: %s' % excluded)

# 4) BaseBody 集合 ensure 可见
def ensure_vis(lc, name):
    if lc.collection.name == name:
        lc.exclude = False; lc.hide_viewport = False
        return True
    return any(ensure_vis(ch, name) for ch in lc.children)
ensure_vis(view_lc, 'Aris_BaseBody_Mark2')

# 5) Hina 集合视图层 ensure
def ensure_link_vis(lc, name):
    if lc.collection.name == name:
        lc.exclude = False; lc.hide_viewport = False
        return True
    return any(ensure_link_vis(ch, name) for ch in lc.children)
ensure_link_vis(view_lc, 'Hina_Uniform_迁移')

# 6) 场景里游离的杂项对象（不属于 BaseBody/Hina 集合的裸散件）保留隐藏态
loose_hidden = 0
bb = bpy.data.collections.get('Aris_BaseBody_Mark2')
in_bb = set(bb.objects.keys()) if bb else set()
in_hina = set(hina_c.objects.keys())
for o in bpy.data.objects:
    if o.name in in_bb or o.name in in_hina:
        continue
    if not o.hide_viewport:
        o.hide_viewport = True
        loose_hidden += 1
print('[3] 游离对象隐藏 %d' % loose_hidden)

bpy.ops.wm.save_mainfile()
print('[已保存]', bpy.data.filepath[-40:])
sys.stdout.flush()
