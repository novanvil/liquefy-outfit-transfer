# GAP70 终验 — σ 抽查（B45 批抽 3 件：头部装饰/翼/内着细件）+ 全量四方位渲染
import bpy, sys, importlib.util, json, glob, os, math, time
import numpy as np
from mathutils import Vector

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

w3 = sorted(glob.glob(BASE + r'\gap70_B45_w3_*.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=w3)
print('[σ] 载入 %s' % os.path.basename(w3))

# 抽查件：band-aid（贴身小件）/ Wing2（翼骨装饰）/ Heart_Nippless（胸贴）
PICKS = ['002_band-aid_Top', '012_Wing2ACC', '00G_Heart_Nippless']

def tris_of(me):
    ts = []
    for p in me.polygons:
        idx = list(p.vertices)
        for k in range(1, len(idx) - 1):
            ts.append((idx[0], idx[k], idx[k + 1]))
    return np.array(ts, dtype=np.int64).reshape(-1, 3)

def sigma_metrics(V0, V1, T):
    a0, b0, c0 = V0[T[:, 0]], V0[T[:, 1]], V0[T[:, 2]]
    a1, b1, c1 = V1[T[:, 0]], V1[T[:, 1]], V1[T[:, 2]]
    e1 = b0 - a0
    n = np.cross(e1, c0 - a0)
    nl = np.linalg.norm(n, axis=1); ne1 = np.linalg.norm(e1, axis=1)
    good = (nl > 1e-12) & (ne1 > 1e-12)
    e1u = e1 / np.maximum(ne1[:, None], 1e-12)
    nu = n / np.maximum(nl[:, None], 1e-12)
    e2u = np.cross(nu, e1u)
    u0 = np.einsum('ij,ij->i', b0 - a0, e1u)
    w0 = np.einsum('ij,ij->i', c0 - a0, e1u)
    v0 = np.einsum('ij,ij->i', c0 - a0, e2u)
    u1 = np.einsum('ij,ij->i', b1 - a1, e1u)
    w1 = np.einsum('ij,ij->i', c1 - a1, e1u)
    v1 = np.einsum('ij,ij->i', c1 - a1, e2u)
    detE = u0 * v0
    ok = good & (np.abs(detE) > 1e-14)
    safe = np.where(ok, detE, 1.0)
    j11 = u1 / np.where(ok, u0, 1.0)
    j12 = (w1 * u0 - u1 * w0) / safe
    j22 = v1 / np.where(ok, v0, 1.0)
    tr = j11 + j22
    dt = j11 * j22
    root = np.sqrt(np.maximum((tr / 2) ** 2 - dt, 0))
    s1 = np.abs(tr / 2 + root); s2 = np.abs(tr / 2 - root)
    lo = np.minimum(s1, s2); hi = np.maximum(s1, s2)
    s1, s2 = hi, np.where(lo > 1e-9, lo, 0)
    cond = np.where(s2 > 1e-9, s1 / np.maximum(s2, 1e-9), 1e9)
    sj = dt / np.maximum(np.abs(j11) * np.sqrt(j12 ** 2 + j22 ** 2), 1e-12)
    flip = int(((~ok) | (sj <= 0)).sum())
    m = ok
    return dict(flip=flip, n=int(m.sum()), med=round(float(np.median(s1[m])), 3),
                cond_p99=round(float(np.percentile(cond[m], 99)), 2))

# 原件基线
bpy.ops.wm.open_mainfile(filepath=BASE + r'\hi1.blend')
orig = {}
for p in PICKS:
    cands = [(o.name, o) for o in bpy.data.objects
             if o.type == 'MESH' and (o.name == p or o.name.startswith(p + '.'))]
    if cands:
        orig[p] = (cands[0][0], kl._verts(cands[0][1]))

bpy.ops.wm.open_mainfile(filepath=w3)
out = {}
for p in PICKS:
    A = next((o for o in bpy.data.objects if o.name == p or o.name.startswith(p + '.')), None)
    if A is None or p not in orig:
        out[p] = 'MISSING'
        continue
    V1 = kl._verts(A)
    V0 = orig[p][1]
    if len(V0) != len(V1):
        out[p] = 'TOPO'
        continue
    r = sigma_metrics(V0, V1, tris_of(A.data))
    out[p] = r
    print('[σ] %-22s flip=%-4d med=%s cond99=%s' % (p, r['flip'], r['med'], r['cond_p99']))

json.dump(out, open(BASE + r'\liquefy_sigma_spot.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)

# ---- 全量四方位渲染 ----
sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x, sc.render.resolution_y = 900, 1200
sc.render.image_settings.file_format = 'PNG'
OUT = BASE + r'\liquefy_renders'
target = Vector((0, 0, 0.85))
for az, nm in ((0, 'az000'), (90, 'az090'), (180, 'az180'), (270, 'az270')):
    cd = bpy.data.cameras.new('qc')
    cam = bpy.data.objects.new('qc_%s' % nm, cd)
    sc.collection.objects.link(cam)
    cd.lens = 60
    r = 2.6
    cam.location = target + Vector((r * math.sin(math.radians(az)), -r * math.cos(math.radians(az)), 0.35))
    dvec = target - cam.location
    cam.rotation_euler = dvec.to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, 'full70_after_%s.png' % nm)
    bpy.ops.render.render(write_still=True)
    print('[渲染] full70_after_%s.png' % nm)

ts = time.strftime('%Y%m%dT%H%M%S')
final = BASE + ('\\hina_on_aris_FULL_%s.blend' % ts)
bpy.ops.wm.save_as_mainfile(filepath=final)
print('[终档] %s' % final)
sys.stdout.flush()
bpy.ops.wm_quit_blender()
