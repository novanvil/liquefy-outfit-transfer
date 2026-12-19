# GAP70 B3 执行：发系 156 族/464 对象场迁移（分两波：主干 80 + 其余，防超时）
# 名单预存修（B1b 欠账）：snapshot/bases 在载入 hi1 时冻结为纯字符串文件
import bpy, sys, importlib.util, json, time, os
import numpy as np
from mathutils import Vector

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

man = json.load(open(BASE + r'\b3_manifest.json', encoding='utf-8'))
snapshot = man['snapshot']
bases = man['bases']
print('[B3] 族 %d / 对象 %d' % (len(bases), len(snapshot)))

WAVE = int(sys.argv[sys.argv.index('--wave') + 1]) if '--wave' in sys.argv else 1
half = (len(snapshot) + 1) // 2
wave_names = snapshot[:half] if WAVE == 1 else snapshot[half:]
wave_bases = sorted(set(n.split('.')[0] for n in wave_names))
print('[B3] wave %d: 对象 %d / 族 %d' % (WAVE, len(wave_names), len(wave_bases)))

bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    # ★同 B1 修正：赋值前拍字符串快照（dst.objects 赋值会原地变异传入 list）
    dst.objects = wave_names
    wave_names = list(wave_names)          # 重新取一遍纯字符串（Blender 可能已变异原 list）
    snapshot = list(snapshot)              # 防御性：manifest json 每次重读，此处无害
linked = 0
in_scene = set(bpy.context.scene.objects.keys())
for n in wave_names:                      # 现在是纯字符串
    if n in in_scene:
        continue
    o = bpy.data.objects.get(n, None)
    if o is not None:
        bpy.context.scene.collection.objects.link(o)
        linked += 1
print('[B3] append %d（link %d）' % (len(wave_names), linked))

# 名单修：GARMENTS 用 append 后**实际在场全名**
garment_full = sorted(set(
    o.name for o in bpy.data.objects
    if o.type == 'MESH' and any(o.name == b or o.name.startswith(b + '.') for b in wave_bases)))
print('[B3] GARMENTS=%d' % len(garment_full))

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

bks = {}
for g in lq.garments:
    c = g.copy(); c.data = g.data.copy(); c.name = g.name + '_B3前'
    if c.name not in bpy.context.scene.objects:
        bpy.context.scene.collection.objects.link(c)
    c.hide_viewport = c.hide_render = True
    c.data.use_fake_user = True
    bks[g.name] = c.name

ts = time.strftime('%Y%m%dT%H%M%S')
out = BASE + ('\\gap70_B3_w%d_%s.blend' % (WAVE, ts))
bpy.ops.wm.save_as_mainfile(filepath=out)
stat = dict(wave=WAVE, objs=len(wave_names), fams=len(wave_bases),
            elapsed=round(el, 1),
            disp_p50=[round(r['p50'], 1) for r in res.values()],
            disp_max=[round(r['max'], 1) for r in res.values()])
json.dump(stat, open(BASE + ('\\gap70_B3_w%d.json' % WAVE), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('[B3] wave%d 完成 %.1fs：disp p50 范围 %s-%s mm / max %s' %
      (WAVE, el, min(stat['disp_p50']), max(stat['disp_p50']), max(stat['disp_max'])))
sys.stdout.flush()
bpy.ops.wm_quit_blender()
