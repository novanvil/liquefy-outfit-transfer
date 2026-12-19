import bpy, os, json
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_on_aris.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
hina_c = bpy.data.collections.get("Hina_Bunny_迁移")
print("=== 31 件顶点数+位置范围（判断是否真的场迁移过）===")
hina = None
for o in bpy.data.objects:
    if o.type == "MESH" and o.name.startswith("00A_Body_Hina_Hi"):
        hina = o; break
print("Hina 素体:", hina.name if hina else "不在场")
import numpy as np
for o in sorted(hina_c.objects, key=lambda x: x.name):
    if o.type != "MESH": continue
    V = np.empty(len(o.data.vertices)*3)
    o.data.vertices.foreach_get("co", V)
    V = V.reshape(-1,3)
    c = V.mean(axis=0)
    print("  %-28s v=%-6d 质心=[%7.3f %7.3f %7.3f] z范围=[%.3f,%.3f]" % (
        o.name, len(V), c[0], c[1], c[2], V[:,2].min(), V[:,2].max()))