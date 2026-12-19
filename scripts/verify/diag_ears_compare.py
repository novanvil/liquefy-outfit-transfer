import bpy, os
import numpy as np
BASE = os.environ.get('LBT_DATA', '')

# 1) Hina 原件真网格耳
bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
EARS = ["011_BunnyBand_Ear_Hi.001","012_BunnyBand_Ear_Hi.003","00Z_BunnyBand.002","010_BunnyBand.003"]
print("=== Hina 原件（hi1.blend）真网格耳 ===")
orig = {}
for n in EARS:
    o = bpy.data.objects.get(n)
    if o is None: print(" MISS", n); continue
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    orig[n] = V.copy()
    print("  %-30s v=%-5d z=[%.3f %.3f] 高=%.4fm  bbox=[%.4f %.4f %.4f]" % (
        n, len(V), V[:,2].min(), V[:,2].max(), V[:,2].max()-V[:,2].min(),
        V[:,0].max()-V[:,0].min(), V[:,1].max()-V[:,1].min(), V[:,2].max()-V[:,2].min()))

# 2) 液化场迁移后
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_full.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
print("=== 液化场迁移后（g4_bunny_full.blend）===")
for n in EARS:
    o = bpy.data.objects.get(n)
    if o is None: print(" MISS", n); continue
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    O = orig.get(n)
    ratio = (V[:,2].max()-V[:,2].min())/(O[:,2].max()-O[:,2].min()) if O is not None and (O[:,2].max()-O[:,2].min())>1e-9 else 0
    disp = np.linalg.norm(V - O, axis=1).mean() if O is not None else 0
    print("  %-30s v=%-5d z=[%.3f %.3f] 高=%.4fm 高比=%.3f 均位移=%.0fmm" % (
        n, len(V), V[:,2].min(), V[:,2].max(), V[:,2].max()-V[:,2].min(), ratio, disp*1000))

# 3) 刚体耳的实际角色（检查是否有约束/驱动指向）
bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
print("=== 刚体耳是否驱动真网格耳（查约束/驱动/顶点组）===")
for n in ["01D_バニー耳親.010","01E_バニー耳1.L.010"]:
    o = bpy.data.objects.get(n)
    if o is None: continue
    rb = o.rigid_body if hasattr(o, "rigid_body") else None
    print("  %s: rigid_body=%s 类型=%s" % (n, rb is not None, rb.type if rb else "无"))
# 真网格耳有没有 rig / 顶点组
for n in EARS[:2]:
    o = bpy.data.objects.get(n)
    if o is None: continue
    print("  %s: parent=%s 修改器=%s 顶点组=%d" % (
        n, o.parent.name if o.parent else None,
        [(m.type, m.name) for m in o.modifiers],
        len(o.vertex_groups)))