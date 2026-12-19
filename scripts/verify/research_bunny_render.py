import bpy, os, math
import numpy as np
from mathutils import Vector
BASE = os.environ.get('LBT_DATA', '')
OUT = os.environ.get('LBT_REPO', '') + '\\docs\\reports\\img'

def setup_scene():
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "TEXTURE"
    sc.render.resolution_x, sc.render.resolution_y = 800, 1100
    sc.render.image_settings.file_format = "PNG"
    return sc

def render_obj(name, objs, cam_dir=(0.55,-1.0,0.15), margin=1.25, tag=""):
    sc = setup_scene()
    for o in bpy.data.objects:
        if o.type == "MESH":
            vis = o.name in objs
            o.hide_viewport = not vis
            o.hide_render = not vis
    V = []
    for n in objs:
        o = bpy.data.objects.get(n)
        if o is None: continue
        a = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", a)
        V.append(a.reshape(-1,3))
    if not V: 
        print("[SKIP]", name); return
    V = np.vstack(V)
    c = (V.min(axis=0) + V.max(axis=0)) / 2
    r = float(np.linalg.norm(V.max(axis=0) - V.min(axis=0))) / 2 * margin
    cd = bpy.data.cameras.new(name); cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam); cd.lens = 55
    d = Vector(cam_dir).normalized()
    cam.location = Vector(c) + d * r * 2.4
    look = Vector(c) - cam.location
    cam.rotation_euler = look.to_track_quat("-Z","Y").to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("[OK]", name)

# ---- Aris 黑兔 ----
bpy.ops.wm.open_mainfile(filepath=BASE + r"\aris.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
A_SET = ["006_Body_Aris_Mark2","01H_BunnySuit.002","01O_RevBunny_Top.002","01P_RevBunny_Under.002",
         "01N_RevBunny_Glove.002","01G_BunnyShose.002","015_Bunny_Collar_Low.001",
         "016_Bunny_NeckRibbon1_Low.001","018_Bunny_NeckRibbon2_Hi.002",
         "01L_Bunny_Sleeve_Low.001","01M_Bunny_Sleeve_Button_Low.001",
         "01E_BunnyBand.002","01F_BunnyBand_Ear_Hi.001"]
render_obj("diff_aris_bunny_front", A_SET, (0.15,-1.0,0.05), 1.15)
render_obj("diff_aris_bunny_side", A_SET, (1.0,-0.15,0.05), 1.15)

# ---- Hina 黑兔 ----
bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
H_SET = ["00A_Body_Hina_Hi.006","01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi",
         "01F_RevBunny_Glove_Hi","00P_Bunny_Collar_Low.002",
         "00R_Bunny_NeckRibbon1_Low.002","00V_Bunny_NeckRibbon2_Hi.002",
         "01B_Bunny_Sleeve_Low.002","01D_Bunny_Sleeve_Button_Low.002"]
render_obj("diff_hina_bunny_front", H_SET, (0.15,-1.0,0.05), 1.15)
render_obj("diff_hina_bunny_side", H_SET, (1.0,-0.15,0.05), 1.15)