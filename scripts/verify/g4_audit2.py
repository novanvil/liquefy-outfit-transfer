import bpy, os
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_on_aris.blend")
print("=== mats ===")
for n in sorted(set(o.name.split(".")[0] for o in bpy.data.objects if o.type=="MESH" and "unny" in o.name)):
    o = next((x for x in bpy.data.objects if x.name.startswith(n)), None)
    if o is None: continue
    mats = [s.material.name[:18] if s.material else "None" for s in o.material_slots]
    imgs = []
    for s in o.material_slots:
        m = s.material
        if m and m.use_nodes:
            for nd in m.node_tree.nodes:
                if nd.type == "TEX_IMAGE" and nd.image:
                    try: fp = bpy.path.abspath(nd.image.filepath)
                    except: fp = ""
                    imgs.append(nd.image.name[:14] + ("OK" if fp and os.path.exists(fp) else "M"))
    print("  %-28s m=%s" % (o.name, mats[:2]))
    if imgs: print("    img=%s" % imgs[:3])
print("=== vis non-bunny ===")
vis = [o for o in bpy.data.objects if o.type=="MESH" and not o.hide_viewport and "unny" not in o.name]
for o in vis[:8]: print("  %s v=%d" % (o.name, len(o.data.vertices)))
print("  total", len(vis))
tot = miss = 0
for img in bpy.data.images:
    if img.name in ("Render Result", "Viewer Node"): continue
    tot += 1
    if img.packed_file: continue
    try: fp = bpy.path.abspath(img.filepath)
    except: fp = ""
    if fp and not os.path.exists(fp): miss += 1
print("images", tot, "missing", miss)