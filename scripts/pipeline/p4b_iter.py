# P4 二遍 — K 轮循环外推（内裤/鞋/手套/裙 四重件）+ 全套终量
# 每轮：活动集（穿模/过紧）→ 沿 BVH 面最近点拉到设计净距带（6mm 钳）→ 增量平滑 3 轮
# K=6 轮；每轮复量穿模；恶化即 safeguard 停（继承 kot_simfit 纪律）
import bpy, sys, importlib.util, json, time, glob, os
import numpy as np
from mathutils import Vector

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

p4 = sorted(glob.glob(BASE + r'\liquefy_p4_*.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=p4)
print('[P4b] 载入 %s' % os.path.basename(p4))

ITEMS = ['01N_Panty_Hi.001', '01R_Shose_Hina_Hi', '00K_Glove_Hi']
lq = kl.Liquefy(cfg=dict(GARMENTS=ITEMS))
lq.load(); lq.sample(); lq.build_phi(); lq.apply_anchors()
lq.warp(apply=False)

up = Vector((0, 1, 0))
bmD = lq.BVH_dst; Mdi = lq.Mdi; Md = lq.Md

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

report = {}
K = 6
for g in lq.garments:
    cur = lq.S[g.name]['new'].copy()   # 从 P4 一遍后状态续
    h = lq.S[g.name]['M1']['h']
    tgt = np.maximum(h * 1.083, 0.002)
    me = g.data
    e = np.empty(len(me.edges) * 2)
    me.edges.foreach_get('vertices', e)
    e = e.reshape(-1, 2).astype(np.int64)
    deg = np.zeros(len(cur))
    np.add.at(deg, e[:, 0], 1); np.add.at(deg, e[:, 1], 1)
    hist = []
    for k in range(K):
        d = signed_all(cur)
        okm = ~np.isnan(d)
        before = float((d[okm] < -0.001).mean()) * 100
        act = okm & (d < tgt - 0.001)
        if act.sum() == 0:
            hist.append((k + 1, before, 0)); break
        inc = np.zeros_like(cur)
        for i in np.where(act)[0]:
            pl = Mdi @ Vector(cur[i])
            loc, _n, _ix, _dist = bmD.find_nearest(pl)
            if loc is None: continue
            pw = Md @ loc
            dirv = pw - Vector(cur[i])
            L = dirv.length
            if L < 1e-9: continue
            need = tgt[i] - d[i]
            inc[i] = np.array(dirv / L) * min(max(need, 0), 0.006)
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
        if after > before + 1.0:   # safeguard：恶化>1% 回退停
            hist.append((k + 1, before, after)); break
        cur = cand
        hist.append((k + 1, before, after))
    # 烘
    bk = g.copy(); bk.data = g.data.copy(); bk.name = g.name + '_P4b前'
    if bk.name not in bpy.context.scene.objects:
        bpy.context.scene.collection.objects.link(bk)
    bk.hide_viewport = bk.hide_render = True
    bk.data.use_fake_user = True
    kl._bake(g, cur)
    dfin = signed_all(cur)
    okf = ~np.isnan(dfin)
    report[g.name] = dict(
        rounds=hist,
        chuanmo_final=round(float((dfin[okf] < -0.001).mean()) * 100, 1),
        d_p50=round(float(np.nanmedian(dfin)) * 1000, 2))
    print('[P4b] %-18s %s → 终 %s%% (d50 %s)' %
          (g.name, hist, report[g.name]['chuanmo_final'], report[g.name]['d_p50']))

json.dump(report, open(BASE + r'\liquefy_p4b.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
ts = time.strftime('%Y%m%dT%H%M%S')
bpy.ops.wm.save_as_mainfile(filepath=BASE + ('\\liquefy_p4b_%s.blend' % ts))
print('[P4b] 终态档已存')
sys.stdout.flush()
bpy.ops.wm_quit_blender()
