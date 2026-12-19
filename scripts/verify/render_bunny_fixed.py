import bpy, os, math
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
# alpha 归位：黑兔可见，White_ 透明
for o in bpy.data.objects:
    if o.type != "MESH": continue
    for s in o.material_slots:
        m = s.material
        if m is None: continue
        if "White" in m.name: continue
        if float(m.diffuse_color[3]) < 0.5: m.diffuse_color[3] = 1.0
hina_c = bpy.data.collections.get("Hina_Bunny_迁移")
keep = set(o.name for o in hina_c.objects) | {"006_Body_Aris_Mark2"}
def render(name, cam_dir, tgt=None):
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
    if tgt is None:
        c = (V.min(axis=0)+V.max(axis=0))/2
        r = float(np.linalg.norm(V.max(axis=0)-V.min(axis=0)))/2*1.12
    else:
        c = np.array(tgt); r = 0.28
    cd = bpy.data.cameras.new(name); cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam); cd.lens = 55
    d = Vector(cam_dir).normalized()
    cam.location = Vector(c)+d*r*2.4
    cam.rotation_euler = (Vector(c)-cam.location).to_track_quat("-Z","Y").to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, name+".png")
    bpy.ops.render.render(write_still=True)
    print("[OK]", name)
render("bunny_fixed_front", (0.1,-1.0,0.05))
render("bunny_fixed_side", (1.0,-0.1,0.05))
# 兔耳特写（头区）
render("bunny_fixed_ears", (0.35,-1.0,0.15), tgt=(0,0,1.32))