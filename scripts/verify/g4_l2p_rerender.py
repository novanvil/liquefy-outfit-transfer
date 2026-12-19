import bpy, os, math
from mathutils import Vector
BASE = os.environ.get('LBT_DATA', '')
OUT = os.environ.get('LBT_REPO', '') + '\\docs\\reports\\img'
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bench_L2p.blend")
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "TEXTURE"
sc.render.resolution_x, sc.render.resolution_y = 900, 900
sc.render.image_settings.file_format = "PNG"
# 场景有：src_straight, tgt_smooth90, tgt_sharp90, shsm_L0/L1, shsh_L0/L1
# 分三次渲染：src / smooth / sharp
def render_one(name, show_names, cam_loc=(1.2, 1.6, 1.2), target=(0.15, 0.7, 0.0)):
    for o in bpy.data.objects:
        if o.type == "MESH":
            show = o.name in show_names or any(o.name.startswith(p) for p in show_names)
            o.hide_viewport = not show
            o.hide_render = not show
    cd = bpy.data.cameras.new(name); cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam); cd.lens = 50
    cam.location = cam_loc
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("[OK]", name)
render_one("g4_l2p_src_straight", ["src_straight"])
render_one("g4_l2p_smooth90_result", ["tgt_smooth90", "shsm_L0", "shsm_L1"])
render_one("g4_l2p_sharp90_result", ["tgt_sharp90", "shsh_L0", "shsh_L1"])