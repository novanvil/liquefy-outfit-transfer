import bpy, os
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\aris.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
print("=== Aris 素体头部相关对象（BaseBody 集合）===")
bb = bpy.data.collections.get("Aris_BaseBody_Mark2")
if bb:
    def walk(c, d=0):
        for o in c.objects:
            if o.type == "MESH":
                import numpy as _np
                V = _np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V=V.reshape(-1,3)
                zmax = V[:,2].max() if len(V) else 0
                if zmax > 1.20:
                    print("  %-32s v=%-6d z=[%.3f %.3f]" % (o.name, len(V), V[:,2].min(), V[:,2].max()))
        for ch in c.children: walk(ch, d+1)
    walk(bb)
print("=== 全场景 z>1.25 的 mesh（含头发/头）===")
for o in bpy.data.objects:
    if o.type != "MESH": continue
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V=V.reshape(-1,3)
    if len(V) and V[:,2].max() > 1.25:
        print("  %-36s v=%-6d z=[%.3f %.3f] colls=%s" % (
            o.name, len(V), V[:,2].min(), V[:,2].max(), [c.name for c in o.users_collection][:2]))