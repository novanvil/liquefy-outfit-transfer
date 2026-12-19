import bpy, os, json
BASE = os.environ.get('LBT_DATA', '')
MAPF = os.environ.get('LBT_REPO', '') + '\\manifests\\_aris_bunny_map.json'
aris_map = json.load(open(MAPF, encoding="utf-8"))
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_on_aris.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
def subtree(c):
    out = [c]
    for ch in c.children: out += subtree(ch)
    return out
ab = bpy.data.collections.get("Aris_Bunny_Mark2")
tot = sum(len(c.objects) for c in subtree(ab))
print("Aris_Bunny_Mark2 子树对象:", tot, "（权威 465）")
# 逐件核验：每个 aris_map 的 object 是否都在其原集合里
missing = []
for n, cs in aris_map.items():
    o = bpy.data.objects.get(n)
    if o is None:
        missing.append((n, "OBJECT_MISSING")); continue
    for cname in cs:
        c = bpy.data.collections.get(cname)
        if c is None:
            missing.append((n, "COLL_MISSING:" + cname)); continue
        if o.name not in c.objects:
            missing.append((n, "NOT_IN:" + cname))
print("成员缺失/错位:", len(missing))
for m in missing[:12]: print("  ", m)
hina_c = bpy.data.collections.get("Hina_Bunny_迁移")
print("Hina_Bunny_迁移:", len(hina_c.objects), "件")
wrong = [n for n in hina_c.objects.keys() if n in aris_map]
print("仍有盗走件:", len(wrong), wrong[:5])