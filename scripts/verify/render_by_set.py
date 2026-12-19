import bpy, os
import numpy as np
from mathutils import Vector
BASE = os.environ.get('LBT_DATA', '')
OUT = os.environ.get('LBT_REPO', '') + '\\docs\\reports\\img'
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_full.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "TEXTURE"
sc.render.resolution_x, sc.render.resolution_y = 800, 1150
sc.render.image_settings.file_format = "PNG"

BLACK = ["00P_Bunny_Collar_Low.002","00Q_Bunny_Collar_Low.003",
         "01B_Bunny_Sleeve_Low.002","01D_Bunny_Sleeve_Button_Low.002",
         "01F_RevBunny_Glove_Hi","01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi"]
WHITE = ["017_BunnySuit_Hi","013_BunnyShose_Hi","00Z_BunnyBand.002",
         "01E_Bunny_Sleeve_Button_Low.003","011_BunnyBand_Ear_Hi.001"]
BODY = "006_Body_Aris_Mark2"

def set_alpha(objs):
    for o in bpy.data.objects:
        if o.type != "MESH": continue
        for s in o.material_slots:
            m = s.material
            if m is None: continue
            if "White" in m.name:
                m.diffuse_color[3] = 0.0
            else:
                m.diffuse_color[3] = 1.0

def render(name, objs, cam_dir=(0.1,-1.0,0.05)):
    keep = set(objs) | {BODY}
    for o in bpy.data.objects:
        if o.type == "MESH":
            vis = o.name in keep
            o.hide_viewport = not vis; o.hide_render = not vis
    V = []
    for n in keep:
        o = bpy.data.objects.get(n)
        if o is None or o.type != "MESH": continue
        a = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", a)
        V.append(a.reshape(-1,3))
    V = np.vstack(V)
    c = (V.min(axis=0)+V.max(axis=0))/2
    r = float(np.linalg.norm(V.max(axis=0)-V.min(axis=0)))/2*1.12
    cd = bpy.data.cameras.new(name); cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam); cd.lens = 55
    cam.location = Vector(c)+Vector(cam_dir).normalized()*r*2.4
    cam.rotation_euler = (Vector(c)-cam.location).to_track_quat("-Z","Y").to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, name+".png")
    bpy.ops.render.render(write_still=True)
    print("[OK]", name)

set_alpha(None)
render("bunny_black_only", BLACK)
render("bunny_white_only", WHITE)