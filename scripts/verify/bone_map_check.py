# 查两具身体的骨架对应关系（液化场=骨架驱动的前提）
# 两模型同厂（TararaTarako），骨命名 MMD 规范应一致——量：
#   1) 骨名交集（Hina 身体骨架 vs Aris 身体骨架）
#   2) 同名骨的 rest 位置差（head/tail）——这就是"每根骨的液化向量"
import os
import bpy, sys, json
import numpy as np

BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r'\aris.blend')
with bpy.data.libraries.load(BASE + r'\hi1.blend', link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n in ('00A_Body_Hina_Hi.006',)]
hb = bpy.data.objects.get('00A_Body_Hina_Hi.006')
ab = bpy.data.objects.get('006_Body_Aris_Mark2')

def rig_of(o):
    for m in o.modifiers:
        if m.type == 'ARMATURE' and m.object:
            return m.object
    return None

rh, ra = rig_of(hb), rig_of(ab)
print('Hina rig: %s (%d bones)' % (rh.name, len(rh.data.bones)))
print('Aris rig: %s (%d bones)' % (ra.name, len(ra.data.bones)))

nh = {b.name for b in rh.data.bones}
na = {b.name for b in ra.data.bones}
common = nh & na
print('同名骨: %d / Hina %d / Aris %d' % (len(common), len(nh), len(na)))

# 核心骨的 rest 位置差（世界系）
core = ['センター', '下半身', '上半身', '上半身1', '上半身2', '首', '頭',
        '肩.L', '腕.L', 'ひじ.L', '手首.L', '肩.R', '腕.R',
        '足.L', 'ひざ.L', '足首.L', '足.R', 'ひざ.R']
rows = []
for n in core:
    bh, ba_ = rh.data.bones.get(n), ra.data.bones.get(n)
    if not (bh and ba_):
        rows.append((n, 'MISSING'))
        continue
    wh = hb.matrix_world @ rh.matrix_world @ bh.head_local
    wa = ab.matrix_world @ ra.matrix_world @ ba_.head_local
    d = (wa - wh) * 100
    lenh = (bh.tail_local - bh.head_local).length * 100
    lena = (ba_.tail_local - ba_.head_local).length * 100
    rows.append((n, 'dx=%+.1f dy=%+.1f dz=%+.1f  len %.1f→%.1f (%+.0f%%)' %
                 (d.x, d.y, d.z, lenh, lena, (lena / lenh - 1) * 100)))
for n, s in rows:
    print('  %-10s %s' % (n, s))
sys.stdout.flush()
bpy.ops.wm_quit_blender()
