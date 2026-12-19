import os
# PMX part replacement: rebuild meshes straight from a .pmx material block, inherit the
# scene object's skinning/morphs by position match.
#
#   exec(compile(open(r'<LBT_WORKSPACE>\tools\pmx_part_replace.py',
#                    encoding='utf-8').read(), 'ppr', 'exec'))
#   ppr_status()          # print calibration + old/new metrics
#   ppr_stage()           # build TMP_* objects into staging collection (nothing existing is touched)
#   ppr_verify()          # compare staged objects against the originals
#   ppr_commit()          # archive originals to 99_归档_*, promote staged objects to their names
#   ppr_revert()          # undo commit
PMX_PATH = os.environ.get('LBT_MODELS', '') + '\\Aris_Armed_1.0\\Aris_Armed_1.0.pmx'
READER_ZIP = os.environ.get('USERPROFILE', '') + '\\Downloads\\mmd_tools-v2.10.3.zip'
READER_MEMBER = 'mmd_tools/core/pmx/__init__.py'
SCALE = 0.08
SPECS = [
    ('Aris_主机件', [49, 48, 47]),
    ('Aris_副机件', [81, 79, 78, 80, 54]),
    ('Aris_背部面板_白', [72, 73, 74]),
]
STAGE_COL = '_staging_PMX原件'
ARCHIVE_COL = '99_归档_08背部机件_替换前'
SUFFIX_OLD = '_旧'


def _reader():
    import zipfile, types
    src = zipfile.ZipFile(READER_ZIP).read(READER_MEMBER).decode('utf-8')
    mod = types.ModuleType('pmx_reader')
    exec(compile(src, 'pmx_reader', 'exec'), mod.__dict__)
    return mod


def _pmx():
    import builtins
    if getattr(builtins, '_PPR_PMX', None) is None:
        builtins._PPR_PMX = _reader().load(PMX_PATH)
    return builtins._PPR_PMX


def _face_blocks(m):
    blocks, off = [], 0
    for mt in m.materials:
        n = mt.vertex_count // 3
        blocks.append((off, off + n))
        off += n
    return blocks


def _to_blender(co):
    return (co[0] * SCALE, co[2] * SCALE, co[1] * SCALE)


def _tri_area(a, b, c):
    ux = [b[i] - a[i] for i in range(3)]
    vx = [c[i] - a[i] for i in range(3)]
    cr = [ux[1] * vx[2] - ux[2] * vx[1], ux[2] * vx[0] - ux[0] * vx[2], ux[0] * vx[1] - ux[1] * vx[0]]
    return 0.5 * sum(x * x for x in cr) ** 0.5


def _mesh_area(me, key=None):
    if key is None:
        pos = [v.co for v in me.vertices]
        polys = me.polygons
    else:
        pos = [d.co for d in key.data]
        polys = me.polygons
    return sum(_tri_area(tuple(pos[p.vertices[0]]), tuple(pos[p.vertices[i]]), tuple(pos[p.vertices[i + 1]]))
               for p in polys for i in range(1, len(p.vertices) - 1))


def _old_index_map(me, pmx, vidx):
    import mathutils
    basis = me.shape_keys.key_blocks['Basis'] if me.shape_keys else None
    kd = mathutils.kdtree.KDTree(len(me.vertices))
    for i in range(len(me.vertices)):
        kd.insert(tuple(basis.data[i].co) if basis else tuple(me.vertices[i].co), i)
    kd.balance()
    mapping, worst = [], 0.0
    for vi in vidx:
        co = mathutils.Vector(_to_blender(pmx.vertices[vi].co))
        c, idx, d = kd.find(co)
        mapping.append(idx)
        worst = max(worst, d)
    return mapping, worst


def _build_one(old_name, mat_ids):
    import bpy
    m = _pmx()
    blocks = _face_blocks(m)
    old = bpy.data.objects[old_name]
    ume = old.data

    verts, polys, loop_mat, vidx = [], [], [], []
    for slot, mi in enumerate(mat_ids):
        a, b = blocks[mi]
        local = {}
        for f in m.faces[a:b]:
            ring = []
            for v in f:
                if v not in local:
                    local[v] = len(verts)
                    pv = m.vertices[v]
                    verts.append(_to_blender(pv.co))
                    vidx.append(v)
                ring.append(local[v])
            polys.append(ring)
            loop_mat.append(slot)

    new_me = bpy.data.meshes.new(ume.name + '_pmx')
    new_me.from_pydata(verts, [], polys)
    new_me.update()
    for p, slot in zip(new_me.polygons, loop_mat):
        p.material_index = slot
    for mat in (ms.material for ms in old.material_slots):
        new_me.materials.append(mat)

    uv = new_me.uv_layers.new(name='UVMap')
    for li, loop in enumerate(new_me.loops):
        pv = m.vertices[vidx[loop.vertex_index]]
        uv.data[li].uv = (pv.uv[0], 1.0 - pv.uv[1])

    import mathutils
    vn = []
    for i in range(len(verts)):
        n = m.vertices[vidx[i]].normal
        L = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]) ** 0.5 or 1.0
        vn.append(mathutils.Vector((n[0] / L, n[2] / L, n[1] / L)))
    new_me.normals_split_custom_set_from_vertices(vn)
    for p in new_me.polygons:
        p.use_smooth = True
    new_me.update()
    normal_mode = 'split_custom' if new_me.has_custom_normals else 'FAILED'

    new = bpy.data.objects.new(old_name, new_me)
    mapidx, worst = _old_index_map(ume, m, vidx)

    import numpy as np
    per_group = {}
    for oi, v in enumerate(ume.vertices):
        for g in v.groups:
            if g.weight > 0:
                per_group.setdefault(g.group, []).append((oi, g.weight))
    rev = {}
    for ni, oi in enumerate(mapidx):
        rev.setdefault(oi, []).append(ni)
    for g in old.vertex_groups:
        pairs = per_group.get(g.index)
        if not pairs:
            continue
        vg = new.vertex_groups.new(name=g.name)
        byw = {}
        for oi, w in pairs:
            byw.setdefault(round(w, 6), []).extend(rev.get(oi, []))
        for w, idxs in byw.items():
            if idxs:
                vg.add(idxs, w, 'REPLACE')

    stage = bpy.data.collections.get(STAGE_COL)
    if stage is None:
        stage = bpy.data.collections.new(STAGE_COL)
        old.users_collection[0].children.link(stage)
    stage.objects.link(new)

    if ume.shape_keys:
        key_names = [k.name for k in ume.shape_keys.key_blocks]
        prev_sel = list(bpy.context.selected_objects)
        prev_act = bpy.context.view_layer.objects.active
        bpy.ops.object.select_all(action='DESELECT')
        new.select_set(True)
        bpy.context.view_layer.objects.active = new
        bpy.ops.object.shape_key_add(from_mix=False)
        for kn in key_names[1:]:
            ok = ume.shape_keys.key_blocks[kn]
            arr = np.empty(len(ume.vertices) * 3, dtype=np.float32)
            ok.data.foreach_get('co', arr)
            bpy.ops.object.shape_key_add(from_mix=False)
            nk = new_me.shape_keys.key_blocks[-1]
            nk.name = kn
            nk.data.foreach_set('co', arr.reshape(-1, 3)[mapidx].ravel())
            nk.value = 0.0
        new.active_shape_key_index = 0
        bpy.ops.object.select_all(action='DESELECT')
        for o in prev_sel:
            if o.name in bpy.context.view_layer.objects:
                o.select_set(True)
        bpy.context.view_layer.objects.active = prev_act
    morph_mode = '%d keys' % (len(ume.shape_keys.key_blocks) if ume.shape_keys else 0)
    new.parent = old.parent
    new.matrix_parent_inverse = old.matrix_parent_inverse.copy()
    new.location = old.location
    new.rotation_mode = old.rotation_mode
    new.display_type = old.display_type
    for md in old.modifiers:
        if md.type == 'ARMATURE':
            nm = new.modifiers.new(md.name, 'ARMATURE')
            nm.object = md.object
            nm.use_vertex_groups = md.use_vertex_groups
            nm.use_bone_envelopes = md.use_bone_envelopes
    return dict(name=old_name, verts=len(verts), tris=sum(len(p.vertices) - 2 for p in new_me.polygons),
                polys=len(new_me.polygons), match_dist=worst, normal_mode=normal_mode,
                morph_mode=morph_mode, vgroups=len(new.vertex_groups), area=_mesh_area(new_me))


def ppr_stage():
    import json
    report = [_build_one(n, ids) for n, ids in SPECS]
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return report


def ppr_verify():
    import bpy, json
    rows = []
    for old_name, _ in SPECS:
        old = bpy.data.objects[old_name]
        staged = [o for o in bpy.data.collections[STAGE_COL].objects if o.name.startswith(old_name)] if STAGE_COL in bpy.data.collections else []
        new = staged[0] if staged else None
        if new is None:
            rows.append({'obj': old_name, 'staged': False})
            continue
        om, nm = old.data, new.data
        rows.append({
            'obj': old_name, 'new': new.name,
            'old_polys': len(om.polygons), 'new_polys': len(nm.polygons),
            'old_tris': sum(len(p.vertices) - 2 for p in om.polygons), 'new_tris': sum(len(p.vertices) - 2 for p in nm.polygons),
            'old_verts': len(om.vertices), 'new_verts': len(nm.vertices),
            'old_area': round(_mesh_area(om), 6), 'new_area': round(_mesh_area(nm), 6),
            'old_keys': len(om.shape_keys.key_blocks) if om.shape_keys else 0,
            'new_keys': len(nm.shape_keys.key_blocks) if nm.shape_keys else 0,
            'old_vg': len(old.vertex_groups), 'new_vg': len(new.vertex_groups),
            'mats': [ms.material.name for ms in new.material_slots],
        })
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    return rows


def ppr_status():
    import bpy, json
    m = _pmx()
    rows = []
    for old_name, mat_ids in SPECS:
        old = bpy.data.objects[old_name]
        rows.append({'object': old_name, 'mesh': old.data.name,
                     'pmx_materials': [(i, m.materials[i].name.replace('\x00', '')) for i in mat_ids],
                     'custom_normals': old.data.has_custom_normals,
                     'normals_domain': str(old.data.normals_domain)})
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    return rows


def ppr_commit():
    import bpy
    stage = bpy.data.collections[STAGE_COL]
    arch = bpy.data.collections.get(ARCHIVE_COL)
    if arch is None:
        arch = bpy.data.collections.new(ARCHIVE_COL)
        bpy.context.scene.collection.children.link(arch)
    for old_name, _ in SPECS:
        old = bpy.data.objects[old_name]
        staged = [o for o in stage.objects if o.name.startswith(old_name)][0]
        home = old.users_collection[0]
        for c in list(old.users_collection):
            c.objects.unlink(old)
        arch.objects.link(old)
        old.name = old_name + SUFFIX_OLD
        old.data.name = old.data.name + SUFFIX_OLD
        old.hide_render = True
        old.hide_set(True)
        for c in list(staged.users_collection):
            c.objects.unlink(staged)
        home.objects.link(staged)
        staged.name = old_name
    arch.hide_viewport = True
    arch.hide_render = True
    bpy.context.view_layer.update()
    print('committed. archive=%s hidden; live objects=%s' % (ARCHIVE_COL, [n for n, _ in SPECS]))


def ppr_revert():
    import bpy
    arch = bpy.data.collections.get(ARCHIVE_COL)
    if arch is None:
        print('nothing to revert')
        return
    stage = bpy.data.collections.get(STAGE_COL)
    for old_name, _ in SPECS:
        old = bpy.data.objects.get(old_name + SUFFIX_OLD)
        new = bpy.data.objects.get(old_name)
        if old is None:
            continue
        home = new.users_collection[0] if new else None
        for c in list(old.users_collection):
            c.objects.unlink(old)
        if home:
            home.objects.link(old)
        old.hide_render = False
        old.hide_set(False)
        old.data.name = old.data.name.replace(SUFFIX_OLD, '')
        old.name = old_name
        if new is not None and stage is not None:
            stage.objects.link(new)
    arch.hide_viewport = False
    arch.hide_render = False
    print('reverted')
