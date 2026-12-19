import bpy, os
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
# 原件对照：Hina 黑兔上下装有几层材质
bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
print("=== Hina 原件材质层结构 ===")
for n in ["01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi"]:
    o = bpy.data.objects.get(n)
    if o is None: continue
    me = o.data
    print("  %s: 材质槽 %d, 面 %d" % (n, len(o.material_slots), len(me.polygons)))
    for i, s in enumerate(o.material_slots):
        m = s.material
        nf = sum(1 for p in me.polygons if p.material_index == i)
        print("     槽%d: %-26s alpha=%.2f  面数=%d" % (i, m.name if m else "None",
            float(m.diffuse_color[3]) if m else 0, nf))
# 检查面法线方向（内外）
print("=== 法线朝向抽样 ===")
for n in ["01J_RevBunny_Top_Hi"]:
    o = bpy.data.objects.get(n)
    me = o.data
    V = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    c = V.mean(axis=0)
    out_cnt = 0; tot = 0
    for p in me.polygons[:2000]:
        nrm = np.array(p.normal)
        pc = np.array(p.center)
        if np.dot(nrm, pc - c) > 0: out_cnt += 1
        tot += 1
    print("  %s: 朝外 %d/%d (%.1f%%)" % (n, out_cnt, tot, out_cnt/tot*100))