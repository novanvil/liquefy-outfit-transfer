import bpy, os
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_on_aris.blend")
hina_c = bpy.data.collections.get("Hina_Bunny_迁移")
print("=== Hina_Bunny_迁移 全部成员 ===")
for o in sorted(hina_c.objects.keys()):
    print("  ", o)
print("count", len(hina_c.objects))
print("=== Aris_Bunny_Mark2 及其子集合结构 ===")
def walk(c, d=0):
    print("  " * d + "|-- " + c.name + " (%d obj)" % len(c.objects))
    for o in c.objects:
        print("  " * d + "     * " + o.name)
    for ch in c.children:
        walk(ch, d + 1)
ab = bpy.data.collections.get("Aris_Bunny_Mark2")
if ab: walk(ab)
else: print("Aris_Bunny_Mark2 缺失")