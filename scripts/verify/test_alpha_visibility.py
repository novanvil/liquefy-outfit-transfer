import bpy, os, math
import numpy as np
from mathutils import Vector
BASE = os.environ.get('LBT_DATA', '')
OUT = os.environ.get('LBT_REPO', '') + '\\docs\\reports\\img'

def render(name, objs, cam_dir=(0.15,-1.0,0.05)):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "TEXTURE"
    sc.render.resolution_x, sc.render.resolution_y = 800, 1100
    sc.render.image_settings.file_format = "PNG"
    for o in bpy.data.objects:
        if o.type == "MESH":
            vis = o.name in objs
            o.hide_viewport = not vis; o.hide_render = not vis
    V = []
    for n in objs:
        o = bpy.data.objects.get(n)
        if o is None: continue
        a = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", a)
        V.append(a.reshape(-1,3))
    V = np.vstack(V)
    c = (V.min(axis=0)+V.max(axis=0))/2
    r = float(np.linalg.norm(V.max(axis=0)-V.min(axis=0)))/2*1.15
    cd = bpy.data.cameras.new(name); cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam); cd.lens = 55
    d = Vector(cam_dir).normalized()
    cam.location = Vector(c)+d*r*2.4
    lk = Vector(c)-cam.location
    cam.rotation_euler = lk.to_track_quat("-Z","Y").to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, name+".png")
    bpy.ops.render.render(write_still=True)
    print("[OK]", name)

# ---- Hina 黑兔：alpha 提到 1.0 ----
bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
H = ["00A_Body_Hina_Hi.006","01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi","01F_RevBunny_Glove_Hi","00P_Bunny_Collar_Low.002"]
fixed = 0
for n in H[1:]:
    o = bpy.data.objects.get(n)
    if o is None: continue
    for s in o.material_slots:
        m = s.material
        if m and float(m.diffuse_color[3]) < 0.5:
            m.diffuse_color[3] = 1.0
            fixed += 1
print("[alpha fix] %d 材质" % fixed)
# 只看当前层（第一个材质层=黑兔版），隐藏 White 变体的面
for n in ["01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi","01F_RevBunny_Glove_Hi"]:
    o = bpy.data.objects.get(n)
    if o is None: continue
    # 把 White_ 变体的 alpha 保持 0
    for s in o.material_slots:
        m = s.material
        if m and "White" in m.name:
            m.diffuse_color[3] = 0.0
render("diff_hina_bunny_alpha_fixed", H)

# ---- Aris 黑兔：同样处理 ----
bpy.ops.wm.open_mainfile(filepath=BASE + r"\aris.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
A = ["006_Body_Aris_Mark2","01H_BunnySuit.002","01O_RevBunny_Top.002","01P_RevBunny_Under.002",
     "01N_RevBunny_Glove.002","015_Bunny_Collar_Low.001","01G_BunnyShose.002",
     "01E_BunnyBand.002","01F_BunnyBand_Ear_Hi.001","01L_Bunny_Sleeve_Low.001"]
fixed = 0
for n in A[1:]:
    o = bpy.data.objects.get(n)
    if o is None: continue
    for s in o.material_slots:
        m = s.material
        if m and float(m.diffuse_color[3]) < 0.5 and "White" not in m.name:
            m.diffuse_color[3] = 1.0
            fixed += 1
print("[alpha fix Aris] %d 材质" % fixed)
render("diff_aris_bunny_alpha_fixed", A)