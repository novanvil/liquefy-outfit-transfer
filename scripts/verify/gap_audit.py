# PMX 工程 71 部件 vs Blend 工程（hi1/aris 等）对账：找齐缺件
# PMX 台账：data/_scratch/hina_pmx_pieces.json（71 材质块，已验证与主场景 71 编号件 100% 对上）
# Blend 侧：工地 6 份 Blend 的全部网格件名（多实例取主）
import bpy, sys, json, glob, os

BASE = os.environ.get('LBT_DATA', '')
SITE = os.environ.get('LBT_SITE', '')
OUT = BASE + r'\pmx_blend_gap.json'

# 1) PMX 71 部件清单
pmx = json.load(open(os.environ.get('LBT_WORKSPACE', '') + '\\data\\_scratch\\hina_pmx_pieces.json',
                     encoding='utf-8'))
pmx_names = [r['name'] for r in pmx]
print('[PMX] %d 部件' % len(pmx_names))

# 2) 各 Blend 的网格件统计
blends = {
    'hi1': BASE + r'\hi1.blend',
    'aris': BASE + r'\aris.blend',
    'hina1mk2': SITE + r'\Hina_Blend1_Mark2_1.0\Hina_Blend1_Mark2_1.0\Hina_Blend1_Mark2_1.0.blend',
    'hina2mk2': SITE + r'\Hina_Blend2_3_Mark2_1.0\Hina_Blend2_3_Mark2_1.0\Hina_Blend2_Mark2_1.0.blend',
    'hina3mk2': SITE + r'\Hina_Blend2_3_Mark2_1.0\Hina_Blend2_3_Mark2_1.0\Hina_Blend3_Mark2_1.0.blend',
    'hina1hi': SITE + r'\Hina_Blend1_Hi\Hina_Blend1_Hi\Hina_Blend1_Hi_1.0.blend',
    'hina2hi': SITE + r'\Hina_Blend2_Hi\Hina_Blend2_Hi\Hina_Blend2_Hi_1.0.blend',
}
all_meshes = {}   # name -> [blend keys]
for key, p in blends.items():
    bpy.ops.wm.open_mainfile(filepath=p)
    for o in bpy.data.objects:
        if o.type == 'MESH' and len(o.data.vertices) > 0:
            nm = o.name.split('.')[0] if o.name[:3].isdigit() else o.name
            all_meshes.setdefault(nm, []).append(key)
print('[Blend] 唯一名 %d（六档合计）' % len(all_meshes))

# 3) 对账：PMX 名（日文部件名）↔ Blend 件名匹配
# PMX 名如 'ジャケット_紺'；Blend 编号件名如 '01B_Jacket.003'（集名 Jacket_Main）
# 策略：a) 编号前缀直接对（PMX idx 与 Blend 编号件）；b) 日文罗马字/英文粗配
def norm(s):
    return s.replace('_', '').replace(' ', '').lower()

# hi1 编号件全列（数字前缀件）
bpy.ops.wm.open_mainfile(filepath=BASE + r'\hi1.blend')
num_objs = {}
for o in bpy.data.objects:
    if o.type == 'MESH' and o.name[:1].isdigit() and len(o.data.vertices) > 0:
        num_objs.setdefault(o.name[:3], []).append(o.name)
print('[hi1] 编号前缀件 %d 组' % len(num_objs))

# PMX idx → 件名
report = {'matched': {}, 'missing': [], 'pmx_total': len(pmx_names)}
for i, r in enumerate(pmx):
    idx = '%03d' % r['idx']
    pname = r['name']
    if idx in num_objs:
        report['matched'][idx] = dict(pmx=pname, blend=num_objs[idx])
    else:
        report['missing'].append(dict(idx=idx, pmx=pname, tris=r['tris']))
print('[对账] 编号直配 %d / 缺 %d' % (len(report['matched']), len(report['missing'])))
for m in report['missing']:
    print('  缺 %s %s (tris=%d)' % (m['idx'], m['pmx'], m['tris']))

json.dump(report, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('-> %s' % OUT)
sys.stdout.flush()
bpy.ops.wm_quit_blender()
