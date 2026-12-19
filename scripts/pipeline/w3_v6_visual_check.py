import bpy, os, glob, math
from mathutils import Vector
BASE = os.environ.get('LBT_DATA', '')
OUT = os.environ.get('LBT_REPO', '') + '\\docs\\reports\\img'
bpy.ops.wm.open_mainfile(filepath=BASE + r"\w3_v6_refined.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"
sc.display.shading.color_type = "TEXTURE"
sc.render.resolution_x, sc.render.resolution_y = 900, 1200
sc.render.image_settings.file_format = "PNG"
target = Vector((0, 0, 0.85))
# 全身四方位
for az, nm in ((0, "v6_full_az000"), (90, "v6_full_az090"), (180, "v6_full_az180"), (270, "v6_full_az270")):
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
# 九件特写（对象中心对焦）
for nm_obj in ("01B_Jacket.007", "01S_Skirt_Hi.001", "01N_Panty_Hi.001", "00K_Glove_Hi",
               "022_Coat", "01R_Shose_Hina_Hi", "013_Button.006"):
    g = bpy.data.objects.get(nm_obj)
    if g is None: continue
    import numpy as np
    V = __import__("numpy").empty(len(g.data.vertices)*3)
    g.data.vertices.foreach_get("co", V)
    V = V.reshape(-1, 3)
    c = V.mean(axis=0)
    cd = bpy.data.cameras.new("cu_" + nm_obj.split(".")[0])
    cam = bpy.data.objects.new("cu_" + nm_obj.split(".")[0], cd)
    sc.collection.objects.link(cam); cd.lens = 85
    dirv = Vector((0.7, -1.0, 0.3)).normalized()
    cam.location = Vector(c) + dirv * 1.2
    d2 = Vector(c) - cam.location
    cam.rotation_euler = d2.to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, "v6_cu_" + nm_obj.split(".")[0] + ".png")
    bpy.ops.render.render(write_still=True)
    print("[OK]", "v6_cu_" + nm_obj.split(".")[0])