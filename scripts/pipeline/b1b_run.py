# GAP70 B1 第二批：剩余 B 类族（02x-03x 段 HairACC/Chain/Ring）+ σ 抽查 2 件
import bpy, sys, importlib.util, json, time, os
import numpy as np

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

classes = json.load(open(BASE + r'\b1_classes.json', encoding='utf-8'))
done_first = {'004_Cat_EarHair', '005_Cat_Tail', '007_Cat_EarHair', '008_Cat_Tail',
              '008_Cat_Tail_Ribbon', '00B_Cat_Tail_Ribbon', '00R_Horn',
              '00V_しっぽ１', '00W_しっぽ１', '00W_しっぽ２'}
B_REST = [b for b in classes['B'] if b not in done_first]
print('[B1b] B 类剩余 %d 族: %s' % (len(B_REST), B_REST[:12]))

bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
want_names = []
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    for base in B_REST:
        for n in src.objects:
            if isinstance(n, str) and (n == base or n.startswith(base + '.')):
                want_names.append(n)
    snapshot = list(want_names)
    dst.objects = want_names
linked = 0
in_scene = set(bpy.context.scene.objects.keys())
for n in snapshot:
    if n in in_scene:
        continue
    o = bpy.data.objects.get(n, None)
    if o is not None:
        bpy.context.scene.collection.objects.link(o)
        linked += 1
print('[B1b] append %d（link %d）' % (len(snapshot), linked))

garment_full = sorted(set(n for n in snapshot if n in bpy.data.objects))
print('[B1b] GARMENTS=%d' % len(garment_full))

lq = kl.Liquefy(cfg=dict(
    GARMENTS=garment_full,
    PHI_SMOOTH_ROUNDS=20, PHI_SMOOTH_LAMBDA=0.5,
    BONE_MIX_K=4, BONE_MIX_SIGMA=0.02), verbose=False)
lq.load(); lq.sample(); lq.build_phi(); lq.apply_anchors()

def live(g, new, k):
    try:
        for w in bpy.context.window_manager.windows:
            w.screen.tag_redraw()
    except Exception:
        pass

res = lq.warp(apply=True, live=live)

bks = {}
for g in lq.garments:
    c = g.copy(); c.data = g.data.copy(); c.name = g.name + '_B1b前'
    if c.name not in bpy.context.scene.objects:
        bpy.context.scene.collection.objects.link(c)
    c.hide_viewport = c.hide_render = True
    c.data.use_fake_user = True
    bks[g.name] = c.name

# σ 抽查 2 件（最大位移件 + 随机件）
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

# 找 hi1 原件（重开 hi1 取）
bpy.ops.wm.open_mainfile(filepath=BASE + r'\hi1.blend')
orig_map = {}
for b in set(n.split('.')[0] for n in garment_full):
    cand = [(o.name, o) for o in bpy.data.objects
            if o.type == 'MESH' and (o.name == b or o.name.startswith(b + '.'))]
    if cand:
        cand.sort(key=lambda x: -x[1].data.vertices.__len__() if hasattr(x[1].data.vertices, '__len__') else 0)
        orig_map[b] = cand[0][0]
print('[σ抽查] 原件定位 %d' % len(orig_map))

sigma = {}
for b in list(orig_map)[:2]:
    # 原件 vs 场后
    bpy.ops.wm.open_mainfile(filepath=BASE + r'\hi1.blend')
    Vo = kl._verts(bpy.data.objects[orig_map[b]])
    bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
    after = [o for o in bpy.data.objects if o.name == b or o.name.startswith(b + '.')]
    if not after:
        continue
    A = after[0]
    V1 = kl._verts(A)
    if len(Vo) != len(V1):
        sigma[b] = 'TOPO'
        continue
    sigma[b] = sigma_metrics(Vo, V1, tris_of(A.data))
    print('[σ] %-20s flip=%d med=%s cond99=%s' % (b, sigma[b]['flip'], sigma[b]['med'], sigma[b]['cond_p99']))

ts = time.strftime('%Y%m%dT%H%M%S')
out = BASE + ('\\gap70_B1b_%s.blend' % ts)
bpy.ops.wm.save_as_mainfile(filepath=out)
report = dict(batch='B1b', n=len(garment_full), disp=res, backups=len(bks),
              archive=out, sigma=sigma)
json.dump(report, open(BASE + r'\gap70_B1b_report.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('[B1b] 终档 %s' % out)
sys.stdout.flush()
bpy.ops.wm_quit_blender()
