# 用途: tailor 几何/拟合辅助件单测——热平滑(物理半径)、补洞、调和填充、去折叠、缝隙封膜、开口边判定、
#       α 平滑、混合蒙皮映射平滑、同件分壳宿主、小件挂更大小件、分层/叠放、面心碰撞采样、骨链向量
# 运行: python -m pytest tests/test_tailor_geom.py -q
import numpy as np

import synth  # noqa: F401  (adds src/ to sys.path)
from tailor import classify as CL
from tailor.arap import folded_faces, unfold
from tailor.correspond import BoneTransforms, _chain_vectors, is_twist
from tailor.fit import _attachments, _layers, _outer_hosts, _stack_pairs, body_pokes
from tailor.mesh import (boundary_edges, connected_components, edges_of, cap_crevices, fill_holes,
                         harmonic_fill, heat_smooth, vertex_normals)
from tailor.query import Surface

MM = 1e-3


def grid(nx, ny, h, x0=0.0, y0=0.0, z=0.0):
    """Flat grid in the xy plane, quads split along one diagonal (symmetric stencil),
    normals +z.  z: scalar or callable z(x, y)."""
    xs = x0 + h * np.arange(nx)
    ys = y0 + h * np.arange(ny)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    Z = z(X, Y) if callable(z) else np.full_like(X, z)
    V = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
    idx = np.arange(nx * ny).reshape(nx, ny)
    a, b = idx[:-1, :-1].ravel(), idx[1:, :-1].ravel()
    c, d = idx[1:, 1:].ravel(), idx[:-1, 1:].ravel()
    F = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)], 0)
    return V, F


def merge(*parts):
    """Concatenate meshes; returns V, F, per-vertex part id, per-face part id."""
    Vs, Fs, vo, fo, off = [], [], [], [], 0
    for i, (V, F) in enumerate(parts):
        Vs.append(V)
        Fs.append(F + off)
        vo.append(np.full(len(V), i))
        fo.append(np.full(len(F), i))
        off += len(V)
    return np.concatenate(Vs), np.concatenate(Fs), np.concatenate(vo), np.concatenate(fo)


# ---------------------------------------------------------------- mesh operators

def test_heat_smooth_radius_is_physical_not_per_edge():
    # the same step on a 5 mm and on a 1 mm grid: σ = 8 mm must give the same profile
    # (umbrella rounds spread over edges: the fine grid would get ~5× less width)
    sig = 8 * MM
    prof = []
    for h in (5 * MM, 1 * MM):
        n = int(round(0.2 / h)) + 1
        V, F = grid(n, 3, h)
        u0 = (V[:, 0] > 0.1025).astype(float)               # step between nodes on both grids
        u, _ = heat_smooth(V, F, u0, 0.5 * sig * sig)
        xs = np.array([0.09, 0.0975, 0.1075, 0.115])
        prof.append(np.interp(xs, V[V[:, 1] == 0, 0], u[V[:, 1] == 0]))
    assert np.abs(prof[0] - prof[1]).max() < 0.05
    assert 0.2 < prof[1][1] < 0.5 < prof[1][2] < 0.8          # really smoothed, monotone
    # constants are preserved exactly (weights sum to one after smoothing)
    V, F = grid(11, 11, 2 * MM)
    u, _ = heat_smooth(V, F, np.ones(len(V)), 1e-4)
    assert np.allclose(u, 1.0, atol=1e-8)


def test_fill_holes_closes_small_loops_consistently_and_skips_big_ones():
    V, F = synth.tube(0.01, 0.0, 0.05, nz=6, nth=16, caps=False)
    per = 2 * np.pi * 0.01
    Ff, filled, skipped = fill_holes(V, F, max_perimeter=1.1 * per)
    assert filled == 2 and skipped == 0
    G = np.concatenate([F, Ff])
    assert len(boundary_edges(G)) == 0
    he = np.concatenate([G[:, [0, 1]], G[:, [1, 2]], G[:, [2, 0]]])
    assert len(np.unique(he, axis=0)) == len(he)                  # every directed edge once → oriented
    # a cap's normals point outward (away from the tube axis along z)
    from tailor.mesh import face_normals
    n, _ = face_normals(V, Ff)
    cz = V[Ff].mean(1)[:, 2]
    assert np.all(np.sign(n[:, 2]) == np.where(cz > 0.025, 1, -1))
    # perimeter limit: nothing filled
    Ff2, filled2, skipped2 = fill_holes(V, F, max_perimeter=0.5 * per)
    assert filled2 == 0 and skipped2 == 2 and len(Ff2) == 0


def test_harmonic_fill_reproduces_linear_field():
    V, F = grid(9, 9, 0.01)
    U = np.stack([2 * V[:, 0] - V[:, 1], V[:, 0] + 3 * V[:, 1]], 1)
    free = (np.abs(V[:, 0] - 0.04) < 0.025) & (np.abs(V[:, 1] - 0.04) < 0.025)
    U0 = U.copy()
    U0[free] = 7.0
    out, done = harmonic_fill(F, U0, free)
    assert done.sum() == free.sum()
    assert np.allclose(out, U, atol=1e-9)


def test_unfold_repairs_a_folded_patch():
    V, F = grid(13, 13, 0.01)
    Y = V.copy()
    c = (np.abs(V[:, 0] - 0.06) <= 0.011) & (np.abs(V[:, 1] - 0.06) <= 0.011)
    Y[c, 0] = 0.12 - Y[c, 0]                                     # mirror a 3×3 patch → inverted faces
    assert folded_faces(V, Y, F).sum() > 0
    Yf, region, left = unfold(V, F, Y)
    assert left == 0 and region[c].all()
    assert np.allclose(Yf[~region], Y[~region])                   # outside the patch untouched
    assert np.allclose(Yf, V, atol=1e-9)                          # displacement was 0 around it


def test_cap_crevices_spans_a_groove_at_mouth_level_and_rests_on_obstacle():
    groove = lambda x, y: -0.01 * np.clip(1 - np.abs(x - 0.05) / 0.02, 0, None)  # noqa: E731
    V, F = grid(11, 11, 0.01, z=groove)
    crev = (V[F][:, :, 2] < -1e-9).any(1)
    Vc, moved = cap_crevices(V, F, crev, rings=1)
    assert moved.any() and np.abs(Vc[moved, 2]).max() < 1e-9      # flat at the mouth
    assert np.allclose(Vc[~moved], V[~moved])
    # obstacle problem: a raised floor under the groove → the membrane rests on it, never under it
    floor = 0.002

    def lift(P):
        ins = (np.abs(P[:, 0] - 0.05) < 0.006) & (P[:, 2] < floor)
        C = P.copy()
        C[:, 2] = floor
        return ins, C
    Vo, moved2 = cap_crevices(V, F, crev, rings=1, lift=lift)
    on = moved2 & (np.abs(Vo[:, 0] - 0.05) < 0.006)
    assert on.any() and Vo[on, 2].min() >= floor - 1e-12
    assert Vo[moved2, 2].max() <= floor + 1e-9


def test_surface_on_rim_only_for_points_beyond_an_opening():
    V, F = synth.tube(0.05, 0.0, 0.2, nz=11, nth=24, caps=False)
    s = Surface(V, F)
    P = np.array([[0.0, 0.0, 0.26], [0.08, 0.0, 0.1], [0.08, 0.0, 0.21]])
    _C, fid, bary, _d = s.nearest(P)
    rim = s.on_rim(fid, bary)
    assert rim[0] and not rim[1] and rim[2]


# ---------------------------------------------------------------- tightness / skinning

def test_spread_alpha_keep_and_smooth():
    V, F = grid(41, 3, 1 * MM)
    a = (V[:, 0] > 0.02).astype(float)
    keep, sm = CL.spread_alpha(V, F, a, 0.0)
    assert keep is a and sm is a
    keep, sm = CL.spread_alpha(V, F, a, 5 * MM)
    assert np.all(keep >= sm - 1e-12) and np.all(keep >= 0.5 * (a + sm) - 1e-12)
    assert np.all((sm >= 0) & (sm <= 1)) and np.all((keep >= 0) & (keep <= 1))
    E = edges_of(F)
    jump = lambda u: np.abs(u[E[:, 0]] - u[E[:, 1]]).max()  # noqa: E731
    assert jump(sm) < 0.25 < jump(keep) <= 1.0                     # targets blend with the smooth one
    assert keep[V[:, 0] > 0.0205].min() >= 0.5                    # a tight rim stays at least half tight


def test_blend_maps_match_lbs_and_smoothing_them_is_weight_smoothing():
    src = synth.rig([('センター', (0, 0, 0), (0, 0, 0.2), None),
                     ('ひじ.L', (0, 0, 0.2), (0, 0, 0.4), 'センター')])
    a = np.radians(25)
    dst = synth.rig([('センター', (0, 0, 0), (0, 0, 0.22), None),
                     ('ひじ.L', (0, 0, 0.22), tuple(np.array([np.sin(a), 0, np.cos(a)]) * 0.2 + [0, 0, 0.22]),
                      'センター')])
    xf = BoneTransforms(src, dst)
    V, F = synth.tube(0.03, 0.0, 0.4, nz=21, nth=16, caps=False)
    t = synth.smoothstep((V[:, 2] - 0.17) / 0.06)
    W_idx = np.tile([0, 1], (len(V), 1))
    W_val = np.stack([1 - t, t], 1)
    A, tv = xf.blend_maps(W_idx, W_val)
    P, _ = xf.lbs(V, W_idx, W_val)
    assert np.allclose(np.einsum('nij,nj->ni', A, V) + tv, P, atol=1e-12)
    # heat-smoothing the 12 map numbers == LBS with heat-smoothed weights (linear in the weights)
    tt = 0.5 * 0.02 ** 2
    M, _ = heat_smooth(V, F, np.concatenate([A.reshape(-1, 9), tv], 1), tt)
    Ws, _ = heat_smooth(V, F, W_val, tt)
    P1 = np.einsum('nij,nj->ni', M[:, :9].reshape(-1, 3, 3), V) + M[:, 9:]
    P2, _ = xf.lbs(V, W_idx, Ws)
    assert np.allclose(P1, P2, atol=1e-9)
    # a rigid (all bones equal) map stays exact under smoothing — displacement smoothing would not
    xr = BoneTransforms(src, src)
    A, tv = xr.blend_maps(W_idx, W_val)
    M, _ = heat_smooth(V, F, np.concatenate([A.reshape(-1, 9), tv], 1), tt)
    assert np.allclose(np.einsum('nij,nj->ni', M[:, :9].reshape(-1, 3, 3), V) + M[:, 9:], V, atol=1e-9)


def test_map_frames_carries_source_only_bones_with_their_parent():
    # a tail chain only the source rig has: grafted bones must ride the parent's map, keep a
    # proper roll axis, and take the residual shift of the cloth bound to them
    src = synth.rig([('下半身', (0, 0, 0.9), (0, 0, 0.8), None),
                     ('足.L', (0.08, 0, 0.8), (0.08, 0, 0.45), '下半身'),
                     ('足.R', (-0.08, 0, 0.8), (-0.08, 0, 0.45), '下半身'),
                     ('しっぽ１', (0, 0.05, 0.85), (0, 0.15, 0.8), '下半身')])
    dst = synth.rig([('下半身', (0, 0, 0.95), (0, 0, 0.84), None),
                     ('足.L', (0.088, 0, 0.84), (0.088, 0, 0.455), '下半身'),
                     ('足.R', (-0.088, 0, 0.84), (-0.088, 0, 0.455), '下半身')])
    xf = BoneTransforms(src, dst)
    i, k = xf.names.index('しっぽ１'), xf.names.index('下半身')
    assert np.allclose(xf.A[i], xf.A[k]) and np.allclose(xf.t[i], xf.t[k])
    H, T, Z = np.array([[0, 0.05, 0.85]]), np.array([[0, 0.15, 0.8]]), np.array([[1.0, 0, 0]])
    H2, T2, Z2 = xf.map_frames(['しっぽ１'], H, T, Z)
    assert np.allclose(H2, xf.A[k] @ H[0] + xf.t[k]) and np.allclose(T2, xf.A[k] @ T[0] + xf.t[k])
    y = (T2 - H2)[0] / np.linalg.norm(T2 - H2)
    assert abs(Z2[0] @ y) < 1e-12 and abs(np.linalg.norm(Z2[0]) - 1) < 1e-12
    H3, T3, _ = xf.map_frames(['しっぽ１'], H, T, Z, shift=[[0, 0.002, 0]])
    assert np.allclose(H3 - H2, [0, 0.002, 0]) and np.allclose(T3 - T2, [0, 0.002, 0])


def test_chain_vectors_walk_through_twist_and_skip_ties():
    def rig(knee_z, twist_frac):
        z_sh, z_el = 0.5, 0.5 - 0.25 * knee_z
        return synth.rig([
            ('下半身', (0, 0, 0.3), (0, 0, 0.25), None),
            ('足D.L', (0.08, 0, 0.3), (0.08, 0, 0.4), '下半身'),        # display tail points up
            ('ひざD.L', (0.08, 0, 0.3 - knee_z), (0.08, 0, 0.0), '足D.L'),
            ('足D.R', (-0.08, 0, 0.3), (-0.08, 0, 0.4), '下半身'),
            ('ひざD.R', (-0.08, 0, 0.3 - knee_z), (-0.08, 0, 0.0), '足D.R'),
            ('腕.L', (0.15, 0, z_sh), (0.2, 0, z_sh), None),
            ('腕捩.L', (0.15 + twist_frac * 0.25, 0, z_sh), (0.3, 0, z_sh), '腕.L'),
            ('ひじ.L', (0.4, 0, z_el), (0.6, 0, z_el), '腕捩.L')])
    src, dst = rig(0.20, 0.5), rig(0.23, 0.3)
    cv = _chain_vectors(src, dst, 0.004)
    # thigh: hip → knee (not the display tail), so the leg scale is the real 0.23/0.20
    vs, vd = cv['足D.L']
    assert np.allclose(vs, [0, 0, -0.20]) and np.allclose(vd, [0, 0, -0.23])
    # upper arm: walks through the twist bone (rig-specific fraction) to the elbow
    vs, vd = cv['腕.L']
    assert np.allclose(vs, [0.25, 0, -0.05]) and np.allclose(vd, [0.25, 0, -0.0575])
    # 下半身 → two legs of equal size: a tie between different joints keeps the tail
    assert '下半身' not in cv
    assert is_twist('腕捩1.R') and is_twist('LeftArmTwist') and not is_twist('ひじ.L')


# ---------------------------------------------------------------- garment ↔ garment bindings

def fp_default(**kw):
    fp = dict(attach_mm=3.0, attach_weight=25.0, attach_small_mm=80.0, attach_small_area=0.02,
              layer_mm=6.0, layer_weight=8.0, stack_mm=15.0, stack_clear_mm=0.4)
    fp.update(kw)
    return fp


def test_attachments_ride_the_next_larger_piece_without_cycles():
    base = grid(41, 41, 0.01, -0.2, -0.2, 0.0)                # 40 cm skirt panel
    plate = grid(7, 7, 0.005, -0.015, -0.015, 1.0 * MM)       # 3 cm pendant plate, 1 mm above
    decal = grid(3, 3, 0.005, -0.005, -0.005, 1.5 * MM)       # 1 cm decal, 0.5 mm above the plate
    X, Fw, part, _fo = merge(base, plate, decal)
    comp = connected_components(len(X), edges_of(Fw))
    assert len(np.unique(comp)) == 3
    att = _attachments(X, Fw, comp, [], fp_default(), MM, log=lambda *a: None)
    ai, hv, hb, ao, aw = att
    host_part = part[hv[:, 0]]
    assert np.all(host_part[part[ai] == 2] == 1)              # decal → plate (old rule: → skirt)
    assert np.all(host_part[part[ai] == 1] == 0)              # plate → skirt, never → decal
    assert not np.any(part[ai] == 0)                          # the skirt is not small
    rec = np.einsum('nk,nki->ni', hb, X[hv]) + ao
    assert np.allclose(rec, X[ai])


def test_outer_hosts_find_sibling_shell_of_same_object():
    # shoe = vamp + strap shell 1 mm above it (one object); sock (another object) 4 mm below
    vamp = grid(11, 11, 0.004, 0, 0, 0.0)
    strap = grid(11, 3, 0.004, 0, 0.016, 1.0 * MM)
    sock = grid(11, 11, 0.004, 0, 0, -4.0 * MM)
    X, Fw, part, fpart = merge(vamp, strap, sock)
    comp = connected_components(len(X), edges_of(Fw))
    vobj = np.where(part == 2, 1, 0)
    fobj = np.where(fpart == 2, 1, 0)
    sv = np.nonzero(part == 1)[0]
    hit = _outer_hosts(X, Fw, vobj, fobj, comp, sv, 6 * MM, lambda mv, C, f, b: np.ones(len(mv), bool))
    mv, C, fid, bary, dist = hit
    assert set(mv) == set(sv) and np.all(fpart[fid] == 0) and np.allclose(dist, 1.0 * MM)
    # the sibling does not qualify → the nearest *valid* host (the sock) wins, not "no host"
    hit = _outer_hosts(X, Fw, vobj, fobj, comp, sv, 6 * MM, lambda mv, C, f, b: fobj[f] == 1)
    mv, C, fid, bary, dist = hit
    assert set(mv) == set(sv) and np.all(fpart[fid] == 2) and np.allclose(dist, 5.0 * MM)


def test_layers_and_stacking_bind_only_the_outer_layer():
    skirt = grid(21, 21, 0.005, 0, 0, 0.0)
    chain = grid(9, 2, 0.005, 0.02, 0.05, 1.0 * MM)
    X, Fw, part, fpart = merge(skirt, chain)
    comp = connected_components(len(X), edges_of(Fw))
    hs_u = np.where(part == 0, 2 * MM, 3 * MM)                # distance from the body
    log = lambda *a: None  # noqa: E731
    lay = _layers(X, Fw, part, fpart, comp, hs_u, None, fp_default(), MM, log)
    ai, hv, hb, ao, aw = lay
    assert set(ai) == set(np.nonzero(part == 1)[0])           # the chain rides the skirt …
    assert np.all(part[hv] == 0) and np.allclose(aw, 8.0)    # … the skirt never rides the chain
    assert np.allclose(np.einsum('nk,nki->ni', hb, X[hv]) + ao, X[ai])
    st = _stack_pairs(X, Fw, part, fpart, comp, hs_u, fp_default(), MM, log)
    mv, fid, bary, sgn, clear = st
    assert set(mv) == set(np.nonzero(part == 1)[0]) and np.all(fpart[fid] == 0)
    assert np.all(sgn == 1) and np.allclose(clear, 0.4 * MM)
    # inside-out order (outer layer *closer* to the body) → no binding
    hs_rev = np.where(part == 0, 3 * MM, 2 * MM)
    assert _layers(X, Fw, part, fpart, comp, hs_rev, None, fp_default(), MM, log) is None


# ---------------------------------------------------------------- face-level collision

def test_body_pokes_centroid_samples_only_under_coarse_cloth():
    body_V, body_F = grid(41, 21, 2 * MM, -0.04, -0.02, 0.0)
    body = Surface(body_V, body_F)
    body.VN = vertex_normals(body_V, body_F)
    # garment 0.1 mm above the skin (clearance 0.4 → everything pokes): coarse left, fine right
    coarse = grid(5, 5, 10 * MM, -0.04, -0.02, 0.1 * MM)
    fine = grid(21, 21, 2 * MM, 0.0, -0.02, 0.1 * MM)
    x, Fw, _p, fpart = merge(coarse, fine)
    clear = np.full(len(x), 0.4 * MM)
    ex = np.zeros(len(x), bool)
    bi, fid, bary, poke, n = body_pokes(x, Fw, body, clear, ex, 6 * MM)
    assert len(bi) and np.all(bi >= 0) and np.allclose(poke, 0.3 * MM) and np.all(n[:, 2] > 0.99)
    bi2, fid2, *_ = body_pokes(x, Fw, body, clear, ex, 6 * MM, centroid_edge=5 * MM)
    cen = bi2 < 0
    assert cen.any() and np.all(fpart[fid2[cen]] == 0)        # centroids under coarse faces only
    assert set(bi2[~cen]) == set(bi)                          # vertex samples unchanged
