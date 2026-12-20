# 用途: 网格基础算子（纯 numpy，无 bpy 依赖）——三角化/法线/边表/余切权/连通域/焊接/顶点面积
# 运行: 被 tailor 其它模块 import；单测见 tests/test_tailor_core.py
"""Mesh primitives used by the tailor solver.

Everything here is plain numpy so the solver core runs both inside Blender
(SekaiBlender / Blender 5.x bundled numpy) and in a normal Python for tests.
Units are whatever the caller uses (Blender: metres).
"""
import numpy as np


def triangulate(polys):
    """Fan-triangulate a list of polygons (sequences of vertex ids).

    Returns (F, src) where F is (m,3) int64 and src[k] is the index of the
    polygon triangle k came from (used to carry per-polygon materials).
    """
    tris, src = [], []
    for pi, p in enumerate(polys):
        p = list(p)
        for k in range(1, len(p) - 1):
            tris.append((p[0], p[k], p[k + 1]))
            src.append(pi)
    if not tris:
        return np.zeros((0, 3), np.int64), np.zeros(0, np.int64)
    return np.asarray(tris, np.int64), np.asarray(src, np.int64)


def triangulate_flat(loop_verts, loop_start, loop_total):
    """Vectorised fan triangulation from Blender-style flat polygon arrays."""
    loop_verts = np.asarray(loop_verts, np.int64)
    loop_start = np.asarray(loop_start, np.int64)
    loop_total = np.asarray(loop_total, np.int64)
    ntri = np.maximum(loop_total - 2, 0)
    src = np.repeat(np.arange(len(loop_total)), ntri)
    # k-th triangle of polygon p uses corners 0, k+1, k+2
    first = np.repeat(loop_start, ntri)
    offs = np.arange(ntri.sum()) - np.repeat(np.cumsum(ntri) - ntri, ntri)
    F = np.stack([loop_verts[first], loop_verts[first + offs + 1], loop_verts[first + offs + 2]], 1)
    return F, src


def face_normals(V, F):
    """Unit face normals and face areas."""
    e1 = V[F[:, 1]] - V[F[:, 0]]
    e2 = V[F[:, 2]] - V[F[:, 0]]
    c = np.cross(e1, e2)
    a2 = np.linalg.norm(c, axis=1)
    n = c / np.maximum(a2, 1e-30)[:, None]
    return n, 0.5 * a2


def vertex_normals(V, F):
    """Angle-weighted vertex normals (Thürmer & Wüthrich) — the pseudo-normal
    that gives a correct inside/outside sign at vertices and edges."""
    n, _ = face_normals(V, F)
    N = np.zeros_like(V, dtype=np.float64)
    for k in range(3):
        a = V[F[:, k]]
        b = V[F[:, (k + 1) % 3]]
        c = V[F[:, (k + 2) % 3]]
        u = b - a
        w = c - a
        cosang = np.einsum('ij,ij->i', u, w) / np.maximum(
            np.linalg.norm(u, axis=1) * np.linalg.norm(w, axis=1), 1e-30)
        ang = np.arccos(np.clip(cosang, -1.0, 1.0))
        np.add.at(N, F[:, k], n * ang[:, None])
    ln = np.linalg.norm(N, axis=1)
    bad = ln < 1e-20
    N = N / np.maximum(ln, 1e-30)[:, None]
    N[bad] = (0.0, 0.0, 1.0)
    return N


def vertex_areas(V, F, n=None):
    """Barycentric (one third) vertex areas."""
    n = len(V) if n is None else n
    _, A = face_normals(V, F)
    out = np.zeros(n)
    for k in range(3):
        np.add.at(out, F[:, k], A / 3.0)
    return out


def edges_of(F):
    """Unique undirected edges (E,2) with E[:,0] < E[:,1]."""
    if len(F) == 0:
        return np.zeros((0, 2), np.int64)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 0)
    e.sort(axis=1)
    return np.unique(e, axis=0)


def boundary_edges(F):
    """Edges used by exactly one triangle (open-shell rims)."""
    if len(F) == 0:
        return np.zeros((0, 2), np.int64)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 0)
    e.sort(axis=1)
    u, c = np.unique(e, axis=0, return_counts=True)
    return u[c == 1]


def cotan_weights(V, F, clamp=(1e-3, 1e3)):
    """Cotangent edge weights w_ij = (cot a + cot b)/2 on the unique edge list.

    Negative cotangents (obtuse triangles, very common on MMD meshes) make the
    Laplacian indefinite in the ARAP local step, so weights are clamped to a
    positive band relative to their median.  Returns (E, w).
    """
    E = edges_of(F)
    if len(E) == 0:
        return E, np.zeros(0)
    key = E[:, 0] * (len(V) + 1) + E[:, 1]
    w = np.zeros(len(E))
    for k in range(3):
        i = F[:, k]
        j = F[:, (k + 1) % 3]
        o = F[:, (k + 2) % 3]
        u = V[i] - V[o]
        v = V[j] - V[o]
        cot = np.einsum('ij,ij->i', u, v) / np.maximum(np.linalg.norm(np.cross(u, v), axis=1), 1e-30)
        a = np.minimum(i, j)
        b = np.maximum(i, j)
        idx = np.searchsorted(key, a * (len(V) + 1) + b)
        np.add.at(w, idx, 0.5 * cot)
    med = np.median(np.abs(w)) if len(w) else 1.0
    med = med if med > 0 else 1.0
    return E, np.clip(w, clamp[0] * med, clamp[1] * med)


def connected_components(n, E):
    """Connected components by min-label propagation with pointer jumping.

    Returns labels (n,) relabelled to 0..k-1.
    """
    lab = np.arange(n)
    if len(E) == 0:
        return lab
    a, b = E[:, 0], E[:, 1]
    while True:
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        new = new[new]          # pointer jumping
        new = new[new]
        if np.array_equal(new, lab):
            break
        lab = new
    _, out = np.unique(lab, return_inverse=True)
    return out


def weld(V, tol=1e-6):
    """Merge coincident vertices (UV / material seams, touching objects).

    Returns (rep, U): rep[i] = index into the welded vertex array U.  The
    position of a welded vertex is the mean of its members.  Exact grid
    snapping plus a neighbour-cell check so pairs straddling a cell border
    still merge.
    """
    V = np.asarray(V, np.float64)
    n = len(V)
    if n == 0:
        return np.zeros(0, np.int64), V.copy()
    # 8 grids of cell size `tol`, shifted by tol/2 per axis: any pair closer
    # than tol/2 on every axis shares a cell in at least one grid (per axis a
    # pair can straddle the boundaries of at most one of the two shifts).
    edges = []
    idx = np.arange(n)
    for sx in (0.0, 0.5):
        for sy in (0.0, 0.5):
            for sz in (0.0, 0.5):
                q = np.floor(V / tol + np.array([sx, sy, sz])).astype(np.int64)
                _, inv = np.unique(q, axis=0, return_inverse=True)
                inv = inv.ravel()
                first = np.full(inv.max() + 1, n, np.int64)
                np.minimum.at(first, inv, idx)
                g = first[inv]
                m = g != idx
                if m.any():
                    edges.append(np.stack([idx[m], g[m]], 1))
    if edges:
        rep = connected_components(n, np.concatenate(edges, 0))
    else:
        rep = idx.copy()
    U = np.zeros((rep.max() + 1, 3))
    np.add.at(U, rep, V)
    cnt = np.bincount(rep)
    return rep, U / cnt[:, None]


def one_ring_mean(n, E, X, mask=None):
    """Mean of neighbour values (excluding self) for every vertex."""
    acc = np.zeros((n,) + X.shape[1:])
    deg = np.zeros(n)
    np.add.at(acc, E[:, 0], X[E[:, 1]])
    np.add.at(acc, E[:, 1], X[E[:, 0]])
    np.add.at(deg, E[:, 0], 1.0)
    np.add.at(deg, E[:, 1], 1.0)
    shape = (-1,) + (1,) * (X.ndim - 1)
    out = acc / np.maximum(deg, 1.0).reshape(shape)
    lonely = deg == 0
    out[lonely] = X[lonely]
    return out


def smooth_field(n, E, X, rounds, lam=0.5, pin=None):
    """Explicit umbrella smoothing of a per-vertex field (vector or scalar).

    `pin` (bool mask) keeps values fixed.  Used for the correspondence field
    and for spreading the tightness weight; it is *the vector* that is
    smoothed, never only its magnitude (lessons: 方向没扩散 = 撕裂根因).
    """
    X = np.array(X, np.float64, copy=True)
    for _ in range(int(rounds)):
        nb = one_ring_mean(n, E, X)
        upd = X + lam * (nb - X)
        if pin is not None:
            upd[pin] = X[pin]
        X = upd
    return X


def envelope(V, F, max_off, lam=0.5, max_rounds=300, tol=1e-6):
    """'Cloth bridge' surface: creases filled by outward-only smoothing.

    Every vertex may move only along its own rest normal and only outward,
    off = clip(off + λ·(ring_mean − S)·N, 0, max_off), iterated to convergence
    (max |Δoff| < tol).  Convex areas stay put (the umbrella points inward);
    regions of concave mean curvature (cleavage, under-bust, gluteal cleft,
    toe/finger gaps, anatomical detail) fill until locally flat — fabric spans
    them, it never follows into them.  Only vertices referenced by F move.
    Returns (S, off, rounds).
    """
    V = np.asarray(V, np.float64)
    n = len(V)
    E = edges_of(F)
    if len(E) == 0 or max_off <= 0:
        return V.copy(), np.zeros(n), 0
    N = vertex_normals(V, F)
    off = np.zeros(n)
    S = V.copy()
    r = 0
    for r in range(1, int(max_rounds) + 1):
        nb = one_ring_mean(n, E, S)
        new = np.clip(off + lam * np.einsum('ij,ij->i', nb - S, N), 0.0, max_off)
        delta = float(np.abs(new - off).max())
        off = new
        S = V + off[:, None] * N
        if delta < tol:
            break
    used = np.zeros(n, bool)
    used[F.ravel()] = True
    off[~used] = 0.0
    S[~used] = V[~used]
    return S, off, r


def heat_smooth(V, F, U, t, tol=1e-9):
    """Smooth a per-vertex field by one implicit heat step in *physical* units:
    (M + t·L) u = M·u0, L the (clamped) cotangent Laplacian, M lumped areas.
    The kernel width σ = sqrt(2t) is a length, independent of tessellation —
    umbrella rounds spread over edge counts, so a finely cut gusset (0.4mm edges)
    next to a coarse sock (8mm) got almost no smoothing.  Vertices not in F keep u0.
    Returns (u, info)."""
    from .sparse import CSR, solve_spd
    V = np.asarray(V, np.float64)
    U = np.asarray(U, np.float64)
    n = len(V)
    if t <= 0 or len(F) == 0:
        return U.copy(), dict(method='none', iters=0, rel=0.0)
    E, w = cotan_weights(V, F)
    M = vertex_areas(V, F, n)
    M = np.where(M > 0, M, 1.0)
    tw = t * w
    d = np.arange(n)
    A = CSR(n, np.concatenate([E[:, 0], E[:, 1], E[:, 0], E[:, 1], d]),
            np.concatenate([E[:, 1], E[:, 0], E[:, 0], E[:, 1], d]),
            np.concatenate([-tw, -tw, tw, tw, M]))
    b = M.reshape((-1,) + (1,) * (U.ndim - 1)) * U
    u, info = solve_spd(A, b, x0=U, tol=tol)
    return u, info


def fill_holes(V, F, max_perimeter, max_loop=400):
    """Close small boundary loops with new faces (no new vertices).

    A body with its internal parts cut away keeps their openings as holes; a
    zero-width slit (two lip edges meeting at the midline) is then not concave
    for any mesh operator — each side ends in a convex cliff — so creases next
    to it never fill and nearest-point queries snap to its rims.  Each loop of
    perimeter ≤ max_perimeter is filled by greedy ear cutting, always cutting
    the ear with the shortest closing diagonal (a slit zips across, a round
    hole fans in).  Fill faces are oriented consistently with their neighbours.
    Returns (F_fill (k,3), n_loops_filled, n_loops_skipped).
    """
    F = np.asarray(F, np.int64)
    if len(F) == 0:
        return np.zeros((0, 3), np.int64), 0, 0
    n = int(F.max()) + 1
    he = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 0)
    key = he[:, 0] * n + he[:, 1]
    bnd = he[~np.isin(key, he[:, 1] * n + he[:, 0])]
    nxt = {}
    for a, b in bnd:                       # fill loop runs against the faces: b → a
        nxt.setdefault(int(b), []).append(int(a))
    out, filled, skipped = [], 0, 0
    for start in list(nxt):
        while nxt.get(start):
            loop, cur, ok = [start], start, False
            while len(loop) <= max_loop:
                cand = nxt.get(cur)
                if not cand:
                    break
                nx_ = cand.pop()
                if nx_ == start:
                    ok = True
                    break
                loop.append(nx_)
                cur = nx_
            if not ok or len(loop) < 3:
                skipped += 1
                continue
            P = V[loop]
            per = float(np.linalg.norm(P - np.roll(P, -1, axis=0), axis=1).sum())
            if per > max_perimeter:
                skipped += 1
                continue
            poly = list(loop)
            while len(poly) > 3:
                Q = V[poly]
                d = np.linalg.norm(np.roll(Q, 1, axis=0) - np.roll(Q, -1, axis=0), axis=1)
                i = int(np.argmin(d))
                out.append((poly[i - 1], poly[i], poly[(i + 1) % len(poly)]))
                del poly[i]
            out.append(tuple(poly))
            filled += 1
    Ff = np.array(out, np.int64).reshape(-1, 3)
    return Ff, filled, skipped


def _laplace_free(E, free, U):
    """Uniform-Laplacian Dirichlet system for the `free` vertices over edges E:
    deg·u_i − Σ_free u_j = Σ_fixed U_j.  Only free components that reach a
    non-free vertex are solvable; the rest are left out (stay as they are).
    Returns (free_ids, A, rhs)."""
    from .sparse import CSR
    n = len(free)
    fi = np.nonzero(free)[0]
    if len(fi) == 0 or len(E) == 0:
        return fi[:0], None, None
    lut = -np.ones(n, np.int64)
    lut[fi] = np.arange(len(fi))
    ff = free[E[:, 0]] & free[E[:, 1]]
    comp = connected_components(len(fi), lut[E[ff]])
    touch = np.zeros(comp.max() + 1, bool)
    for a, b in ((0, 1), (1, 0)):
        m = free[E[:, a]] & ~free[E[:, b]]
        touch[comp[lut[E[m, a]]]] = True
    fi = fi[touch[comp]]
    if len(fi) == 0:
        return fi, None, None
    lut[:] = -1
    lut[fi] = np.arange(len(fi))
    ia, ib = lut[E[:, 0]], lut[E[:, 1]]
    rows, cols, vals = [], [], []
    rhs = np.zeros((len(fi),) + U.shape[1:])
    for a, b, la, lb in ((E[:, 0], E[:, 1], ia, ib), (E[:, 1], E[:, 0], ib, ia)):
        m = la >= 0
        rows.append(la[m]); cols.append(la[m]); vals.append(np.ones(m.sum()))
        mm = m & (lb >= 0)
        rows.append(la[mm]); cols.append(lb[mm]); vals.append(-np.ones(mm.sum()))
        mf = m & (lb < 0)
        np.add.at(rhs, la[mf], U[b[mf]])
    A = CSR(len(fi), np.concatenate(rows), np.concatenate(cols), np.concatenate(vals))
    return fi, A, rhs


def harmonic_fill(F, U, free, tol=1e-12):
    """Replace U on `free` vertices by the harmonic interpolation of the rest (uniform
    Laplacian over F).  Returns (U_filled, filled_mask)."""
    from .sparse import solve_spd
    U = np.asarray(U, np.float64)
    out = U.copy()
    fi, A, rhs = _laplace_free(edges_of(F), np.asarray(free, bool), U)
    done = np.zeros(len(U), bool)
    if len(fi):
        out[fi] = solve_spd(A, rhs, x0=U[fi], tol=tol)[0]
        done[fi] = True
    return out, done


def cap_crevices(V, F, crev_faces, rings=1, tol=1e-12, lift=None, rounds=200, eps=1e-6):
    """Span crevices with a membrane at mouth level (cloth bridges a slit).

    Cutting crevice faces out leaves a hole whose two lips attract every
    nearest-point query: a narrow gusset over a slit binds to (and is later
    projected onto) the lips and collapses into a rope.  Instead the crevice
    region (crevice faces grown by `rings`) is replaced by the harmonic
    (uniform-Laplacian) membrane spanned by its boundary ring: the walls and
    the bottom flatten into the opening, topology and vertex count unchanged.
    Vertices of the region touched by faces outside it stay fixed; a region
    component with no fixed neighbour is left as it is.  Open-boundary
    vertices inside the region (e.g. a cut-away canal) are free (natural BC).

    A membrane spanning the lip ring cuts *through* convex lips, so with
    `lift(P) -> (inside_mask, C)` (closest raw-surface point) it becomes the
    obstacle problem — the membrane rests on the body and spans only the
    opening: Jacobi umbrella steps alternate with lifting inside points onto
    the surface, until the largest step < eps or `rounds` are done.
    Returns (Vc, moved_mask).
    """
    from .sparse import solve_spd
    V = np.asarray(V, np.float64)
    n = len(V)
    out = V.copy()
    moved = np.zeros(n, bool)
    crev_faces = np.asarray(crev_faces, bool)
    if not crev_faces.any():
        return out, moved
    reg = dilate_faces(F, crev_faces, rings)
    in_reg = np.zeros(n, bool)
    in_reg[F[reg].ravel()] = True
    fixed = np.zeros(n, bool)
    fixed[F[~reg].ravel()] = True
    free = in_reg & ~fixed
    E = edges_of(F[reg])
    fi, A, rhs = _laplace_free(E, free, V)
    if len(fi) == 0:
        return out, moved
    x, _info = solve_spd(A, rhs, x0=V[fi], tol=tol)
    if lift is not None:
        deg = A.diagonal()
        for _ in range(int(rounds)):
            ins, C = lift(x)
            x[ins] = C[ins]
            nb = (rhs - (A.dot(x) - deg[:, None] * x)) / deg[:, None]     # Jacobi umbrella
            step = float(np.abs(nb - x).max()) if len(x) else 0.0
            x = nb
            if step < eps:
                break
        ins, C = lift(x)
        x[ins] = C[ins]
    out[fi] = x
    moved[fi] = True
    return out, moved


def dilate_faces(F, face_mask, rings=1):
    """Grow a face selection by `rings` vertex-rings."""
    m = face_mask.copy()
    nv = int(F.max()) + 1 if len(F) else 0
    for _ in range(int(rings)):
        vm = np.zeros(nv, bool)
        vm[F[m].ravel()] = True
        m = vm[F].any(axis=1)
    return m


def barycentric(P, A, B, C):
    """Barycentric coordinates of points P (assumed on/near the triangles)."""
    v0 = B - A
    v1 = C - A
    v2 = P - A
    d00 = np.einsum('ij,ij->i', v0, v0)
    d01 = np.einsum('ij,ij->i', v0, v1)
    d11 = np.einsum('ij,ij->i', v1, v1)
    d20 = np.einsum('ij,ij->i', v2, v0)
    d21 = np.einsum('ij,ij->i', v2, v1)
    den = d00 * d11 - d01 * d01
    den = np.where(np.abs(den) < 1e-30, 1e-30, den)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    u = 1.0 - v - w
    bc = np.stack([u, v, w], 1)
    bc = np.clip(bc, 0.0, 1.0)
    return bc / np.maximum(bc.sum(1, keepdims=True), 1e-30)


def rotation_between(a, b):
    """Batched minimal rotation matrices taking unit vectors a -> b."""
    a = a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-30)
    b = b / np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-30)
    v = np.cross(a, b)
    c = np.einsum('ij,ij->i', a, b)
    K = np.zeros((len(a), 3, 3))
    K[:, 0, 1] = -v[:, 2]
    K[:, 0, 2] = v[:, 1]
    K[:, 1, 0] = v[:, 2]
    K[:, 1, 2] = -v[:, 0]
    K[:, 2, 0] = -v[:, 1]
    K[:, 2, 1] = v[:, 0]
    R = np.eye(3)[None] + K + np.einsum('nij,njk->nik', K, K) * (1.0 / np.maximum(1.0 + c, 1e-12))[:, None, None]
    # antiparallel: rotate pi around any axis orthogonal to a
    anti = c < -1.0 + 1e-9
    if anti.any():
        aa = a[anti]
        ax = np.cross(aa, np.array([1.0, 0.0, 0.0]))
        small = np.linalg.norm(ax, axis=1) < 1e-6
        ax[small] = np.cross(aa[small], np.array([0.0, 1.0, 0.0]))
        ax /= np.linalg.norm(ax, axis=1, keepdims=True)
        R[anti] = 2.0 * np.einsum('ni,nj->nij', ax, ax) - np.eye(3)[None]
    return R
