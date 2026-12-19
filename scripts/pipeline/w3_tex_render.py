# 贴图修复终章执行 — 渲染验证（贴好 45 张后的 w3_armed_v2 渲染）
# matcap/ToonMap/Head_Chloe 是视口辅助贴图，成片输出（Principled Base Color）零缺失。
# 渲染 EEVEE 四方位验证贴图真实生效
import bpy, os, glob, json, math
from mathutils import Vector

BASE = os.environ.get('LBT_DATA', '')
fin = sorted(glob.glob(BASE + r'\w3_armed_v2_*.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=fin)

sc = bpy.context.scene
sc.render.engine = 'BLENDER_EEVEE_NEXT' if hasattr(bpy.types, 'SceneEEVEE') and 'NEXT' in str(dir(sc.render)) else 'BLENDER_EEVEE'
try:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
except Exception:
    sc.render.engine = 'BLENDER_EEVEE'
sc.render.resolution_x, sc.render.resolution_y = 900, 1200
sc.render.image_settings.file_format = 'PNG'
# 简单三点光（贴图验证要真光照）
key = bpy.data.lights.new('key', 'AREA'); key.energy = 800; key.size = 2
ko = bpy.data.objects.new('key', key); sc.collection.objects.link(ko)
ko.location = (1.5, -1.5, 2.2); ko.rotation_euler = (math.radians(45), 0, math.radians(30))
fill = bpy.data.lights.new('fill', 'AREA'); fill.energy = 300; fill.size = 3
fo = bpy.data.objects.new('fill', fill); sc.collection.objects.link(fo)
fo.location = (-2, -1, 1.2)

OUT = BASE + r'\..\liquefy-blend-transfer\docs\reports\img'
target = Vector((0, 0, 0.85))
for az, nm in ((0, 'tex_az000'), (90, 'tex_az090'), (180, 'tex_az180'), (270, 'tex_az270')):
    cd = bpy.data.cameras.new(nm)
    cam = bpy.data.objects.new(nm, cd)
    sc.collection.objects.link(cam)
    cd.lens = 60
    r = 2.6
    cam.location = target + Vector((r * math.sin(math.radians(az)), -r * math.cos(math.radians(az)), 0.35))
    d = target - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, nm + '.png')
    bpy.ops.render.render(write_still=True)
    print('[渲染]', nm)
sys.stdout.flush()
