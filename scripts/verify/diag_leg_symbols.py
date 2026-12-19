import bpy, os
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_full.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
body = bpy.data.objects.get("006_Body_Aris_Mark2")
bm = bmesh.new(); bm.from_mesh(body.data)
tree = bvhtree.BVHTree.FromBMesh(bm); bm.free()
Mi = body.matrix_world.inverted()
print("=== 黑兔上下装：内外符号分布（左/右腿分开统计）===")
for n in ["01N_RevBunny_Under_Hi","01J_RevBunny_Top_Hi"]:
    o = bpy.data.objects.get(n)
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    d = np.empty(len(V))
    for i, pv in enumerate(V):
        pl = Mi @ Vector(pv)
        loc, nrm, _ix, dist = tree.find_nearest(pl)
        if loc is None: d[i] = np.nan; continue
        d[i] = dist if (pl-loc).dot(nrm) >= 0 else -dist
    ok = ~np.isnan(d)
    # 按 X 分左右（腿区 z<0.85）
    for lab, mask in (("左 X>0.01", (V[:,0] > 0.01)), ("右 X<-0.01", (V[:,0] < -0.01)), ("中 |X|<=0.01", np.abs(V[:,0]) <= 0.01)):
        m = mask & ok
        if m.sum() < 10: continue
        dd = d[m]
        print("  %-24s %-14s n=%-5d 外(>0)=%.1f%% 内(<0)=%.1f%% 中位=%.1fmm" % (
            n.split("_")[0]+"_"+n.split("_")[1], lab, m.sum(),
            (dd>0).mean()*100, (dd<0).mean()*100, np.median(dd)*1000))