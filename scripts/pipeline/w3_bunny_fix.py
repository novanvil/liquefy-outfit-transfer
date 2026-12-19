# 兔女郎集合/材质/可见性修复执行
import bpy, os

BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r'\g4_bunny_on_aris.blend')
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass

# 1) 新建 Hina_Bunny_迁移 集合
hina_c = bpy.data.collections.get('Hina_Bunny_迁移')
if hina_c is None:
    hina_c = bpy.data.collections.new('Hina_Bunny_迁移')
    bpy.context.scene.collection.children.link(hina_c)

# 2) 全部兔女郎件（含 RevBunny 系）→ Hina_Bunny_迁移 集合 + 取消隐藏
bunny_count = 0
for o in bpy.data.objects:
    if o.type != 'MESH':
        continue
    if 'Bunny' in o.name or 'RevBunny' in o.name or 'バニー' in o.name:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        hina_c.objects.link(o)
        o.hide_viewport = False
        o.hide_render = False
        bunny_count += 1
print('[1] 兔女郎件 %d → Hina_Bunny_迁移' % bunny_count)

# 3) 素体 006_Body_Aris_Mark2 可见
body = bpy.data.objects.get('006_Body_Aris_Mark2')
if body:
    body.hide_viewport = False
    body.hide_render = False

# 4) 骨骼占位件（34v 的上半身/腕/足等）隐藏
placeholder_hidden = 0
for o in bpy.data.objects:
    if o.type != 'MESH':
        continue
    if len(o.data.vertices) <= 40 and o.data.vertices:
        o.hide_viewport = True
        o.hide_render = True
        placeholder_hidden += 1
print('[2] 占位件隐藏 %d' % placeholder_hidden)

# 5) BaseBody 集合实体可见（006_Body_Aris_Mark2 已处理）
# 集合层：BaseBody ensure vis
view_lc = bpy.context.view_layer.layer_collection
def ensure_vis(lc, name):
    if lc.collection.name == name:
        lc.exclude = False
        lc.hide_viewport = False
        return True
    return any(ensure_vis(ch, name) for ch in lc.children)
ensure_vis(view_lc, 'Aris_BaseBody_Mark2')
ensure_vis(view_lc, 'Hina_Bunny_迁移')

# 6) 五套换装方案集合 exclude
OTHER = {'Aris_Armed_Mark2', 'Aris_Bunny_Mark2', 'Aris_SportsBra_Mark2',
         'Aris_RaceSwimsuit_Mark2', 'Aris_Uniform_Mark2', 'Aris_BodySuit_Mark2'}
def set_excl(lc, names):
    hit = False
    if lc.collection.name in names:
        lc.exclude = True
        hit = True
    for ch in lc.children:
        hit |= set_excl(ch, names)
    return hit
set_excl(view_lc, OTHER)

# 7) 恢复 BaseBody 集合成员可见（占位件除外——占位件已在步骤4隐藏）
if bb := bpy.data.collections.get('Aris_BaseBody_Mark2'):
    for o in bb.objects:
        if o.type == 'MESH' and len(o.data.vertices) > 40:
            o.hide_viewport = False
            o.hide_render = False

# 8) 核验
vis = [o.name for o in bpy.data.objects if o.type == 'MESH' and not o.hide_viewport]
print('[终态] 可见 mesh %d:' % len(vis))
for n in vis[:20]:
    print('  ', n)

bpy.ops.wm.save_mainfile()
print('[已保存]')
sys.stdout.flush()
