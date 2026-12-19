import bpy, os, json, importlib.util
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
spec = importlib.util.spec_from_file_location("lq", os.path.join(REPO, "src", "kot_liquefy.py"))
kl = importlib.util.module_from_spec(spec); spec.loader.exec_module(kl)
N = "01B_Jacket.007"
def tris_of(me):
    ts = []
    for p in me.polygons:
        idx = list(p.vertices)
        for k in range(1, len(idx)-1): ts.append((idx[0], idx[k], idx[k+1]))
    return np.array(ts, dtype=np.int64).reshape(-1, 3)
bpy.ops.wm.open_mainfile(filepath=BASE + r"\w3_v5_warped.blend")
c = [o for o in bpy.data.objects if o.type=="MESH" and (o.name==N or o.name.startswith(N+"."))][0]
V0 = kl._verts(c)
bpy.ops.wm.open_mainfile(filepath=BASE + r"\w3_v5_hiprecision.blend")
A = [o for o in bpy.data.objects if o.type=="MESH" and (o.name==N or o.name.startswith(N+"."))][0]
V1 = kl._verts(A)
T = tris_of(A.data)
# σ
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
sj = dt/np.maximum(np.abs(j11)*np.sqrt(j12**2+j22**2), 1e-12)
flip = int(((~ok)|(sj<=0)).sum())
print("[σ-ARAP] flip=%d (前值474)" % flip)
# 边应变
e = set()
for tri in T:
    for a,b in ((tri[0],tri[1]),(tri[1],tri[2]),(tri[2],tri[0])):
        e.add((min(a,b), max(a,b)))
e = np.array(sorted(e))
L0 = np.linalg.norm(V0[e[:,0]]-V0[e[:,1]], axis=1)
L1 = np.linalg.norm(V1[e[:,0]]-V1[e[:,1]], axis=1)
s = (L1-L0)/np.maximum(L0, 1e-12)
print("[边-ARAP] p99=%.2f%% (前值51.71%%) max=%.2f%%" % (np.percentile(s,99)*100, s.max()*100))