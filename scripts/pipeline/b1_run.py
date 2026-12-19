# GAP70 B1 真执行 — 修 garments=0：CONFIG.GARMENTS 必须是**在场全名**（带尾），非 base 名
# load() 里 `bpy.data.objects[n]` 按全名取——传 base 名取不到 → garments=0。
# 修法：CONFIG 在 main() 前按 append 结果动态改写。
import bpy, sys, importlib.util, json, time, os
import numpy as np

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

classes = json.load(open(BASE + r'\b1_classes.json', encoding='utf-8'))
B_ITEMS = classes['B'][:10]
print('[B1] B 类首批 %d 族' % len(B_ITEMS))

bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
want_names = []
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    for base in B_ITEMS:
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
print('[B1] append %d（link %d）' % (len(snapshot), linked))

# ★关键修正：GARMENTS 用**在场全名**（load() 里 bpy.data.objects[全名]）
garment_fullnames = sorted(set(n for n in snapshot if n in bpy.data.objects))
print('[B1] GARMENTS=%d: %s' % (len(garment_fullnames), garment_fullnames[:6]))

lq = kl.Liquefy(cfg=dict(
    GARMENTS=garment_fullnames,
    PHI_SMOOTH_ROUNDS=20, PHI_SMOOTH_LAMBDA=0.5,
    BONE_MIX_K=4, BONE_MIX_SIGMA=0.02), verbose=True)
lq.load(); lq.sample(); lq.build_phi(); lq.apply_anchors()

# live：逐件烘+redraw（T4）
def live(g, new, k):
    try:
        for w in bpy.context.window_manager.windows:
            w.screen.tag_redraw()
    except Exception:
        pass

res = lq.warp(apply=True, live=live)

bks = {}
for g in lq.garments:
    c = g.copy(); c.data = g.data.copy(); c.name = g.name + '_B1前'
    if c.name not in bpy.context.scene.objects:
        bpy.context.scene.collection.objects.link(c)
    c.hide_viewport = c.hide_render = True
    c.data.use_fake_user = True
    bks[g.name] = c.name
ts = time.strftime('%Y%m%dT%H%M%S')
out = BASE + ('\\gap70_B1_%s.blend' % ts)
bpy.ops.wm.save_as_mainfile(filepath=out)
report = dict(batch='B1', items=garment_fullnames, disp=res, backups=bks, archive=out)
json.dump(report, open(BASE + r'\gap70_B1_report.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('[B1] 终档 %s' % out)
print(json.dumps(res, ensure_ascii=False, indent=1)[:2400])
sys.stdout.flush()
bpy.ops.wm_quit_blender()
