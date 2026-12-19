import bpy, os, json, importlib.util
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
spec = importlib.util.spec_from_file_location("lq", os.path.join(REPO, "src", "kot_liquefy.py"))
kl = importlib.util.module_from_spec(spec); spec.loader.exec_module(kl)
G9 = ["01B_Jacket.007", "013_Button.006", "01S_Skirt_Hi.001", "01N_Panty_Hi.001",
      "00Z_Belt.004", "01F_NeckBelt_Low.003", "022_Coat", "01R_Shose_Hina_Hi", "00K_Glove_Hi"]
def tris_of(me):
    ts = []
    for p in me.polygons:
        idx = list(p.vertices)
        for k in range(1, len(idx)-1): ts.append((idx[0], idx[k], idx[k+1]))
    return np.array(ts, dtype=np.int64).reshape(-1, 3)
def sigma_metrics(V0, V1, T):
    a0,b0,c0 = V0[T[:,0]],V0[T[:,1]],V0[T[:,2]]
    a1,b1,c1 = V1[T[:,0]],V1[T[:,1]],V1[T[:,2]]
    e1 = b0-a0; n = np.cross(e1, c0-a0)
    nl = np.linalg.norm(n,axis=1); ne1 = np.linalg.norm(e1,axis=1)
    good = (nl>1e-12)&(ne1>1e-12)
    e1u = e1/np.maximum(ne1[:,None],1e-12)
    nu = n/np.maximum(nl[:,None],1e-12)
    e2u = np.cross(nu, e1u)
    u0 = np.einsum("ij,ij->i", b0-a0, e1u)
    w0 = np.einsum("ij,ij->i", c0-a0, e1u)
    v0 = np.einsum("ij,ij->i", c0-a0, e2u)
    u1 = np.einsum("ij,ij->i", b1-a1, e1u)
    w1 = np.einsum("ij,ij->i", c1-a1, e1u)
    v1 = np.einsum("ij,ij->i", c1-a1, e2u)
    detE = u0*v0
    ok = good & (np.abs(detE)>1e-14)
    safe = np.where(ok, detE, 1.0)
    j11 = u1/np.where(ok, u0, 1.0)
    j12 = (w1*u0-u1*w0)/safe
    j22 = v1/np.where(ok, v0, 1.0)
    tr = j11+j22; dt = j11*j22
    root = np.sqrt(np.maximum((tr/2)**2-dt, 0))
    s1 = np.abs(tr/2+root); s2 = np.abs(tr/2-root)
    lo = np.minimum(s1,s2); hi = np.maximum(s1,s2)
    s1,s2 = hi, np.where(lo>1e-9, lo, 0)
    cond = np.where(s2>1e-9, s1/np.maximum(s2,1e-9), 1e9)
    sj = dt/np.maximum(np.abs(j11)*np.sqrt(j12**2+j22**2), 1e-12)
    flip = int(((~ok)|(sj<=0)).sum())
    m = ok
    return dict(flip=flip, n=int(m.sum()), med=round(float(np.median(s1[m])),3),
                cond_p99=round(float(np.percentile(cond[m],99)),2))
def edge_strain(V0, V1, T):
    e = set()
    for tri in T:
        for a,b in ((tri[0],tri[1]),(tri[1],tri[2]),(tri[2],tri[0])):
            e.add((min(a,b), max(a,b)))
    e = np.array(sorted(e))
    L0 = np.linalg.norm(V0[e[:,0]]-V0[e[:,1]], axis=1)
    L1 = np.linalg.norm(V1[e[:,0]]-V1[e[:,1]], axis=1)
    s = (L1-L0)/np.maximum(L0, 1e-12)
    return dict(p99=round(float(np.percentile(s,99))*100,2), max=round(float(s.max())*100,2))
# V0 = 精修前（warped：场迁移刚完成）
bpy.ops.wm.open_mainfile(filepath=BASE + r"\w3_v5_warped.blend")
V0s = {}
for n in G9:
    p = n.split(".")[0]
    c = [o for o in bpy.data.objects if o.type=="MESH" and (o.name==n or o.name.startswith(n+"."))]
    if c: V0s[p] = kl._verts(c[0])
# V1 = 精修后
bpy.ops.wm.open_mainfile(filepath=BASE + r"\w3_v5_hiprecision.blend")
out = {}
for n in G9:
    p = n.split(".")[0]
    if p not in V0s: out[p]="NO_V0"; continue
    A = next((o for o in bpy.data.objects if o.type=="MESH" and (o.name==n or o.name.startswith(n+"."))), None)
    if A is None: out[p]="MISS"; continue
    V1 = kl._verts(A); V0 = V0s[p]
    if len(V0)!=len(V1): out[p]="TOPO"; continue
    T = tris_of(A.data)
    r = sigma_metrics(V0, V1, T)
    r["strain"] = edge_strain(V0, V1, T)
    out[p] = r
    verdict = "PASS" if (r["flip"]==0 and r["strain"]["p99"]<=5.0) else "FAIL"
    print("[F3b] %-16s flip=%-5d med=%-6s cond99=%-8s 边p99=%6s%% max=%7s%%  %s" % (
        p, r["flip"], r["med"], r["cond_p99"], r["strain"]["p99"], r["strain"]["max"], verdict))
json.dump(out, open(os.path.join(REPO,"manifests","w3_f3b_increment.json"),"w",encoding="utf-8"), ensure_ascii=False, indent=1)
print("-> w3_f3b_increment.json")