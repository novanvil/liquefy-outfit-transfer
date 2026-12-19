# P4 精修 — 场后残差收口（LIQUEFY.md P4）
# 分件策略（P3 四害账优先级）：
#   内裤/鞋/项圈/手套/夹克：kot_simfit 式活动集外推（h<0 点拉出 + 比作者更紧点回带）
#   裙（补跑）：01S_Skirt_Hi.001 场迁移（放量件，预期即终态）
#   纽扣/腰带/外套：不动（空鼓=设计挂置；外套已达标）
# 输入：P3 终态档 liquefy_p3_*.blend（场已烘）+ h 签名在场算时丢失——
#   重算（sample 同帧可复现）
import bpy, sys, importlib.util, json, time, glob, os
import numpy as np
from mathutils import Vector

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

# ---- 1) 裙件场迁移（P3 漏件补跑）----
bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n in ('01S_Skirt_Hi.001', '00A_Body_Hina_Hi.006')]
lq = kl.Liquefy(cfg=dict(GARMENTS=['01S_Skirt_Hi.001']))
lq.load(); lq.sample(); lq.build_phi(); lq.apply_anchors()
skirt_res = lq.warp(apply=False)
g_skirt = lq.garments[0]
new_skirt = lq.S['01S_Skirt_Hi.001']['new']

# 裙四害账
bmD = lq.BVH_dst; Mdi = lq.Mdi
up = Vector((0, 1, 0))
h_sk = lq.S['01S_Skirt_Hi.001']['M1']['h']
d = np.empty(len(new_skirt))
for i, p in enumerate(new_skirt):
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
ok = ~np.isnan(d)
skirt_audit = dict(
    disp=skirt_res['01S_Skirt_Hi.001'],
    d_p50=round(float(np.nanmedian(d)) * 1000, 1),
    chuanmo_pct=round(float((d < -0.001).sum() / ok.sum()) * 100, 1))
print('[P4-裙] %s' % json.dumps(skirt_audit, ensure_ascii=False))

# ---- 2) P3 终态档上做活动集外推（穿模点拉出）----
p3 = sorted(glob.glob(BASE + r'\liquefy_p3_*.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=p3)
print('[P4] 载入 P3 终态 %s' % os.path.basename(p3))

# 重算场（同参数复现 h 签名——determinstic）
lq2 = kl.Liquefy(cfg=dict(GARMENTS=['01N_Panty_Hi.001', '01R_Shose_Hina_Hi',
                                    '01F_NeckBelt_Low.003', '00K_Glove_Hi',
                                    '01B_Jacket.003']))
lq2.load(); lq2.sample(); lq2.build_phi(); lq2.apply_anchors()
lq2.warp(apply=False)   # 不再烘（P3 已烘）——只为拿场和签名

refine_report = {}
for g in lq2.garments:
    new = lq2.S[g.name]['new']      # 场输出（=当前网格态）
    h = lq2.S[g.name]['M1']['h']
    bmD = lq2.BVH_dst; Mdi = lq2.Mdi
    # 带号距
    dd = np.empty(len(new))
    for i, p in enumerate(new):
        pl = Mdi @ Vector(p)
        loc, _n, _ix, dist = bmD.find_nearest(pl)
        if loc is None:
            dd[i] = np.nan; continue
        cnt, ro = 0, pl.copy()
        for _ in range(16):
            hit = bmD.ray_cast(ro, up)
            if hit[0] is None: break
            cnt += 1; ro = hit[0] + up * 1e-6
        dd[i] = -dist if (cnt % 2) else dist
    okm = ~np.isnan(dd)
    # 活动集：穿模点（d<−1mm）→ 沿目标面最近点方向拉到 +slack
    # 目标带 = max(h·1.083, slack)（空鼓+穿模同修：拉到设计净距）
    tgt_h = np.maximum(h * 1.083, 0.002)
    act = okm & (dd < tgt_h - 0.001)
    refined = new.copy()
    moved = 0
    for i in np.where(act)[0]:
        pl = Mdi @ Vector(new[i])
        loc, _n, _ix, _dist = bmD.find_nearest(pl)
        if loc is None:
            continue
        pw = lq2.Md @ loc
        dirv = pw - Vector(new[i])
        L = dirv.length
        if L < 1e-9:
            continue
        need = tgt_h[i] - dd[i]
        refined[i] = new[i] + np.array(dirv / L) * min(need, 0.006)  # 单轮 6mm 钳（硬壳护）
        moved += 1
    # 邻域平滑 3 轮（只平滑位移增量，防新尖锐）
    inc = refined - new
    me = g.data
    e = np.empty(len(me.edges) * 2)
    me.edges.foreach_get('vertices', e)
    e = e.reshape(-1, 2).astype(np.int64)
    deg = np.zeros(len(new))
    np.add.at(deg, e[:, 0], 1); np.add.at(deg, e[:, 1], 1)
    for _ in range(3):
        nb = np.zeros_like(inc)
        np.add.at(nb, e[:, 0], inc[e[:, 1]])
        np.add.at(nb, e[:, 1], inc[e[:, 0]])
        nb = nb / np.maximum(deg, 1)[:, None]
        m = deg > 0
        inc[m] = inc[m] + 0.5 * (nb[m] - inc[m])
    refined = new + inc
    # 烘（T3）+ 单件备份
    bk = g.copy(); bk.data = g.data.copy(); bk.name = g.name + '_P4前'
    if bk.name not in bpy.context.scene.objects:
        bpy.context.scene.collection.objects.link(bk)
    bk.hide_viewport = bk.hide_render = True
    bk.data.use_fake_user = True
    kl._bake(g, refined)
    # 复量
    d2 = np.empty(len(refined))
    for i, p in enumerate(refined):
        pl = Mdi @ Vector(p)
        loc, _n, _ix, dist = bmD.find_nearest(pl)
        if loc is None:
            d2[i] = np.nan; continue
        cnt, ro = 0, pl.copy()
        for _ in range(16):
            hit = bmD.ray_cast(ro, up)
            if hit[0] is None: break
            cnt += 1; ro = hit[0] + up * 1e-6
        d2[i] = -dist if (cnt % 2) else dist
    ok2 = ~np.isnan(d2)
    refine_report[g.name] = dict(
        act=int(act.sum()),
        chuanmo_before=round(float((dd[okm] < -0.001).mean()) * 100, 1),
        chuanmo_after=round(float((d2[ok2] < -0.001).mean()) * 100, 1),
        d_p50_before=round(float(np.nanmedian(dd)) * 1000, 2),
        d_p50_after=round(float(np.nanmedian(d2)) * 1000, 2))
    print('[P4] %-18s act=%5d 穿模 %s→%s%%  d50 %s→%s' %
          (g.name, act.sum(), refine_report[g.name]['chuanmo_before'],
           refine_report[g.name]['chuanmo_after'],
           refine_report[g.name]['d_p50_before'], refine_report[g.name]['d_p50_after']))

out = dict(skirt=skirt_audit, refine=refine_report)
json.dump(out, open(BASE + r'\liquefy_p4.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
ts = time.strftime('%Y%m%dT%H%M%S')
bpy.ops.wm.save_as_mainfile(filepath=BASE + ('\\liquefy_p4_%s.blend' % ts))
print('[P4] 终态档已存')
sys.stdout.flush()
bpy.ops.wm_quit_blender()
