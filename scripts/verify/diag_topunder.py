import bpy, os, json
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_liquefy.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass

TARGETS = ["01J_RevBunny_Top_Hi","01K_RevBunny_Top_Hi.001","01L_RevBunny_Top_Low.002","01M_RevBunny_Top_Low.003",
           "01N_RevBunny_Under_Hi","01O_RevBunny_Under_Hi.001","01P_RevBunny_Under_Low.002","01Q_RevBunny_Under_Low.003"]
print("=== 8 件 Top/Under 状态 ===")
dg = bpy.context.evaluated_depsgraph_get()
for n in TARGETS:
    o = bpy.data.objects.get(n)
    if o is None:
        print("  %-30s MISSING" % n); continue
    me = o.data
    Vb = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", Vb); Vb = Vb.reshape(-1,3)
    # shape keys
    sk = me.shape_keys
    keys = [(k.name, round(k.value,2)) for k in sk.key_blocks] if sk else []
    nzkeys = [k for k in keys if abs(k[1]) > 1e-6]
    # modifiers
    mods = [(m.type, m.show_viewport) for m in o.modifiers]
    # evaluated
    oe = o.evaluated_get(dg)
    m2 = oe.to_mesh()
    Ve = np.empty(len(m2.vertices)*3); m2.vertices.foreach_get("co", Ve); Ve = Ve.reshape(-1,3)
    oe.to_mesh_clear()
    diff = float(np.abs(Vb - Ve).max()) if len(Vb)==len(Ve) else -1
    print("  %-30s v=%-6d 键=%d(非零%s) 修改器=%s base_ev_diff=%.4f" % (
        n, len(Vb), len(keys), nzkeys, mods, diff))
    print("       base 质心=[%7.3f %7.3f %7.3f] eval 质心=[%7.3f %7.3f %7.3f]" % (
        Vb[:,0].mean(), Vb[:,1].mean(), Vb[:,2].mean(),
        Ve[:,0].mean(), Ve[:,1].mean(), Ve[:,2].mean()))
    print("       hide_vp=%s hide_render=%s parent=%s" % (o.hide_viewport, o.hide_render, o.parent.name if o.parent else None))

# 对比：Hina 原始位置（hi1.blend）
bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
print("=== hi1 原件位置（对照）===")
for n in TARGETS:
    o = bpy.data.objects.get(n)
    if o is None: continue
    me = o.data
    V = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    print("  %-30s 质心=[%7.3f %7.3f %7.3f] z=[%.3f,%.3f]" % (
        n, V[:,0].mean(), V[:,1].mean(), V[:,2].mean(), V[:,2].min(), V[:,2].max()))