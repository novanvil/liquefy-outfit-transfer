import bpy, os
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_liquefy.blend")
hina_c = bpy.data.collections.get("Hina_Bunny_迁移")
print("=== 31 件 parent / matrix_parent_inverse 状态 ===")
need_fix = 0
for o in sorted(hina_c.objects, key=lambda x: x.name):
    if o.type != "MESH": continue
    par = o.parent.name if o.parent else None
    pi = o.matrix_parent_inverse
    # 判断 parent_inverse 是否 identity
    from mathutils import Matrix
    ident = all(abs(pi[i][j] - (1.0 if i==j else 0.0)) < 1e-6 for i in range(4) for j in range(4))
    flag = ""
    if par: 
        flag = "← 有父级" + ("（inverse=单位阵）" if ident else "（inverse≠单位阵=位置被抵消）")
        need_fix += 1
    print("  %-30s parent=%-20s %s" % (o.name, par, flag))
print("需修复（有 parent）: %d / 31" % need_fix)