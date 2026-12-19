import bpy, os
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
def rig_info(path, rig_name, label):
    bpy.ops.wm.open_mainfile(filepath=path)
    for h in list(bpy.app.handlers.load_post):
        try: bpy.app.handlers.load_post.remove(h)
        except Exception: pass
    rig = bpy.data.objects.get(rig_name)
    if rig is None:
        cands = [o for o in bpy.data.objects if o.type=="ARMATURE"]
        print("[%s] %s 缺失，候选=%s" % (label, rig_name, [c.name for c in cands[:5]]))
        return
    print("=== %s (%s, %d 骨) ===" % (label, rig_name, len(rig.data.bones)))
    BONES = ["上半身","上半身2","腕.L","腕.R","ひじ.L","ひじ.R","手首.L","手首.R","足.L","足.R","ひざ.L","ひざ.R"]
    for bn in BONES:
        b = rig.data.bones.get(bn)
        if b is None: continue
        hd = np.array(b.head_local); tl = np.array(b.tail_local)
        d = tl - hd
        # 手臂骨的俯仰角（相对水平面）
        ang = np.degrees(np.arctan2(d[2], abs(d[0])+1e-9)) if abs(d[0])>1e-6 else 0
        print("  %-10s head=[%7.4f %7.4f %7.4f] tail=[%7.4f %7.4f %7.4f] 长=%.4f 俯仰=%.1f°" % (
            bn, hd[0],hd[1],hd[2], tl[0],tl[1],tl[2], np.linalg.norm(d), ang))
rig_info(BASE + r"\hi1.blend", "Armature.081", "Hina 源")
rig_info(BASE + r"\aris.blend", "Armature.022", "Aris 目标")