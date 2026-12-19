import bpy, sys, importlib.util, json, glob, os, time
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh
BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
n = sys.argv[sys.argv.index("--g") + 1]
prof = json.load(open(os.path.join(REPO, "manifests", "refine_profile.json"), encoding="utf-8"))
bands = json.load(open(os.path.join(REPO, "manifests", "garment_bands.json"), encoding="utf-8"))
p = n.split(".")[0]
# 带表键是分段 base 名（01R_Shose / 01F_NeckBelt…）——最长前缀匹配
band = None
for k, v in bands.items():
    if p == k or p.startswith(k):
        if band is None or len(k) > len(band[0]):
            band = (k, v)
band = band[1] if band else {"lo_mm": 2.0, "hi_mm": 15.0}
spec = importlib.util.spec_from_file_location("liquefy", os.path.join(REPO, "src", "kot_liquefy.py"))
kl = importlib.util.module_from_spec(spec); spec.loader.exec_module(kl)
src = os.path.join(BASE, "w3_v6_refined.blend")
if not os.path.exists(src):
    src = sorted(glob.glob(BASE + r"\w3_v5_hiprecision.blend"))[-1]
bpy.ops.wm.open_mainfile(filepath=src)
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
tb = bpy.data.objects.get("006_Body_Aris_Mark2")
_b = bmesh.new(); _b.from_mesh(tb.data)
body_tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
Md = tb.matrix_world.copy(); Mdi = Md.inverted()
g = bpy.data.objects.get(n)
me = g.data
lo_m, hi_m = band["lo_mm"]/1000.0, band["hi_mm"]/1000.0
edges = np.empty(len(me.edges)*2); me.edges.foreach_get("vertices", edges)
edges = edges.reshape(-1,2).astype(np.int64)
ei, ej = edges[:,0], edges[:,1]
deg = np.zeros(len(me.vertices)); np.add.at(deg, ei, 1); np.add.at(deg, ej, 1)
step_limit = prof["relax_step_limit_mm"]/1000.0
lam = prof["diffusion_lambda"]
for it in range(prof["iterations"]):
    Vcur = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", Vcur)
    Vcur = Vcur.reshape(-1,3)
    Dvec = np.zeros_like(Vcur); nfix = 0
    for i in range(len(Vcur)):
        pl = Mdi @ Vector(Vcur[i])
        loc, nrm, _ix, dist = body_tree.find_nearest(pl)
        if loc is None: continue
        surf_w = np.array(Md @ loc)
        nw = np.array((Md.to_3x3() @ nrm).normalized())
        if dist < lo_m: Dvec[i] = (surf_w + nw*lo_m) - Vcur[i]; nfix += 1
        elif dist > hi_m: Dvec[i] = (surf_w + nw*hi_m) - Vcur[i]; nfix += 1
    for _ in range(prof["diffusion_rounds_per_iter"]):
        nb = np.zeros_like(Dvec)
        np.add.at(nb, ei, Dvec[ej]); np.add.at(nb, ej, Dvec[ei])
        nb = nb / np.maximum(deg, 1)[:, None]
        Dvec = Dvec + lam*(nb - Dvec)*(deg > 0)[:, None]
    dn = np.linalg.norm(Dvec, axis=1)
    scale = np.ones(len(Dvec)); over = dn > step_limit
    scale[over] = step_limit/np.maximum(dn[over], 1e-9)
    Vnew = Vcur + Dvec*scale[:, None]
    me.vertices.foreach_set("co", Vnew.astype(np.float64).reshape(-1))
    me.update()
    print("[refine]", p, "iter", it, "fix", nfix, "clamp", int(over.sum()))
Vend = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", Vend)
Vend = Vend.reshape(-1,3)
d = np.array([body_tree.find_nearest(Mdi @ Vector(pv))[3] for pv in Vend])
inb = ((d >= lo_m) & (d <= hi_m)).mean()*100
print("[done]", p, "d50=%.1f d95=%.1f 带内=%.1f 贴触=%.1f 超带=%.1f" % (
    np.median(d)*1000, np.percentile(d,95)*1000, inb, (d<0.001).mean()*100, (d>hi_m).mean()*100))
bpy.ops.wm.save_mainfile()