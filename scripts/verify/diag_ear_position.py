import bpy, os
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
# 原件兔耳 z 位置 vs Hina 头顶
bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
print("=== Hina 原件 z 参照 ===")
for n in ["011_BunnyBand_Ear_Hi.001","00Z_BunnyBand.002","000_Head_Hina.006","000_Head_Hina"]:
    o = bpy.data.objects.get(n)
    if o is None:
        cand = [x.name for x in bpy.data.objects if "Head" in x.name and x.type=="MESH"][:4]
        if n.startswith("000_Head"): print("  %s 缺失，候选=%s" % (n, cand))
        continue
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V=V.reshape(-1,3)
    print("  %-30s v=%-6d z=[%.3f %.3f]" % (n, len(V), V[:,2].min(), V[:,2].max()))
# Hina 头
for o in bpy.data.objects:
    if o.type=="MESH" and "Head" in o.name and len(o.data.vertices)>3000:
        V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V=V.reshape(-1,3)
        print("  [头] %-28s v=%-6d z=[%.3f %.3f]" % (o.name, len(V), V[:,2].min(), V[:,2].max()))
        break
# Hina 素体 neck 范围
hina = bpy.data.objects.get("00A_Body_Hina_Hi.006")
V = np.empty(len(hina.data.vertices)*3); hina.data.vertices.foreach_get("co", V); V=V.reshape(-1,3)
print("  Hina 素体 z=[%.3f %.3f]" % (V[:,2].min(), V[:,2].max()))
# Aris 素体脖子 z
bpy.ops.wm.open_mainfile(filepath=BASE + r"\aris.blend")
a = bpy.data.objects.get("006_Body_Aris_Mark2")
V = np.empty(len(a.data.vertices)*3); a.data.vertices.foreach_get("co", V); V=V.reshape(-1,3)
print("=== Aris ===")
print("  Aris 素体 z=[%.3f %.3f]" % (V[:,2].min(), V[:,2].max()))
# 素体在 z>1.20 的顶点数（脖子/头）
for zth in (1.15, 1.20, 1.25):
    n = (V[:,2] > zth).sum()
    print("  z>%.2f: %d 顶点" % (zth, n))