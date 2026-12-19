import bpy, os
import numpy as np
from mathutils import Vector
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_full.blend")
TGT = ["01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi","01F_RevBunny_Glove_Hi","017_BunnySuit_Hi"]
print("=== 黑兔件连通域 + 位置诊断 ===")
for n in TGT:
    o = bpy.data.objects.get(n)
    if o is None: print("MISS", n); continue
    me = o.data
    V = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    parent = np.arange(len(V))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    ea = np.empty(len(me.edges)*2, dtype=np.int64); me.edges.foreach_get("vertices", ea)
    for e in ea.reshape(-1,2):
        ra, rb = find(int(e[0])), find(int(e[1]))
        if ra != rb: parent[rb] = ra
    roots = np.array([find(i) for i in range(len(V))])
    uniq = np.unique(roots)
    print("  %-26s v=%-6d 连通域=%d" % (n, len(V), len(uniq)))
    for rt in uniq:
        idx = np.where(roots == rt)[0]
        P = V[idx]
        print("      域 n=%-5d 质心=[%7.3f %7.3f %7.3f] bbox=[%.3f %.3f %.3f]" % (
            len(idx), P[:,0].mean(), P[:,1].mean(), P[:,2].mean(),
            P[:,0].max()-P[:,0].min(), P[:,1].max()-P[:,1].min(), P[:,2].max()-P[:,2].min()))