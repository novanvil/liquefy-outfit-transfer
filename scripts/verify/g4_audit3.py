import bpy, os
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_on_aris.blend")
print("=== vis non-bunny ===")
vis = [o for o in bpy.data.objects if o.type=="MESH" and not o.hide_viewport and "unny" not in o.name]
for o in vis[:12]: print("  %s v=%d" % (o.name, len(o.data.vertices)))
print("  total", len(vis))
print("=== 兔女郎件 hide 状态 ===")
for o in bpy.data.objects:
    if o.type=="MESH" and "unny" in o.name:
        if o.hide_viewport:
            print("  HIDDEN", o.name)
print("=== Top_Hi / 连体衣 ===")
for o in bpy.data.objects:
    if "Top" in o.name and o.type=="MESH":
        print("  %s v=%d hide=%s" % (o.name, len(o.data.vertices), o.hide_viewport))
print("=== images missing ===")
tot = miss = 0; miss_names = []
for img in bpy.data.images:
    if img.name in ("Render Result", "Viewer Node"): continue
    tot += 1
    if img.packed_file: continue
    try: fp = bpy.path.abspath(img.filepath)
    except: fp = ""
    if fp and not os.path.exists(fp):
        miss += 1; miss_names.append(img.name[:20])
print("images", tot, "missing", miss)
if miss_names: print("  miss list:", miss_names[:8])