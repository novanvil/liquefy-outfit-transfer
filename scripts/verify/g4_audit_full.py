import os
import bpy, json
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_on_aris.blend")
print("=== 1) 集合清单 ===")
for c in bpy.data.collections:
    vis = []
    lc = bpy.context.view_layer.layer_collection
    def scan(l, path):
        if l.collection == c:
            vis.append((path + "/" + l.collection.name, l.exclude, l.hide_viewport))
        for ch in l.children:
            scan(ch, path + "/" + l.collection.name)
    scan(bpy.context.view_layer.layer_collection, "")
    print("  %-28s objects=%d vis=%s" % (c.name, len(c.objects), vis if vis else "不在视图层"))
print("=== 2) 兔女郎件材质 ===")
for n in sorted(set(o.name.split(".")[0] for o in bpy.data.objects if o.type=="MESH" and "unny" in o.name)):
    o = bpy.data.objects.get(n) or next((x for x in bpy.data.objects if x.name.startswith(n)), None)
    if o is None: continue
    mats = [s.material.name if s.material else "None" for s in o.material_slots]
    # 材质节点里有没有 image
    imgs = []
    for s in o.material_slots:
        m = s.material
        if m and m.use_nodes:
            for nd in m.node_tree.nodes:
                if nd.type == "TEX_IMAGE" and nd.image:
                    imgs.append(nd.image.name)
    print("  %-28s mats=%s imgs=%s" % (o.name, mats[:3], imgs[:3]))
print("=== 3) 非兔女郎可见 mesh ===")
vis = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_viewport and "unny" not in o.name]
for o in vis[:10]:
    print("  %s v=%d" % (o.name, len(o.data.vertices)))
print("  共 %d 件" % len(vis))