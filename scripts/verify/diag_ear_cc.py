import bpy, os, sys
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\aris.blend")
with bpy.data.libraries.load(BASE + r"\hi1.blend", link=False) as (src, dst):
    dst.objects = ["011_BunnyBand_Ear_Hi.001", "00Z_BunnyBand.002", "013_BunnyShose_Hi"]
for n in ["011_BunnyBand_Ear_Hi.001", "00Z_BunnyBand.002", "013_BunnyShose_Hi"]:
    o = bpy.data.objects.get(n)
    if o is None: print("MISS", n); continue
    me = o.data
    parent = np.arange(len(me.vertices))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    ea = np.empty(len(me.edges)*2, dtype=np.int64); me.edges.foreach_get("vertices", ea)
    for e in ea.reshape(-1,2):
        ra, rb = find(int(e[0])), find(int(e[1]))
        if ra != rb: parent[rb] = ra
    roots = np.array([find(i) for i in range(len(me.vertices))])
    uniq, counts = np.unique(roots, return_counts=True)
    print("  %-28s v=%-5d 连通域=%d 各域顶点=%s" % (n, len(me.vertices), len(uniq), sorted(counts.tolist(), reverse=True)[:8]))