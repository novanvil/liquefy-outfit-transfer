# 用途: 视觉核对渲染（仓库纪律 v2.1）——Workbench 正交四方位 + 指定部位特写；独立临时场景，不碰原场景
# 运行: 只在 Blender / bpy 内 import（tailor/run_blender.py --render-dir 调用）
import math
import os
import bpy
import numpy as np
from mathutils import Vector


def _scene(name, objs):
    sc = bpy.data.scenes.get(name) or bpy.data.scenes.new(name)
    for o in list(sc.collection.objects):
        sc.collection.objects.unlink(o)
    for o in objs:
        sc.collection.objects.link(o)
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light = 'STUDIO'
    # one opaque colour: several MMD materials (shoes, cat ears/tail) carry viewport alpha 0 and
    # vanish under MATERIAL colouring — a visual check must show every piece
    sh.color_type = 'SINGLE'
    sh.single_color = (0.8, 0.8, 0.8)
    sh.show_cavity = True
    sh.cavity_type = 'WORLD'
    sh.show_object_outline = True
    sc.render.film_transparent = False
    sc.render.resolution_percentage = 100
    return sc


def _camera(sc, target, extent, az_deg, el_deg=5.0, aspect=0.75):
    cam = bpy.data.objects.get('TAILOR_cam')
    if cam is None:
        cam = bpy.data.objects.new('TAILOR_cam', bpy.data.cameras.new('TAILOR_cam'))
    if cam.name not in sc.collection.objects:
        sc.collection.objects.link(cam)
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = extent
    cam.data.clip_end = 100.0
    az, el = math.radians(az_deg), math.radians(el_deg)
    # az 0 = front; MMD-imported models face −Y
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    cam.location = Vector(target) + d * 5.0
    cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    return cam


def render_views(objs, out_dir, tag, azimuths=(0, 90, 180, 270), res=(900, 1200),
                 center=None, extent=None, el=5.0):
    """Render `objs` from several azimuths; returns written paths."""
    os.makedirs(out_dir, exist_ok=True)
    sc = _scene('TAILOR_render', objs)
    sc.render.resolution_x, sc.render.resolution_y = res
    if center is None or extent is None:
        pts = np.array([o.matrix_world @ Vector(c) for o in objs if o.type == 'MESH' for c in o.bound_box])
        lo, hi = pts.min(0), pts.max(0)
        center = (lo + hi) / 2 if center is None else center
        extent = float((hi - lo).max()) * 1.08 if extent is None else extent
    paths = []
    win = bpy.context.window
    prev = win.scene if win is not None else None
    try:
        for az in azimuths:
            _camera(sc, center, extent, az, el)
            sc.render.filepath = os.path.join(out_dir, '%s_az%03d.png' % (tag, az))
            if win is not None:
                win.scene = sc
            bpy.ops.render.render(write_still=True, scene=sc.name)
            paths.append(sc.render.filepath)
    finally:
        if prev is not None:
            win.scene = prev           # a saved result must open in the user's scene, not ours
    return paths


def cleanup():
    """Remove what render_views created (its scene and camera) — only those, by name;
    the objects it rendered are linked, not copied, and stay in their own scenes."""
    sc = bpy.data.scenes.get('TAILOR_render')
    if sc is not None and len(bpy.data.scenes) > 1:
        bpy.data.scenes.remove(sc)
    cam = bpy.data.objects.get('TAILOR_cam')
    if cam is not None and cam.type == 'CAMERA':
        data = cam.data
        bpy.data.objects.remove(cam)
        if data is not None and data.users == 0:
            bpy.data.cameras.remove(data)
