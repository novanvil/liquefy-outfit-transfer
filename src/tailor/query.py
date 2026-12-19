# 用途: 三角网格最近点/带号距查询——优先用 Blender 内置 mathutils.BVHTree（C 实现、精确），
#       不在 Blender 内时回落到自写的分块暴力精确版（Ericson 点-三角最近点，向量化）
# 运行: 被 tailor 其它模块 import；TAILOR_QUERY_BACKEND=numpy 可强制回落版（单测对拍用）
import os
import numpy as np
from .mesh import barycentric, boundary_edges, vertex_normals

_BVH = None


def _bvh_cls():
    global _BVH
    if _BVH is not None:
        return _BVH or None
    if os.environ.get('TAILOR_QUERY_BACKEND', '').lower() == 'numpy':
        _BVH = False
        return None
    try:
        from mathutils.bvhtree import BVHTree
        _BVH = BVHTree
    except Exception:
        try:
            import bpy  # noqa: F401  (pip `bpy` exposes mathutils only after import)
            from mathutils.bvhtree import BVHTree
            _BVH = BVHTree
        except Exception:
            _BVH = False
    return _BVH or None


def closest_point_triangles(P, A, B, C):
    """Closest points on triangles (A,B,C) to points P, all (n,3), pairwise.

    Real-Time Collision Detection (Ericson) §5.1.5, vectorised over n.
    """
    ab = B - A
    ac = C - A
    ap = P - A
    d1 = np.einsum('ij,ij->i', ab, ap)
    d2 = np.einsum('ij,ij->i', ac, ap)
    bp = P - B
    d3 = np.einsum('ij,ij->i', ab, bp)
    d4 = np.einsum('ij,ij->i', ac, bp)
    cp = P - C
    d5 = np.einsum('ij,ij->i', ab, cp)
    d6 = np.einsum('ij,ij->i', ac, cp)
    vc = d1 * d4 - d3 * d2
    vb = d5 * d2 - d1 * d6
    va = d3 * d6 - d5 * d4
    den = np.where(np.abs(va + vb + vc) < 1e-300, 1e-300, va + vb + vc)
    v = vb / den
    w = vc / den
    out = A + ab * v[:, None] + ac * w[:, None]        # interior default
    # edge BC
    m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)
    t = (d4 - d3) / np.where(((d4 - d3) + (d5 - d6)) == 0, 1e-300, (d4 - d3) + (d5 - d6))
    out = np.where(m[:, None], B + (C - B) * t[:, None], out)
    # edge AC
    m = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
    t = d2 / np.where((d2 - d6) == 0, 1e-300, d2 - d6)
    out = np.where(m[:, None], A + ac * t[:, None], out)
    # edge AB
    m = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
    t = d1 / np.where((d1 - d3) == 0, 1e-300, d1 - d3)
    out = np.where(m[:, None], A + ab * t[:, None], out)
    # vertex regions
    out = np.where(((d6 >= 0) & (d5 <= d6))[:, None], C, out)
    out = np.where(((d3 >= 0) & (d4 <= d3))[:, None], B, out)
    out = np.where(((d1 <= 0) & (d2 <= 0))[:, None], A, out)
    return out


class Surface:
    """Closest-point index over a triangle mesh (optionally a face subset).

    Query results are in global face ids so smooth normals / per-vertex
    fields can be interpolated with the barycentric coordinates.
    """

    def __init__(self, V, F, faces=None, VN=None, backend=None, rim=None, inside_max=0.06):
        self.V = np.asarray(V, np.float64)
        self.F = np.asarray(F, np.int64)
        self.fids = np.arange(len(self.F)) if faces is None else np.asarray(faces, np.int64)
        self.VN = vertex_normals(self.V, self.F) if VN is None else VN
        if rim is None:      # open-shell rims of *this* face set (neck hole, cut wrists …)
            rim = np.zeros(len(self.V), bool)
            rim[boundary_edges(self.F[self.fids]).ravel()] = True
        self.rim = rim
        self.inside_max = float(inside_max)
        cls = None if backend == 'numpy' else _bvh_cls()
        self.backend = 'bvh' if cls is not None else 'numpy'
        self._tree = None
        if len(self.fids) == 0:
            self.backend = 'empty'
        elif cls is not None:
            used = np.unique(self.F[self.fids].ravel())
            remap = -np.ones(len(self.V), np.int64)
            remap[used] = np.arange(len(used))
            self._tree = cls.FromPolygons(self.V[used].tolist(), remap[self.F[self.fids]].tolist(),
                                          all_triangles=True)

    def nearest(self, P):
        """Returns (C, fid, bary, dist); fid=-1 where nothing was found."""
        P = np.asarray(P, np.float64).reshape(-1, 3)
        n = len(P)
        C = np.full((n, 3), np.nan)
        fid = -np.ones(n, np.int64)
        if self.backend == 'empty' or n == 0:
            return C, fid, np.zeros((n, 3)), np.full(n, np.inf)
        if self.backend == 'bvh':
            fn = self._tree.find_nearest
            for i, p in enumerate(P.tolist()):
                loc, _nrm, ix, _d = fn(p)
                if loc is not None:
                    C[i] = loc
                    fid[i] = ix
            ok = fid >= 0
            fid[ok] = self.fids[fid[ok]]
            # float32 BVH: re-project exactly onto the found triangle (float64)
            if ok.any():
                T = self.F[fid[ok]]
                C[ok] = closest_point_triangles(P[ok], self.V[T[:, 0]], self.V[T[:, 1]], self.V[T[:, 2]])
        else:
            T = self.F[self.fids]
            A, B, Cc = self.V[T[:, 0]], self.V[T[:, 1]], self.V[T[:, 2]]
            m = len(T)
            chunk = max(1, int(2_000_000 // max(m, 1)))
            for s in range(0, n, chunk):
                p = P[s:s + chunk]
                k = len(p)
                pp = np.repeat(p, m, axis=0)
                cc = closest_point_triangles(pp, np.tile(A, (k, 1)), np.tile(B, (k, 1)), np.tile(Cc, (k, 1)))
                d2 = np.einsum('ij,ij->i', pp - cc, pp - cc).reshape(k, m)
                j = np.argmin(d2, axis=1)
                C[s:s + k] = cc.reshape(k, m, 3)[np.arange(k), j]
                fid[s:s + k] = self.fids[j]
        ok = fid >= 0
        bary = np.zeros((n, 3))
        if ok.any():
            T = self.F[fid[ok]]
            bary[ok] = barycentric(C[ok], self.V[T[:, 0]], self.V[T[:, 1]], self.V[T[:, 2]])
        dist = np.where(ok, np.linalg.norm(P - np.nan_to_num(C), axis=1), np.inf)
        return C, fid, bary, dist

    def ray_hit(self, O, D, max_dist):
        """First hit of rays O + t·D (D unit), 0 < t ≤ max_dist.  Returns (t, fid); t=inf on miss."""
        O = np.asarray(O, np.float64).reshape(-1, 3)
        D = np.asarray(D, np.float64).reshape(-1, 3)
        n = len(O)
        t = np.full(n, np.inf)
        fid = -np.ones(n, np.int64)
        if self.backend == 'empty' or n == 0:
            return t, fid
        if self.backend == 'bvh':
            rc = self._tree.ray_cast
            for i, (o, d) in enumerate(zip(O.tolist(), D.tolist())):
                loc, _nrm, ix, dist = rc(o, d, max_dist)
                if loc is not None:
                    t[i] = dist
                    fid[i] = self.fids[ix]
            return t, fid
        T = self.F[self.fids]
        A, B, C = self.V[T[:, 0]], self.V[T[:, 1]], self.V[T[:, 2]]
        e1, e2 = B - A, C - A
        m = len(T)
        chunk = max(1, int(1_000_000 // max(m, 1)))
        for s0 in range(0, n, chunk):
            o, d = O[s0:s0 + chunk, None, :], D[s0:s0 + chunk, None, :]        # Möller–Trumbore
            pv = np.cross(d, e2[None])
            det = np.einsum('kmi,mi->km', pv, e1)
            inv = 1.0 / np.where(np.abs(det) < 1e-18, np.inf, det)
            tv = o - A[None]
            u = np.einsum('kmi,kmi->km', tv, pv) * inv
            qv = np.cross(tv, e1[None])
            v = np.einsum('kmi,kmi->km', np.broadcast_to(d, qv.shape), qv) * inv
            tt = np.einsum('kmi,mi->km', qv, e2) * inv
            ok = (u >= 0) & (v >= 0) & (u + v <= 1) & (tt > 0) & (tt <= max_dist) & np.isfinite(inv)
            tt = np.where(ok, tt, np.inf)
            j = np.argmin(tt, axis=1)
            best = tt[np.arange(len(j)), j]
            hit = np.isfinite(best)
            t[s0:s0 + chunk] = best
            fid[s0:s0 + chunk] = np.where(hit, self.fids[j], -1)
        return t, fid

    def normal_at(self, fid, bary):
        """Interpolated (smooth, angle-weighted) normal at surface points."""
        out = np.zeros((len(fid), 3))
        ok = fid >= 0
        T = self.F[fid[ok]]
        n = np.einsum('ij,ijk->ik', bary[ok], self.VN[T])
        out[ok] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
        return out

    def interp(self, fid, bary, X):
        """Interpolate a per-vertex field X (n,...) at surface points."""
        T = self.F[np.maximum(fid, 0)]
        return np.einsum('ij,ij...->i...', bary, X[T])

    def on_rim(self, fid, bary):
        """Closest point supported only by open-edge vertices (hole / opening boundary)."""
        T = self.F[np.maximum(fid, 0)]
        support = bary > 1e-4
        return np.all(self.rim[T] | ~support, axis=1) & (fid >= 0)

    def sign_of(self, P, C, fid, bary):
        """Signed distance of P given its closest point (C, fid, bary).

        Lessons L5: ray parity is unreliable on open shells, so the sign comes
        from the local smooth normal — but only where that is meaningful:
        * closest point supported only by rim vertices (open neck/wrist edge)
          → outside: a point can only be nearest to a rim from the opening;
        * farther than `inside_max` → outside (no garment sits 6cm in a body).
        Measured on the real data: without this, cat ears and the halo above
        the open neck read as 61% "inside" the body.
        """
        P = np.asarray(P, np.float64).reshape(-1, 3)
        N = self.normal_at(fid, bary)
        d = P - np.nan_to_num(C)
        dist = np.linalg.norm(d, axis=1)
        s = np.einsum('ij,ij->i', d, N)
        on_rim = self.on_rim(fid, bary)
        inside = (s < 0) & ~on_rim & (dist <= self.inside_max)
        return np.where(inside, -dist, dist), N

    def signed(self, P):
        """Signed distance (see sign_of).  Returns (sd, C, N, fid, bary)."""
        C, fid, bary, dist = self.nearest(P)
        sd, N = self.sign_of(P, C, fid, bary)
        return sd, C, N, fid, bary


def crevice_faces(V, F, face_mask, max_d, eps=5e-5):
    """Faces inside crevices: a vertex whose *outward* normal ray hits the same
    body again within max_d faces another wall (slit, deep cleft, pressed toes).
    Cloth spans such openings, it never enters them; curvature filling cannot
    see a narrow slit (each wall is flat).  A face is a crevice face when at
    least two of its corners are.  Returns a bool mask over F."""
    fm = np.asarray(face_mask, bool)
    out = np.zeros(len(F), bool)
    if max_d <= 0 or not fm.any():
        return out
    surf = Surface(V, F, faces=np.nonzero(fm)[0])
    used = np.zeros(len(V), bool)
    used[F[fm].ravel()] = True
    vi = np.nonzero(used)[0]
    N = surf.VN[vi]
    t, _f = surf.ray_hit(V[vi] + eps * N, N, max_d)
    cv = np.zeros(len(V), bool)
    cv[vi[np.isfinite(t)]] = True
    out = fm & (cv[F].sum(1) >= 2)
    return out
