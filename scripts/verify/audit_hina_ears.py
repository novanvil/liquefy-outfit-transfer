import bpy, os
BASE = os.environ.get('LBT_DATA', '')
LOG = os.environ.get('LBT_REPO', '') + '\\manifests\\hina_ears_audit.txt'
out = []
def W(*a): out.append(" ".join(str(x) for x in a))

bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass

W("========== Hina 工程全部耳相关 MESH ==========")
KEY = ("耳", "Ear", "ear", "BunnyBand", "バニー")
rows = []
for o in bpy.data.objects:
    if o.type != "MESH":
        continue
    if not any(k in o.name for k in KEY):
        continue
    v = len(o.data.vertices)
    tris = sum(max(0, len(p.vertices)-2) for p in o.data.polygons)
    colls = [c.name for c in o.users_collection]
    # 判定刚体：在 RigidBodyWorld / Physics 集合，或 v<=40
    is_rb = any(("Rigid" in c) or ("Physics" in c) or ("物理" in c) for c in colls) or v <= 40
    rows.append((o.name, v, tris, is_rb, colls))
rows.sort(key=lambda r: -r[1])
for nm, v, tris, is_rb, colls in rows:
    W("  %-34s v=%-6d tri=%-6d %s  colls=%s" % (nm, v, tris, "【刚体】" if is_rb else "【真网格】", colls[:3]))

W("")
W("========== 分组：真网格耳 / 刚体耳 ==========")
mesh_ears = [r for r in rows if not r[3]]
rb_ears = [r for r in rows if r[3]]
W("真网格耳 %d 件:" % len(mesh_ears))
for nm, v, tris, _, colls in mesh_ears:
    W("    %-34s v=%-6d tri=%-6d" % (nm, v, tris))
W("刚体代理 %d 件:" % len(rb_ears))
for nm, v, tris, _, colls in rb_ears:
    W("    %-34s v=%-6d (刚体盒)" % (nm, v))

# 详细：真网格耳的 bbox / 材质 / 位置
W("")
W("========== 真网格耳 详情 ==========")
import numpy as np
for nm, v, tris, _, colls in mesh_ears:
    o = bpy.data.objects.get(nm)
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    mats = [s.material.name[:24] if s.material else "None" for s in o.material_slots]
    alphas = []
    for s in o.material_slots:
        if s.material: alphas.append(round(float(s.material.diffuse_color[3]), 2))
    sk = o.data.shape_keys
    W("  -- %s --" % nm)
    W("     v=%d tri=%d  bbox=[%.4f %.4f %.4f]  z=[%.3f %.3f]" % (
        v, tris,
        V[:,0].max()-V[:,0].min(), V[:,1].max()-V[:,1].min(), V[:,2].max()-V[:,2].min(),
        V[:,2].min(), V[:,2].max()))
    W("     材质=%s alpha=%s 形态键=%s" % (mats[:3], alphas[:3],
        [k.name for k in sk.key_blocks] if sk else "无"))
    W("     colls=%s" % colls)

open(LOG, "w", encoding="utf-8").write("\n".join(out))
print("\n".join(out))