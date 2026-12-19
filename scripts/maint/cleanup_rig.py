# 清理：删除 71 台账（B0 九件+B1 装饰+发件+翼尾等已收口件）以外的
# 骨骼/刚体/控制器/修改器相关对象——只删辅助类，不删网格服装件
# 范围（只删这四类）：
#   1) ARMATURE 骨架对象（除 Aris_Armature/DST 主骨架外全部）
#   2) EMPTY（控制器/親/支え类）
#   3) RigidBodyWorld/RigidBodyConstraints 集合内对象
#   4) 无网格的 helper（NurbsPath 等）
# 不删：全部网格件（含配色实例/壁件——下一轮再清）、相机灯、Aris 主骨架
import os
import bpy, sys, json

BASE = os.environ.get('LBT_DATA', '')
import glob
fin = sorted(glob.glob(BASE + r'\hina_on_aris_FULL_*.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=fin)

KEEP_ARMS = {'Aris_Armature'}          # 目标素体主骨架保留
KEEP_ARMS_WILD = tuple(n for n in ('Armature.081', 'Armature.078') if bpy.data.objects.get(n))  # Hina 源骨架（服装还挂着，先留）

# 统计
arms_all = [o for o in bpy.data.objects if o.type == 'ARMATURE']
empties = [o for o in bpy.data.objects if o.type == 'EMPTY']
nurbs = [o for o in bpy.data.objects if o.type in ('CURVE', 'SURFACE') or 'NurbsPath' in o.name]

# RigidBodyWorld 集合对象
rb_objs = []
for c in bpy.data.collections:
    if 'Rigid' in c.name:
        for o in c.objects:
            rb_objs.append((c.name, o.name, o.type))

print('== 清理前 ==')
print('ARMATURE: %d（保留 %s + %s）' % (len(arms_all), sorted(KEEP_ARMS), KEEP_ARMS_WILD))
print('EMPTY: %d' % len(empties))
print('RigidBody 集合对象: %d' % len(rb_objs))
print('CURVE/SURFACE: %d' % len(nurbs))

# 逐类预演（先列名单不删）
def list_del(objs, keep_pred, tag):
    victims = [o for o in objs if not keep_pred(o)]
    print('  [%s] 待删 %d / 共 %d' % (tag, len(victims), len(objs)))
    return victims

keep_arm = lambda o: o.name in KEEP_ARMS or o.name.startswith(KEEP_ARMS_WILD)
v1 = list_del(arms_all, keep_arm, 'ARMATURE')
v2 = list_del(empties, lambda o: False, 'EMPTY(全删)')
v3 = [o for _c, n, _t in rb_objs for o in bpy.data.objects if o.name == n]
v4 = list_del(nurbs, lambda o: False, 'NURBS/CURVE(全删)')

total = len(v1) + len(v2) + len(v3) + len(v4)
print('== 合计待删 %d ==' % total)

# 执行删除（含子级安全：先解绑子对象；对已删对象免疫——每步重查在场）
def safe_remove(names):
    n = 0
    for nm in names:
        o = bpy.data.objects.get(nm, None)
        if o is None:               # 已被级联删除
            continue
        try:
            for ch in list(o.children):
                if ch.name in bpy.data.objects:
                    mw = ch.matrix_world.copy()
                    ch.parent = None
                    ch.matrix_world = mw
            bpy.data.objects.remove(o, do_unlink=True)
            n += 1
        except Exception as e:
            print('  删失败 %s: %s' % (nm, e))
    return n

n1 = safe_remove([o.name for o in v1])
n2 = safe_remove([o.name for o in v2])
n3 = safe_remove([nm for _c, nm, _t in rb_objs])
n4 = safe_remove([o.name for o in v4])
print('== 已删：ARM %d / EMPTY %d / RB %d / NURBS %d ==' % (n1, n2, n3, n4))

# RigidBody 空集合移除
for c in list(bpy.data.collections):
    if 'Rigid' in c.name and len(c.objects) == 0 and len(c.children) == 0:
        try:
            bpy.data.collections.remove(c)
            print('  空集合移除 %s' % c.name)
        except Exception:
            pass

# 残留核查
left_arms = [o.name for o in bpy.data.objects if o.type == 'ARMATURE']
left_empty = len([o for o in bpy.data.objects if o.type == 'EMPTY'])
print('== 清理后 ==')
print('ARMATURE 残留: %s' % left_arms)
print('EMPTY 残留: %d' % left_empty)
print('场景对象总数: %d' % len(bpy.data.objects))
bpy.ops.wm.save_mainfile()
print('[已保存] %s' % bpy.data.filepath)
sys.stdout.flush()
