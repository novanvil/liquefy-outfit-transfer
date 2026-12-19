import bpy, os, sys, json, importlib.util
import numpy as np
from mathutils import Vector
BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
spec = importlib.util.spec_from_file_location("lq", os.path.join(REPO, "src", "kot_liquefy.py"))
kl = importlib.util.module_from_spec(spec); spec.loader.exec_module(kl)

bpy.ops.wm.open_mainfile(filepath=BASE + r"\aris.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
with bpy.data.libraries.load(BASE + r"\hi1.blend", link=False) as (src, dst):
    want = ["011_BunnyBand_Ear_Hi.001","00Z_BunnyBand.002","017_BunnySuit_Hi",
            "01J_RevBunny_Top_Hi","013_BunnyShose_Hi","00A_Body_Hina_Hi.006"]
    dst.objects = list(want)
for n in want:
    o = bpy.data.objects.get(n)
    if o and o.name not in bpy.context.scene.objects:
        bpy.context.scene.collection.objects.link(o)

import bmesh
from mathutils import bvhtree
hina = None
for o in bpy.data.objects:
    if o.name.startswith("00A_Body_Hina_Hi") and o.type == "MESH":
        hina = o; break
bm = bmesh.new(); bm.from_mesh(hina.data)
tree = bvhtree.BVHTree.FromBMesh(bm); bm.free()
Msi = hina.matrix_world.inverted()
Ms = hina.matrix_world.copy()

print("=== 各件 h（源素体带号法向偏距）分布 ===")
for n in want:
    if n.startswith("00A_Body"): continue
    o = bpy.data.objects.get(n)
    if o is None: continue
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    hh = np.empty(len(V))
    for i, p in enumerate(V):
        pl = Msi @ Vector(p)
        loc, nrm, _ix, _d = tree.find_nearest(pl)
        if loc is None: hh[i] = np.nan; continue
        qw = Ms @ loc
        nw = (Ms.to_3x3() @ nrm).normalized()
        hh[i] = float((Vector(p) - qw).dot(nw))
    a = np.abs(hh[~np.isnan(hh)])
    print("  %-30s |h| p50=%7.1f p90=%8.1f max=%8.1f mm  (>50mm 占比 %5.1f%%)" % (
        n, np.percentile(a,50)*1000, np.percentile(a,90)*1000, a.max()*1000,
        (a>0.050).mean()*100))