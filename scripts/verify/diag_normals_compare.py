import bpy, os
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
def check(path, label, names):
    bpy.ops.wm.open_mainfile(filepath=path)
    for h in list(bpy.app.handlers.load_post):
        try: bpy.app.handlers.load_post.remove(h)
        except Exception: pass
    print("=== %s 法线朝向 ===" % label)
    for n in names:
        o = bpy.data.objects.get(n)
        if o is None: 
            print("  MISS", n); continue
        me = o.data
        V = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", V); V = V.reshape(-1,3)
        c = V.mean(axis=0)
        cnt = 0; tot = 0
        for p in me.polygons[:3000]:
            if np.dot(np.array(p.normal), np.array(p.center)-c) > 0: cnt += 1
            tot += 1
        ly = [("O" if np.dot(np.array(p.normal), np.array(p.center)-c) > 0 else "I") for p in me.polygons[:6]]
        print("  %-28s 朝外 %d/%d (%.1f%%) 前6面=%s 材质槽=%d" % (
            n, cnt, tot, cnt/tot*100, "".join(ly), len(o.material_slots)))
check(BASE + r"\hi1.blend", "Hina 原件",
      ["01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi","01F_RevBunny_Glove_Hi","017_BunnySuit_Hi"])
check(BASE + r"\g4_bunny_full.blend", "液化场产物",
      ["01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi","01F_RevBunny_Glove_Hi","017_BunnySuit_Hi"])