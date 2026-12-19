import bpy, os, json
BASE = os.environ.get('LBT_DATA', '')

# ---- 1) 从 aris.blend 原始档提取 Aris_Bunny_Mark2 子树的 object -> collections 权威映射 ----
bpy.ops.wm.open_mainfile(filepath=BASE + r"\aris.blend")
def subtree_collections(root):
    out = []
    def walk(c):
        out.append(c)
        for ch in c.children:
            walk(ch)
    walk(root)
    return out
root = bpy.data.collections.get("Aris_Bunny_Mark2")
if root is None:
    print("ERR: aris.blend 无 Aris_Bunny_Mark2"); raise SystemExit
cols = subtree_collections(root)
aris_map = {}
for c in cols:
    for o in c.objects:
        aris_map.setdefault(o.name, []).append(c.name)
print("=== aris.blend Aris_Bunny_Mark2 子树 ===")
print("collections:", [c.name for c in cols])
print("objects:", len(aris_map))
for n, cs in sorted(aris_map.items()):
    print("  %-32s %s" % (n, cs))

json.dump({k: v for k, v in aris_map.items()}, open(os.path.join(BASE, "_aris_bunny_map.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("-> _aris_bunny_map.json")