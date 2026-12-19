# P5 终验收 — 裙 K 轮补 + 四方位渲染（before/after）+ GUI 展示准备
# 渲染两张对照：场前（原 Hina 穿法 append 原样）vs 场后（liquefy_p4b 终态）
import bpy, sys, importlib.util, json, time, glob, os, math
import numpy as np
from mathutils import Vector

BASE = os.environ.get('LBT_DATA', '')
OUT = BASE + r'\liquefy_renders'
os.makedirs(OUT, exist_ok=True)
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

# ---- 1) 裙 K 轮（在 p4b 终态上）----
p4b = sorted(glob.glob(BASE + r'\liquefy_p4b_*.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=p4b)
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n in ('01S_Skirt_Hi.001', '00A_Body_Hina_Hi.006')]
for n in ('01S_Skirt_Hi.001', '00A_Body_Hina_Hi.006'):
    o = bpy.data.objects.get(n)
    if o and o.name not in bpy.context.scene.objects:
        bpy.context.scene.collection.objects.link(o)

lq = kl.Liquefy(cfg=dict(GARMENTS=['01S_Skirt_Hi.001']))
lq.load(); lq.sample(); lq.build_phi(); lq.apply_anchors()
lq.warp(apply=False)
g = lq.garments[0]
cur = lq.S[g.name]['new'].copy()
h = lq.S[g.name]['M1']['h']
tgt = np.maximum(h * 1.083, 0.002)
bmD = lq.BVH_dst; Mdi = lq.Mdi; Md = lq.Md
up = Vector((0, 1, 0))

def signed_all(P):
    d = np.empty(len(P))
    for i, p in enumerate(P):
        pl = Mdi @ Vector(p)
        loc, _n, _ix, dist = bmD.find_nearest(pl)
        if loc is None:
            d[i] = np.nan; continue
        cnt, ro = 0, pl.copy()
        for _ in range(16):
            hit = bmD.ray_cast(ro, up)
            if hit[0] is None: break
            cnt += 1; ro = hit[0] + up * 1e-6
        d[i] = -dist if (cnt % 2) else dist
    return d

me = g.data
e = np.empty(len(me.edges) * 2)
me.edges.foreach_get('vertices', e)
e = e.reshape(-1, 2).astype(np.int64)
deg = np.zeros(len(cur))
np.add.at(deg, e[:, 0], 1); np.add.at(deg, e[:, 1], 1)
hist = []
for k in range(6):
    d = signed_all(cur)
    okm = ~np.isnan(d)
    before = float((d[okm] < -0.001).mean()) * 100
    act = okm & (d < tgt - 0.001)
    if act.sum() == 0:
        break
    inc = np.zeros_like(cur)
    for i in np.where(act)[0]:
        pl = Mdi @ Vector(cur[i])
        loc, _n, _ix, _dist = bmD.find_nearest(pl)
        if loc is None: continue
        pw = Md @ loc
        dirv = pw - Vector(cur[i])
        L = dirv.length
        if L < 1e-9: continue
        inc[i] = np.array(dirv / L) * min(max(tgt[i] - d[i], 0), 0.006)
    for _ in range(3):
        nb = np.zeros_like(inc)
        np.add.at(nb, e[:, 0], inc[e[:, 1]])
        np.add.at(nb, e[:, 1], inc[e[:, 0]])
        nb = nb / np.maximum(deg, 1)[:, None]
        m = deg > 0
        inc[m] = inc[m] + 0.5 * (nb[m] - inc[m])
    cand = cur + inc
    d2 = signed_all(cand)
    ok2 = ~np.isnan(d2)
    after = float((d2[ok2] < -0.001).mean()) * 100
    if after > before + 1.0:
        break
    cur = cand
    hist.append(round(after, 1))
kl._bake(g, cur)
dfin = signed_all(cur)
okf = ~np.isnan(dfin)
skirt_final = dict(rounds=hist,
                   chuanmo=round(float((dfin[okf] < -0.001).mean()) * 100, 1),
                   d_p50=round(float(np.nanmedian(dfin)) * 1000, 2))
print('[P5-裙] %s' % json.dumps(skirt_final, ensure_ascii=False))

# ---- 2) 四方位渲染（after=当前场后全套）----
sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x, sc.render.resolution_y = 900, 1200
sc.render.image_settings.file_format = 'PNG'
target = Vector((0, 0, 0.85))
for az, nm in ((0, 'az000'), (90, 'az090'), (180, 'az180'), (270, 'az270')):
    cd = bpy.data.cameras.new('qa')
    cd.lens = 60
    cam = bpy.data.objects.new('qa_%s' % nm, cd)
    sc.collection.objects.link(cam)
    r = 2.6
    cam.location = target + Vector((r * math.sin(math.radians(az)), -r * math.cos(math.radians(az)), 0.35))
    dvec = target - cam.location
    cam.rotation_euler = dvec.to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, 'after_%s.png' % nm)
    bpy.ops.render.render(write_still=True)
    print('[P5] rendered after_%s' % nm)

json.dump(skirt_final, open(BASE + r'\liquefy_p5_skirt.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
ts = time.strftime('%Y%m%dT%H%M%S')
bpy.ops.wm.save_as_mainfile(filepath=BASE + ('\\liquefy_final_%s.blend' % ts))
print('[P5] 终态档 liquefy_final_%s.blend' % ts)
sys.stdout.flush()
bpy.ops.wm.quit_blender()
