import bpy, os
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
TGT = ["01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi","01F_RevBunny_Glove_Hi","00P_Bunny_Collar_Low.002"]
print("=== Hina 黑兔 形态键/材质alpha/隐藏 ===")
for n in TGT:
    o = bpy.data.objects.get(n)
    if o is None: print(" MISS", n); continue
    me = o.data
    sk = me.shape_keys
    keys = [(k.name, round(k.value,3)) for k in sk.key_blocks] if sk else []
    alphas = []
    for s in o.material_slots:
        m = s.material
        if m: alphas.append((m.name[:20], round(float(m.diffuse_color[3]),2), getattr(m,"blend_method","?")))
    print("  %-28s keys=%s" % (n, keys[:6]))
    print("      alpha=%s  hide_vp=%s hide_render=%s" % (alphas[:3], o.hide_viewport, o.hide_render))
print()
print("=== Aris 黑兔 对照 ===")
bpy.ops.wm.open_mainfile(filepath=BASE + r"\aris.blend")
for n in ["01H_BunnySuit.002","01O_RevBunny_Top.002","01P_RevBunny_Under.002","01N_RevBunny_Glove.002"]:
    o = bpy.data.objects.get(n)
    if o is None: print(" MISS", n); continue
    me = o.data
    sk = me.shape_keys
    keys = [(k.name, round(k.value,3)) for k in sk.key_blocks] if sk else []
    alphas = []
    for s in o.material_slots:
        m = s.material
        if m: alphas.append((m.name[:20], round(float(m.diffuse_color[3]),2), getattr(m,"blend_method","?")))
    print("  %-28s keys=%s" % (n, keys[:6]))
    print("      alpha=%s  hide_vp=%s hide_render=%s" % (alphas[:3], o.hide_viewport, o.hide_render))