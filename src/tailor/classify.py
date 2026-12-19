# 用途: 服装分级——①材质软硬（soft/semi/rigid，按材质名/物体名规则 + 小闭合件几何判据）
#       ②贴身度（源净距 h 对部位阈值 → 连续权 α 与四档标签 skin/fitted/loose/free）③刚性岛
# 运行: 被 tailor.fit import
import re
import numpy as np
from .mesh import boundary_edges, heat_smooth
from .profile import object_override

CLASSES = ('soft', 'semi', 'rigid')
TIERS = ('skin', 'fitted', 'loose', 'free')


def material_class(mat_name, obj_name, prof):
    ov = object_override(prof, obj_name)
    if 'material' in ov:
        return ov['material']
    for rx, cls in prof['materials']['rules']:
        if mat_name and re.search(rx, mat_name, re.I):
            return cls
    for rx, cls in prof['materials']['rules']:
        if obj_name and re.search(rx, obj_name, re.I):
            return cls
    return 'soft'


def face_classes(face_mat, face_obj, mat_names, obj_names, prof):
    """Per-face class id (0 soft / 1 semi / 2 rigid)."""
    cache = {}
    out = np.zeros(len(face_mat), np.int64)
    for k in range(len(face_mat)):
        key = (int(face_mat[k]), int(face_obj[k]))
        c = cache.get(key)
        if c is None:
            mn = mat_names[key[0]] if 0 <= key[0] < len(mat_names) else ''
            on = obj_names[key[1]] if 0 <= key[1] < len(obj_names) else ''
            c = CLASSES.index(material_class(mn, on, prof))
            cache[key] = c
        out[k] = c
    return out


def promote_small_closed(V, F, face_cls, comp, prof):
    """Small watertight components (beads, rivets, buttons) → rigid."""
    lim_mm = float(prof['materials'].get('small_closed_rigid_mm', 0) or 0)
    if lim_mm <= 0 or len(F) == 0:
        return face_cls, []
    fcomp = comp[F[:, 0]]
    open_v = np.zeros(len(V), bool)
    be = boundary_edges(F)
    open_v[be.ravel()] = True
    promoted = []
    out = face_cls.copy()
    for c in np.unique(fcomp):
        fm = fcomp == c
        vids = np.unique(F[fm].ravel())
        if open_v[vids].any():
            continue
        ext = V[vids].max(0) - V[vids].min(0)
        if np.linalg.norm(ext) * 1000.0 <= lim_mm and (out[fm] < 2).any():
            out[fm] = 2
            promoted.append(int(c))
    return out, promoted


def vertex_classes(n, F, face_cls):
    """Stiffest class among a vertex's faces (seam vertices take the stiffer)."""
    vc = np.zeros(n, np.int64)
    for k in range(3):
        np.maximum.at(vc, F[:, k], face_cls)
    return vc


def rigid_islands(V, F, face_cls, comp, max_diag_m=None):
    """Compact connected components whose every face is rigid → shape-matched
    islands (buttons, buckles, rivets).  Long rigid strips (zipper, metal trim)
    are left out: they keep rigid stiffness but may bend with their host."""
    fcomp = comp[F[:, 0]]
    out, long_ = [], []
    for c in np.unique(fcomp):
        fm = fcomp == c
        if (face_cls[fm] == 2).all():
            vids = np.unique(F[fm].ravel())
            diag = float(np.linalg.norm(V[vids].max(0) - V[vids].min(0)))
            if max_diag_m and diag > max_diag_m:
                long_.append(int(c))
            else:
                out.append(vids)
    return out, long_


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def tightness(h_m, tight_m, loose_m):
    """Continuous attachment α ∈ [0,1]: 1 = second skin, 0 = free hanging.

    h ≤ tight → 1;  h ≥ loose → 0; smoothstep between.  Negative h (source
    already touching/intersecting) counts as skin-tight.
    """
    t = (loose_m - h_m) / np.maximum(loose_m - tight_m, 1e-9)
    return smoothstep(t)


def tier_of(h_m, tight_m, loose_m):
    mid = 0.5 * (tight_m + loose_m)
    tier = np.full(len(h_m), 3, np.int64)
    tier[h_m <= loose_m] = 2
    tier[h_m <= mid] = 1
    tier[h_m <= tight_m] = 0
    return tier


def spread_alpha(X, F, alpha, radius):
    """Diffuse α over the garment so one panel does not flicker between tiers and
    the blended target T = αB + (1-α)R has no sharp tightness steps (a step of Δα
    over a distance d shears T by Δα·|B-R|/d).  The radius is physical (σ of one
    implicit heat step), not a round count: rounds spread over edges, and a finely
    cut strap got almost none.  The max with a half-strength mix keeps genuinely
    tight rims tight.
    Returns (alpha_keep, alpha_smooth): the rim-keeping version for weights and
    reports, the purely smoothed one for blending target positions — a weight may
    step, a target position may not."""
    if radius <= 0 or len(F) == 0:
        return alpha, alpha
    sm, _ = heat_smooth(X, F, alpha, 0.5 * radius * radius)
    sm = np.clip(sm, 0.0, 1.0)
    return np.clip(np.maximum(sm, 0.5 * (alpha + sm)), 0.0, 1.0), sm