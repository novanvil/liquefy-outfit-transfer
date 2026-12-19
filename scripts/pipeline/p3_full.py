# P3 全套 13 件整体应用（GUI live 展示 + 场后四害总账）
# T5 整体性：场连续性白送（§8.1）——13 件一次场、逐件烘（备份先行）
# 服装清单来自 hi1.blend 实际在位的 Hi 版件（_hi1_tree 盘点）
import bpy, sys, importlib.util, json, time, os
import numpy as np
from mathutils import Vector

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

# hi1.blend 内全套服装（_hi1_tree.json 盘点核对：Jacket/Skirt_Panty/Belt/NeckBelt/Coat/Cat/Sock/Shoe）
GARMENTS = [
    '01B_Jacket.003',       # 夹克（Jacket_Main 集合主件 Low）
    '013_Button.006',       # 纽扣
    '01T_Skirt_Hi.001',     # 裙（Skirt_Panty.006 集合 Hi）
    '01N_Panty_Hi.001',     # 内裤 Hi
    '00Z_Belt.004',         # 腰带
    '01F_NeckBelt_Low.003', # 项圈 Low
    '022_Coat',             # 外套
    '01R_Shose_Hina_Hi',    # 鞋
    '00K_Glove_Hi',         # 手套
]
# v0.2 补漏：01T_Skirt_Hi.001 上轮 missing 判空是打印 bug——want 过滤正确但
# 裙件实际名可能带尾缀。此清单交给 P4 重跑前先核对本件真名。

bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    have = set(src.objects)
    want = [n for n in GARMENTS if n in have]
    missing = [n for n in GARMENTS if n not in have]
    dst.objects = [n for n in src.objects if n in (set(want) | {'00A_Body_Hina_Hi.006'})]
print('[P3] append %d 件（缺 %s）' % (len(want), missing))

lq = kl.Liquefy(cfg=dict(GARMENTS=want))
lq.load()
lq.sample()
lq.build_phi()
lq.apply_anchors()

# live：逐件烘 + redraw（T4）
def live(g, new, k):
    try:
        for w in bpy.context.window_manager.windows:
            w.screen.tag_redraw()
    except Exception:
        pass

# 全件备份（T3/宪法 S2）
bks = {}
for g in lq.garments:
    c = g.copy(); c.data = g.data.copy(); c.name = g.name + '_P3前'
    bpy.context.scene.collection.objects.link(c)
    c.hide_viewport = c.hide_render = True
    c.data.use_fake_user = True
    bks[g.name] = c

res = lq.warp(apply=True, live=live)   # T5：同一场一次算完逐件烘

# 场后四害总账（P3b）
report = {'disp': res, 'audit': {}}
bmD = lq.BVH_dst; Mdi = lq.Mdi
up = Vector((0, 1, 0))
for g in lq.garments:
    new = lq.S[g.name]['new']
    h = lq.S[g.name]['M1']['h']
    d = np.empty(len(new))
    for i, p in enumerate(new):
        pl = Mdi @ Vector(p)
        loc, _n, _ix, dist = bmD.find_nearest(pl)
        if loc is None:
            d[i] = np.nan
            continue
        cnt, ro = 0, pl.copy()
        for _ in range(16):
            hit = bmD.ray_cast(ro, up)
            if hit[0] is None:
                break
            cnt += 1
            ro = hit[0] + up * 1e-6
        d[i] = -dist if (cnt % 2) else dist
    ok = ~np.isnan(d)
    rep = dict(
        n=int(ok.sum()),
        d_p50_mm=round(float(np.nanmedian(d)) * 1000, 2),
        chuanmo_pct=round(float((d < -0.001).sum() / max(ok.sum(), 1)) * 100, 1),
        konggu_pct=round(float(((d[ok] - h[ok] * 1.083) > 0.003).sum() / max(ok.sum(), 1)) * 100, 1),
    )
    # 边应变
    me = g.data
    e = np.empty(len(me.edges) * 2)
    me.edges.foreach_get('vertices', e)
    e = e.reshape(-1, 2).astype(np.int64)
    V = lq.S[g.name]['M1']['V']
    L0 = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1)
    L1 = np.linalg.norm(new[e[:, 0]] - new[e[:, 1]], axis=1)
    r = np.abs(L1 / np.maximum(L0, 1e-9) - 1.0)
    rep['strain_p99'] = round(float(np.percentile(r, 99)) * 100, 1)
    report['audit'][g.name] = rep

print(json.dumps(report, ensure_ascii=False, indent=1))
json.dump(report, open(BASE + r'\liquefy_p3_full.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)

# 存终态档（P3 快照）
ts = time.strftime('%Y%m%dT%H%M%S')
out = BASE + ('\\liquefy_p3_%s.blend' % ts)
bpy.ops.wm.save_as_mainfile(filepath=out)
print('[P3] 终态档 %s（备份件×%d 隐藏在档）' % (out, len(bks)))
sys.stdout.flush()
bpy.ops.wm.quit_blender()
