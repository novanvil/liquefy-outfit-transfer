import bpy, os, json
BASE = os.environ.get('LBT_DATA', '')
MAPF = os.environ.get('LBT_REPO', '') + '\\manifests\\_aris_bunny_map.json'

# 从 aris.blend 提取权威映射
bpy.ops.wm.open_mainfile(filepath=BASE + r"\aris.blend")
root = bpy.data.collections.get("Aris_Bunny_Mark2")
def subtree(c):
    out = [c]
    for ch in c.children: out += subtree(ch)
    return out
aris_map = {}
for c in subtree(root):
    for o in c.objects:
        aris_map.setdefault(o.name, []).append(c.name)
json.dump(aris_map, open(MAPF, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("MAP 已写:", len(aris_map), "objects")

# 立即在同一进程内还原（不切档，避免 map 丢失）
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_on_aris.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
hina_c = bpy.data.collections.get("Hina_Bunny_迁移")
members = sorted(hina_c.objects.keys())
stolen = [n for n in members if n in aris_map]
genuine = [n for n in members if n not in aris_map]
print("Hina 集合 %d = 盗走 %d + 真 %d" % (len(members), len(stolen), len(genuine)))
print("=== 盗走清单 ===")
for n in stolen: print("  ", n, "->", aris_map[n])
print("=== 真 Hina 清单 ===")
for n in genuine: print("  ", n)

restored = 0
for n in stolen:
    o = bpy.data.objects.get(n)
    if o is None: continue
    if o.name in hina_c.objects:
        hina_c.objects.unlink(o)
    for cname in aris_map[n]:
        c = bpy.data.collections.get(cname)
        if c is None:
            print("  [WARN] 缺集合", cname); continue
        if o.name not in c.objects:
            c.objects.link(o)
    restored += 1
print("[还原] %d" % restored)
print("=== 还原后 Hina_Bunny_迁移 %d 件 ===" % len(hina_c.objects))
for n in sorted(hina_c.objects.keys()): print("  ", n)
ab = bpy.data.collections.get("Aris_Bunny_Mark2")
if ab:
    tot = sum(len(c.objects) for c in subtree(ab))
    print("=== Aris_Bunny_Mark2 子树 %d 件（权威 465）===" % tot)
bpy.ops.wm.save_mainfile()
print("[已保存]")