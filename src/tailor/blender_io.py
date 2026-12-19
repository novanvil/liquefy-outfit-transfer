# 用途: Blender 适配层——读：rest 态几何（作者开键混合，不经 depsgraph）、三角化+材质、蒙皮 top-k、
#       SUBSURF 评估壳偏移；写：位移同加到 Basis 与全部形态键（保留作者 morph 差量）+ 写后读回断言；
#       重绑：目标骨架缺的服装物理骨按对应场补骨（不改权重）
# 运行: 只在 Blender / bpy 内 import（tailor/run_blender.py 调用）
import re
import bpy
import numpy as np
from .correspond import BodyData, Rig
from .fit import Piece
from .mesh import triangulate_flat


def clear_load_handlers():
    """lessons L6: mmd_tools load_post handler 在 5.3 上必炸并污染后续执行。"""
    for h in list(bpy.app.handlers.load_post):
        try:
            bpy.app.handlers.load_post.remove(h)
        except Exception:
            pass


def append_objects(blend_path, names):
    """Append objects by name; returns {requested name: Object} using the
    references Blender hands back (names may get suffixed on collision).
    lessons L3: the assigned list is mutated in place — snapshot first."""
    want = list(names)
    with bpy.data.libraries.load(blend_path, link=False) as (src, dst):
        avail = set(src.objects)
        req = [n for n in want if n in avail]
        snapshot = list(req)
        dst.objects = req
    out = {}
    for n, o in zip(snapshot, dst.objects):
        if o is not None:
            out[n] = o
    missing = [n for n in want if n not in out]
    return out, missing


def link_to_collection(objs, name):
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    for o in objs:
        if o.name not in col.objects:
            col.objects.link(o)
    return col


def read_rig(arm):
    mw = arm.matrix_world
    bones = arm.data.bones
    return Rig([b.name for b in bones],
               [tuple(mw @ b.head_local) for b in bones],
               [tuple(mw @ b.tail_local) for b in bones],
               {b.name: (b.parent.name if b.parent else None) for b in bones})


def rig_of(obj):
    for m in obj.modifiers:
        if m.type == 'ARMATURE' and m.object is not None:
            return m.object
    if obj.parent is not None and obj.parent.type == 'ARMATURE':
        return obj.parent
    return None


def rest_positions(obj, keys='author'):
    """Object-space rest positions = reference key + Σ value·(key − its relative key).

    keys: 'author' (as saved), 'zero' (reference only) or {name: value}; a dict
    may carry '_base': 'author'|'zero' (default zero) and overrides only the
    keys it names, e.g. {'_base': 'author', 'ON_靴(頂点)': 0.0}.
    Computed from key data directly — never from an evaluated depsgraph
    (lessons F2-1: evaluated copies can return stale geometry)."""
    me = obj.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    sk = me.shape_keys
    if sk is None:
        return co
    kb = {k.name: k for k in sk.key_blocks}
    arr = {}

    def get(k):
        if k.name not in arr:
            a = np.empty(n * 3)
            k.data.foreach_get('co', a)
            arr[k.name] = a.reshape(-1, 3)
        return arr[k.name]

    ref = sk.reference_key
    base = get(ref).copy()
    if keys == 'zero' or not sk.use_relative:
        return base
    base_mode = keys.get('_base', 'zero') if isinstance(keys, dict) else keys
    for k in sk.key_blocks:
        if k == ref or k.mute:
            continue
        v = float(k.value) if base_mode == 'author' else 0.0
        if isinstance(keys, dict) and k.name in keys:
            v = float(keys[k.name])
        if v == 0.0:
            continue
        rel = k.relative_key if k.relative_key is not None else ref
        base += v * (get(k) - get(rel))
    return base


def to_world(obj, P):
    M = np.array(obj.matrix_world)
    return P @ M[:3, :3].T + M[:3, 3]


def triangles(obj):
    me = obj.data
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    F = np.empty(nt * 3, np.int64)
    me.loop_triangles.foreach_get('vertices', F)
    pidx = np.empty(nt, np.int64)
    me.loop_triangles.foreach_get('polygon_index', pidx)
    mat = np.empty(len(me.polygons), np.int64)
    me.polygons.foreach_get('material_index', mat)
    return F.reshape(-1, 3), mat[pidx] if len(pidx) else np.zeros(0, np.int64)


def skin_weights(obj, bone_names, k=6):
    """Top-k deform weights restricted to groups named like bones of the rig."""
    bset = {b: i for i, b in enumerate(bone_names)}
    gmap = {g.index: bset.get(g.name, -1) for g in obj.vertex_groups}
    n = len(obj.data.vertices)
    idx = -np.ones((n, k), np.int64)
    val = np.zeros((n, k))
    for v in obj.data.vertices:
        gs = [(g.weight, gmap.get(g.group, -1)) for g in v.groups]
        gs = sorted([g for g in gs if g[1] >= 0 and g[0] > 1e-6], reverse=True)[:k]
        if gs:
            s = sum(w for w, _ in gs)
            for j, (w, b) in enumerate(gs):
                idx[v.index, j] = b
                val[v.index, j] = w / s
    return idx, val


def subsurf_offset(obj, rest_obj_space):
    """Cage → limit-surface offset for objects with an enabled SUBSURF.

    Blender keeps original vertices first in the subdivided result (checked
    on 5.3.1).  Only SUBSURF (and nothing topology-changing before it) is
    evaluated; returns None when the offset cannot be trusted."""
    subs = [m for m in obj.modifiers if m.type == 'SUBSURF' and m.show_render]
    if not subs:
        return None
    for m in obj.modifiers:
        if m == subs[0]:
            break
        if m.type in ('MIRROR', 'ARRAY', 'SOLIDIFY', 'NODES', 'BOOLEAN', 'WELD', 'DECIMATE', 'REMESH') and m.show_viewport:
            return None
    state = [(m, m.show_viewport) for m in obj.modifiers]
    try:
        for m, _ in state:
            m.show_viewport = (m == subs[0])
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        n = len(obj.data.vertices)
        if len(me.vertices) <= n:
            ev.to_mesh_clear()
            return None
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', co)
        ev.to_mesh_clear()
        lim = co.reshape(-1, 3)[:n]
    finally:
        for m, v in state:
            m.show_viewport = v
    M = np.array(obj.matrix_world)[:3, :3]
    return (lim - rest_obj_space) @ M.T


def key_state(obj, keys):
    """Resolved {key: value} for a keys spec (for reports)."""
    sk = obj.data.shape_keys
    if sk is None:
        return {}
    base_mode = keys.get('_base', 'zero') if isinstance(keys, dict) else keys
    out = {}
    for k in sk.key_blocks[1:]:
        v = float(k.value) if base_mode == 'author' else 0.0
        if isinstance(keys, dict) and k.name in keys:
            v = float(keys[k.name])
        if v != 0.0:
            out[k.name] = v
    return out


def set_key_values(obj, values):
    """Set named shape-key values on obj (the target body wearing the new outfit)."""
    sk = obj.data.shape_keys
    done = {}
    if sk is None:
        return done
    for name, v in values.items():
        if name.startswith('_'):
            continue
        kb = sk.key_blocks.get(name)
        if kb is not None:
            done[name] = (float(kb.value), float(v))
            kb.value = float(v)
    return done


def read_body(obj, rig, prof, keys=None, keys_register=None):
    bp = prof['body']
    P = to_world(obj, rest_positions(obj, bp.get('keys', 'author') if keys is None else keys))
    P_reg = None if keys_register is None else to_world(obj, rest_positions(obj, keys_register))
    F, fm = triangles(obj)
    rig_names = [b.name for b in rig.data.bones]
    W_idx, W_val = skin_weights(obj, rig_names)
    mats = [m.name if m else '' for m in obj.data.materials]
    mask = np.ones(len(F), bool)
    rx = bp.get('exclude_materials')
    if rx:
        bad = np.array([bool(re.search(rx, m, re.I)) for m in mats] + [False])
        mask &= ~bad[np.where((fm >= 0) & (fm < len(mats)), fm, len(mats))]
    rxb = bp.get('exclude_bones')
    if rxb:
        bad_b = np.array([bool(re.search(rxb, b)) for b in rig_names] + [False])
        dom = W_idx[:, 0]
        vbad = bad_b[np.where(dom >= 0, dom, len(rig_names))] & (W_val[:, 0] > 0.5)
        mask &= ~vbad[F].any(1)
    return BodyData(P, F, W_idx, W_val, rig_names, face_mask=mask, name=obj.name, V_reg=P_reg)


def read_piece(obj, rig_names, keys='author'):
    rest = rest_positions(obj, keys)
    P = to_world(obj, rest)
    F, fm = triangles(obj)
    W_idx, W_val = skin_weights(obj, rig_names)
    off = subsurf_offset(obj, rest)
    mats = [m.name if m else '' for m in obj.data.materials]
    return Piece(obj.name, P, F, fm, mats, W_idx, W_val, rig_names, offset=off), off is not None


def write_piece(obj, new_world, old_world):
    """Apply the solved displacement to every shape key (author morph deltas
    preserved) and to the mesh; read back and assert it stuck (仓库纪律 5)."""
    M = np.array(obj.matrix_world)
    Minv = np.linalg.inv(M[:3, :3])
    d_local = (new_world - old_world) @ Minv.T
    me = obj.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3) + d_local
    sk = me.shape_keys
    if sk is not None:
        for k in sk.key_blocks:
            a = np.empty(n * 3)
            k.data.foreach_get('co', a)
            k.data.foreach_set('co', (a.reshape(-1, 3) + d_local).ravel())
    me.vertices.foreach_set('co', co.ravel())
    me.update()
    chk = np.empty(n * 3)
    me.vertices.foreach_get('co', chk)
    err = float(np.abs(chk.reshape(-1, 3) - co).max())
    if sk is not None:
        a = np.empty(n * 3)
        sk.reference_key.data.foreach_get('co', a)
        err = max(err, float(np.abs(a.reshape(-1, 3) - co).max()))
    moved = float(np.linalg.norm(d_local, axis=1).max()) if n else 0.0
    return dict(readback_err=err, moved_max_mm=moved * 1000.0, ok=err < 1e-5)


def rebind(obj, dst_rig):
    """Point the garment at the target skeleton.  Weights are NOT recomputed
    (AGENTS S3); groups whose bone does not exist on the target are reported."""
    for m in obj.modifiers:
        if m.type == 'ARMATURE':
            m.object = dst_rig
    mw = obj.matrix_world.copy()
    obj.parent = dst_rig
    obj.matrix_world = mw
    names = {b.name for b in dst_rig.data.bones}
    orphan_groups = [g.name for g in obj.vertex_groups if g.name not in names]
    gi = {g.index for g in obj.vertex_groups if g.name not in names}
    lost = 0
    for v in obj.data.vertices:
        if v.groups and all((g.group in gi) or g.weight <= 1e-6 for g in v.groups):
            lost += 1
    return dict(orphan_groups=len(orphan_groups), verts_without_live_weight=lost,
                orphan_sample=orphan_groups[:12])


def graft_bones(dst_rig, src_rig, garments, xf, moved=None, min_w=0.3, collection='TAILOR_grafted'):
    """Add the source-only bones the garments are skinned to (coat / tail physics
    chains) to the target skeleton, so rebinding leaves no vertex without a live
    weight — the alternative, renaming groups onto other bones, would be recomputing
    weights by another name (S3).  Placement: the bone's correspondence map
    (xf.map_frames) plus the mean residual of the fitted cloth bound to it
    (moved = {name: (old_world (n,3), new_world (n,3))}).  Parents by name: the
    grafted chain, or the existing target bone of the same name.  Bones go into the
    bone collection `collection`.  Returns a report dict."""
    from mathutils import Vector
    have = {b.name for b in dst_rig.data.bones}
    sb = src_rig.data.bones
    need = set()
    for g in garments:
        # only groups that carry weight: MMD imports give every piece the whole rig's group list
        live = {e.group for v in g.data.vertices for e in v.groups if e.weight > 1e-6}
        for vg in g.vertex_groups:
            if vg.index not in live:
                continue
            b = sb.get(vg.name)
            while b is not None and b.name not in have:
                need.add(b.name)
                b = b.parent
    if not need:
        return dict(added=[], shift_mm_max=0.0)
    order = sorted(need, key=lambda n: (len(sb[n].parent_recursive), n))
    pos = {n: i for i, n in enumerate(order)}
    # residual of the fitted cloth against each bone's map (weighted mean over its vertices)
    acc = np.zeros((len(order), 3))
    wsum = np.zeros(len(order))
    xi = {n: xf.names.index(n) for n in order}
    for g in garments:
        if not moved or g.name not in moved:
            continue
        old, new = moved[g.name]
        gmap = {vg.index: pos[vg.name] for vg in g.vertex_groups if vg.name in pos}
        if not gmap:
            continue
        for v in g.data.vertices:
            for e in v.groups:
                k = gmap.get(e.group)
                if k is None or e.weight < min_w:
                    continue
                i = xi[order[k]]
                pred = xf.A[i] @ old[v.index] + xf.t[i]
                acc[k] += e.weight * (new[v.index] - pred)
                wsum[k] += e.weight
    shift = np.where(wsum[:, None] > 0, acc / np.maximum(wsum, 1e-30)[:, None], 0.0)
    smw = np.array(src_rig.matrix_world)
    H = np.array([smw[:3, :3] @ np.array(sb[n].head_local) + smw[:3, 3] for n in order])
    T = np.array([smw[:3, :3] @ np.array(sb[n].tail_local) + smw[:3, 3] for n in order])
    Z = np.array([smw[:3, :3] @ np.array(sb[n].matrix_local.to_3x3().col[2]) for n in order])
    H2, T2, Z2 = xf.map_frames(order, H, T, Z, shift)
    inv = np.linalg.inv(np.array(dst_rig.matrix_world))
    to_local = lambda P: P @ inv[:3, :3].T + inv[:3, 3]  # noqa: E731
    H2, T2, Z2 = to_local(H2), to_local(T2), Z2 @ inv[:3, :3].T
    vl = bpy.context.view_layer
    prev_active, prev_hide = vl.objects.active, (dst_rig.hide_get(), dst_rig.hide_viewport)
    dst_rig.hide_viewport = False
    dst_rig.hide_set(False)
    vl.objects.active = dst_rig
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        ebs = dst_rig.data.edit_bones
        coll = dst_rig.data.collections.get(collection) or dst_rig.data.collections.new(collection)
        for k, n in enumerate(order):
            eb = ebs.new(n)
            eb.head, eb.tail = Vector(H2[k]), Vector(T2[k])
            eb.align_roll(Vector(Z2[k]))
            p = sb[n].parent
            eb.parent = ebs.get(p.name) if p is not None else None
            eb.use_connect = False
            eb.use_deform = sb[n].use_deform
            coll.assign(eb)
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
        vl.objects.active = prev_active
        dst_rig.hide_set(prev_hide[0])
        dst_rig.hide_viewport = prev_hide[1]
    added = [n for n in order if n in dst_rig.data.bones]
    sh = np.linalg.norm(shift, axis=1) * 1000.0
    roots = [n for n in order if sb[n].parent is None or sb[n].parent.name not in need]
    return dict(added=added, roots={n: (sb[n].parent.name if sb[n].parent else None) for n in roots},
                shift_mm_p50=round(float(np.median(sh)), 2), shift_mm_max=round(float(sh.max()), 2),
                unplaced=[n for k, n in enumerate(order) if wsum[k] == 0])
