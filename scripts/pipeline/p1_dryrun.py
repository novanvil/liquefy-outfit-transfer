# P1 干跑：kot_liquefy 手套件位移统计（闸：p90 < 80mm，无 NaN 爆炸）
import os
import bpy, sys, importlib.util, json, io, contextlib

BASE = os.environ.get('LBT_DATA', '')
spec = importlib.util.spec_from_file_location('kl', BASE + r'\kot_liquefy.py')
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

lines, err = [], None
try:
    lq, res = kl.main(dry=True, cfg=dict(GARMENTS=['00K_Glove_Hi']))
    lines.append(json.dumps(res, ensure_ascii=False, indent=1))
except Exception as e:
    import traceback
    err = '%s: %s' % (type(e).__name__, e)
    lines.append(traceback.format_exc())

open(BASE + r'\liquefy_p1_dryrun.txt', 'w', encoding='utf-8').write(
    '\n'.join(lines) + ('\nerror: %s' % err if err else ''))
print('\n'.join(lines)[:2500])
print('error:', err)
sys.stdout.flush()
bpy.ops.wm.quit_blender()
