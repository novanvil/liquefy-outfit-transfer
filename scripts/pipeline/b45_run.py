# GAP70 B4/B5 执行 — 360 族 / 808 对象一轮场迁移（B4 翼尾光环+头部装饰+B5 内着+清尾）
# 分三波防超时（360 族预计 ~600s 总量）
import bpy, sys, importlib.util, json, time, os
import numpy as np

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

man = json.load(open(BASE + r'\b45_manifest.json', encoding='utf-8'))
snapshot = man['snapshot']
WAVE = int(sys.argv[sys.argv.index('--wave') + 1]) if '--wave' in sys.argv else 1
third = (len(snapshot) + 2) // 3
waves = [snapshot[:third], snapshot[third:2 * third], snapshot[2 * third:]]
wave_names = waves[WAVE - 1]
wave_bases = sorted(set(n.split('.')[0] for n in wave_names))
print('[B45] wave %d: 对象 %d / 族 %d' % (WAVE, len(wave_names), len(wave_bases)))

bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    dst.objects = wave_names
    wave_names = list(wave_names)      # 变异防护（B1 教训）
linked = 0
in_scene = set(bpy.context.scene.objects.keys())
for n in wave_names:
    if n in in_scene:
        continue
    o = bpy.data.objects.get(n, None)
    if o is not None:
        bpy.context.scene.collection.objects.link(o)
        linked += 1
print('[B45] append %d（link %d）' % (len(wave_names), linked))

garment_full = sorted(set(
    o.name for o in bpy.data.objects
    if o.type == 'MESH' and any(o.name == b or o.name.startswith(b + '.') for b in wave_bases)))
print('[B45] GARMENTS=%d' % len(garment_full))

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

t0 = time.time()
res = lq.warp(apply=True, live=live)
el = time.time() - t0

bks = 0
for g in lq.garments:
    c = g.copy(); c.data = g.data.copy(); c.name = g.name + '_B45前'
    if c.name not in bpy.context.scene.objects:
        bpy.context.scene.collection.objects.link(c)
    c.hide_viewport = c.hide_render = True
    c.data.use_fake_user = True
    bks += 1

stat = dict(wave=WAVE, objs=len(wave_names), fams=len(wave_bases), elapsed=round(el, 1),
            p50s=[round(r['p50'], 1) for r in res.values()],
            maxs=[round(r['max'], 1) for r in res.values()])
# v0.2 修正：save 先行（上一轮 json 写完在 save 前被超时截断，blend 全丢）
ts = time.strftime('%Y%m%dT%H%M%S')
out = BASE + ('\\gap70_B45_w%d_%s.blend' % (WAVE, ts))
bpy.ops.wm.save_as_mainfile(filepath=out)
print('[B45] wave%d 存档 %s' % (WAVE, os.path.basename(out)))
json.dump(stat, open(BASE + ('\\gap70_B45_w%d.json' % WAVE), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('[B45] wave%d 完成 %.1fs：p50 %s-%s / max %s' %
      (WAVE, el, min(stat['p50s']), max(stat['p50s']), max(stat['maxs'])))
sys.stdout.flush()
import atexit
os._exit(0)   # 直退（绕 quit 的注册表噪声）
