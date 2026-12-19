import bpy, os, sys, importlib.util
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
spec = importlib.util.spec_from_file_location("lq", os.path.join(REPO, "src", "kot_liquefy.py"))
kl = importlib.util.module_from_spec(spec); spec.loader.exec_module(kl)
cfg = dict(GARMENTS=["011_BunnyBand_Ear_Hi.001"],
    SRC_BLEND=os.path.join(BASE,"hi1.blend"), DST_BLEND=os.path.join(BASE,"aris.blend"),
    SRC_BODY="00A_Body_Hina_Hi.006", DST_BODY="006_Body_Aris_Mark2", DST_RIG="Armature.022",
    PHI_SMOOTH_ROUNDS=20, PHI_SMOOTH_LAMBDA=0.5, BONE_MIX_K=4, BONE_MIX_SIGMA=0.02,
    WV_K=8, WV_SIGMA=0.03, S_BLEND=0.02, GLOBAL_SCALE=1.083,
    RIGID_H_MM=10.0, RIGID_MIN_VERTS=20)
lq = kl.Liquefy(cfg=cfg, verbose=True)
lq.load(); lq.sample(); lq.build_phi(); lq.apply_anchors()
g = lq.garments[0]
D = lq.S[g.name]["M1"]
V, h, q = D["V"], D["h"], D["q"]
me = g.data
ea = np.empty(len(me.edges)*2, dtype=np.int64); me.edges.foreach_get("vertices", ea)
parent = np.arange(len(V))
def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]; x = parent[x]
    return x
for e in ea.reshape(-1,2):
    ra, rb = find(int(e[0])), find(int(e[1]))
    if ra != rb: parent[rb] = ra
roots = np.array([find(i) for i in range(len(V))])
print("DIAG 连通域数:", len(np.unique(roots)))
for rt in np.unique(roots):
    idx = np.where(roots == rt)[0]
    hh = np.abs(h[idx]); hh = hh[~np.isnan(hh)]
    trig = len(idx)>=20 and len(hh)>0 and float(np.percentile(hh,50))*1000 > 10.0
    print("DIAG 域 n=%d h50=%.1fmm 触发=%s" % (len(idx), np.percentile(hh,50)*1000 if len(hh) else -1, trig))