# P2 单件验证：手套 apply（backup 先行）+ 三判据验收 + 残差账
import os
import bpy, sys, importlib.util, json, time
import numpy as np
from mathutils import Vector
from mathutils import bvhtree

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

lq = kl.Liquefy(cfg=dict(GARMENTS=['00K_Glove_Hi']))
lq.load()
lq.sample()
lq.build_phi()
lq.apply_anchors()
res = lq.warp(apply=False)   # 先不烘——量完再烘

g = lq.garments[0]
new = lq.S[g.name]['new']
D = lq.S[g.name]['M1']
V, h, q = D['V'], D['h'], D['q']

# ---- 三判据（P2 闸） ----
rep = {'disp': res[g.name]}

# ① 穿模/空鼓：new 到 DST 身体的带号距离 vs h·s（设计净距迁移后）
bmD = lq.BVH_dst; Md = lq.Md; Mdi = lq.Mdi
dnew = np.empty(len(new))
for i, p in enumerate(new):
    pl = Mdi @ Vector(p)
    loc, _n, _ix, dist = bmD.find_nearest(pl)
    if loc is None:
        dnew[i] = np.nan
        continue
    up = Vector((0, 1, 0))
    cnt, ro = 0, pl.copy()
    for _ in range(16):
        hit = bmD.ray_cast(ro, up)
        if hit[0] is None:
            break
        cnt += 1
        ro = hit[0] + up * 1e-6
    dnew[i] = -dist if (cnt % 2) else dist

# 空鼓口径（B4）：dnew vs h·s 偏离 >3mm（设计净距对照）
sAt_avg = 1.083  # 手套全在腕/手区，S_BONES≈1.06-1.07，近似
h_design = h * sAt_avg
dev = (dnew - h_design) * 1000
ok = ~np.isnan(dnew) & ~np.isnan(h)
konggu = int(((dev > 3) & ok).sum())
chuanmo = int(((dnew < -0.001) & ok).sum())
rep['audit'] = dict(
    n_ok=int(ok.sum()),
    dnew_p10_p50_p90=[round(v * 1000, 1) for v in np.nanpercentile(dnew, [10, 50, 90])],
    h_design_p50=round(float(np.nanmedian(h_design)) * 1000, 2),
    dev_p10_p50_p90=[round(v, 1) for v in np.nanpercentile(dev[ok], [10, 50, 90])],
    konggu_gt3mm=konggu, konggu_pct=round(konggu / max(ok.sum(), 1) * 100, 1),
    chuanmo_lt1mm=chuanmo, chuanmo_pct=round(chuanmo / max(ok.sum(), 1) * 100, 1),
)

# ② 平滑性（B3）：二面角 p99 对照（源 vs 场后）——用边长代理（快）：
#    场后边长/源边长 的 p99（应变代理；σ 全口径在主场景 kot_sigmaexam，此处工地版先量边）
me = g.data
e = np.empty(len(me.edges) * 2)
me.edges.foreach_get('vertices', e)
e = e.reshape(-1, 2).astype(np.int64)
L0 = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1)
L1 = np.linalg.norm(new[e[:, 0]] - new[e[:, 1]], axis=1)
r = np.abs(L1 / np.maximum(L0, 1e-9) - 1.0)
rep['edge_strain'] = dict(p50=round(float(np.percentile(r, 50)) * 100, 2),
                          p99=round(float(np.percentile(r, 99)) * 100, 2),
                          max=round(float(r.max()) * 100, 2))

# ③ rim 周长（版型）
edges_set = set()
for a, b in e:
    edges_set.add((min(a, b), max(a, b)))
cnt = {}
for a, b in edges_set:
    cnt[a] = cnt.get(a, 0) + 1
    cnt[b] = cnt.get(b, 0) + 1
rim = [v for v, c in cnt.items() if c == 1]
if rim:
    r0 = np.linalg.norm(V[rim[:-1]] - V[rim[1:]], axis=1).sum()
    r1 = np.linalg.norm(new[rim[:-1]] - new[rim[1:]], axis=1).sum()
    rep['rim'] = dict(n=len(rim), src_mm=round(r0 * 1000, 1), dst_mm=round(r1 * 1000, 1),
                      pct=round((r1 / r0 - 1) * 100, 1))

print(json.dumps(rep, ensure_ascii=False, indent=1))
json.dump(rep, open(BASE + r'\liquefy_p2_glove.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)

# ---- 烘焙（T3 直写 + backup） ----
bk = g.copy(); bk.data = g.data.copy(); bk.name = g.name + '_P2前备份'
bpy.context.scene.collection.objects.link(bk)
bk.hide_viewport = bk.hide_render = True
bk.data.use_fake_user = True
kl._bake(g, new)
bpy.context.view_layer.update()
print('[P2] 已烘进网格；备份件 %s' % bk.name)
print('[P2] 判定: 空鼓 %s%% (闸≤5) / 穿模 %s%% / 边应变 p99 %s%% (闸≤5)' %
      (rep['audit']['konggu_pct'], rep['audit']['chuanmo_pct'], rep['edge_strain']['p99']))
sys.stdout.flush()
bpy.ops.wm.quit_blender()
