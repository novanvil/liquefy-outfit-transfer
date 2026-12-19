import bpy, os, math
from mathutils import Vector
BASE = os.environ.get('LBT_DATA', '')
OUT = os.environ.get('LBT_REPO', '') + '\\docs\\reports\\img'
bpy.ops.wm.open_mainfile(filepath=BASE + r"\w3_v5_hiprecision.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "TEXTURE"
sc.render.resolution_x, sc.render.resolution_y = 900, 1200
sc.render.image_settings.file_format = "PNG"
KEEP_P = ("01B_Jacket", "013_Button", "01S_Skirt", "01N_Panty", "00Z_Belt", "01F_NeckBelt", "022_Coat", "01R_Shose", "00K_Glove")
def keep(nm):
    if nm == "006_Body_Aris_Mark2": return True
    return any(nm == p or nm.startswith(p + ".") for p in KEEP_P)
for o in bpy.data.objects:
    if o.type in ("MESH", "ARMATURE", "EMPTY", "CAMERA", "LIGHT"):
        o.hide_viewport = not keep(o.name) if o.type == "MESH" else True
target = Vector((0, 0, 0.85))
for az, nm in ((0, "v7_final_az000"), (90, "v7_final_az090"), (180, "v7_final_az180"), (270, "v7_final_az270")):
    cd = bpy.data.cameras.new(nm); cam = bpy.data.objects.new(nm, cd)
    sc.collection.objects.link(cam); cd.lens = 60
    r = 2.6
    cam.location = target + Vector((r*math.sin(math.radians(az)), -r*math.cos(math.radians(az)), 0.35))
    d = target - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, nm + ".png")
    bpy.ops.render.render(write_still=True)
    print("[OK]", nm)