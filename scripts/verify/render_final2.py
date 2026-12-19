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
sc.render.resolution_x, sc.render.resolution_y = 900, 1400
sc.render.image_settings.file_format = "PNG"
for o in bpy.data.objects:
    if o.type != "MESH": continue
    for s in o.material_slots:
        m = s.material
        if m: m.diffuse_color[3] = 0.0 if "White" in m.name else 1.0

BLACK = ["00P_Bunny_Collar_Low.002","00R_Bunny_NeckRibbon1_Low.002",
         "01B_Bunny_Sleeve_Low.002","01D_Bunny_Sleeve_Button_Low.002",
         "01F_RevBunny_Glove_Hi","01J_RevBunny_Top_Hi","01N_RevBunny_Under_Hi",
         "00Z_BunnyBand.002","011_BunnyBand_Ear_Hi.001"]
BODY = "006_Body_Aris_Mark2"
HEAD = "000_Head_Aris.002"
keep = set(BLACK) | {BODY, HEAD}
for o in bpy.data.objects:
    if o.type == "MESH":
        o.hide_viewport = o.name not in keep
        o.hide_render = o.name not in keep

V = []
for n in BLACK + [BODY]:
    o = bpy.data.objects.get(n)
    if o is None: continue
    a = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", a)
    V.append(a.reshape(-1,3))
V = np.vstack(V)
lo, hi = V.min(axis=0), V.max(axis=0)
c = (lo+hi)/2
r = float(np.linalg.norm(hi-lo))/2

def shot(name, cdir, tgt, rad):
    cd = bpy.data.cameras.new(name); cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam); cd.lens = 60
    cam.location = Vector(tgt)+Vector(cdir).normalized()*rad*2.4
    cam.rotation_euler = (Vector(tgt)-cam.location).to_track_quat("-Z","Y").to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, name+".png")
    bpy.ops.render.render(write_still=True)
    print("[OK]", name, "frame z=[%.2f %.2f]" % (lo[2], hi[2]))

shot("final_black_front", (0.02,-1.0,0.02), tuple(c), r*1.08)
shot("final_black_side",  (1.0,-0.05,0.02), tuple(c), r*1.08)
shot("final_black_head",  (0.25,-1.0,0.05), (0, -0.04, 1.44), 0.42)