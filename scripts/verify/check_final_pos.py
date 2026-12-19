import bpy, os
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_full.blend")
for n in ["011_BunnyBand_Ear_Hi.001","00Z_BunnyBand.002","013_BunnyShose_Hi"]:
    o = bpy.data.objects.get(n)
    if o is None: print("MISS", n); continue
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    print("  %-30s z=[%.3f %.3f] 高=%.4f 质心=[%.3f %.3f %.3f]" % (
        n, V[:,2].min(), V[:,2].max(), V[:,2].max()-V[:,2].min(),
        V[:,0].mean(), V[:,1].mean(), V[:,2].mean()))