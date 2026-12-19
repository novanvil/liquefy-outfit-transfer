# 用途: 自造 ARAP 工具——批量最近旋转（SVD）、带缩放钳制的局部步、以及「源素体 → 新素体」非刚性配准
#       （NICP：ARAP 正则 + 点到面数据项 + 权重退火）。最近点直投会在凹处（裆、趾缝、指缝、大腿根）
#       把一片点压到同一处 → 对应场塌缩/翻面，贴身衣服跟着塌；点到面 + ARAP 让切向分布由形状决定。
# 运行: 被 tailor.correspond / tailor.fit import（纯 numpy）
import numpy as np
from .mesh import cotan_weights, edges_of, face_normals, harmonic_fill, vertex_normals
from .sparse import CSR, solve_spd


def svd_rot(S):
    """Batched closest rotations to covariance matrices S (n,3,3): R = V Uᵀ."""
    U, _s, Vt = np.linalg.svd(S)
    R = np.einsum('nji,nkj->nik', Vt, U)
    neg = np.linalg.det(R) < 0
    if neg.any():
        Vt2 = Vt[neg].copy()
        Vt2[:, 2, :] *= -1
        R[neg] = np.einsum('nji,nkj->nik', Vt2, U[neg])
    return R


class ArapSystem:
    """Cotan ARAP energy on a fixed rest mesh with a changeable diagonal penalty.

        E = Σ_e k_e |(y_i − y_j) − ½(s_iR_i + s_jR_j)(x_i − x_j)|² + Σ_i w_i |y_i − t_i|²
    """

    def __init__(self, X, F, stiff=None, E=None, cw=None):
        self.X = np.asarray(X, np.float64)
        n = self.n = len(self.X)
        self.E = edges_of(F) if E is None else E
        if cw is None:
            _, cw = cotan_weights(self.X, F)
        st = np.ones(n) if stiff is None else stiff
        E = self.E
        self.ke = cw * 0.5 * (st[E[:, 0]] + st[E[:, 1]])
        ke = self.ke
        self.A = CSR(n, np.concatenate([E[:, 0], E[:, 1], E[:, 0], E[:, 1]]),
                     np.concatenate([E[:, 1], E[:, 0], E[:, 0], E[:, 1]]),
                     np.concatenate([-ke, -ke, ke, ke]))
        r_, c_, _ = self.A.triplets()
        dpos = np.nonzero(r_ == c_)[0]
        self.dpos = dpos[np.argsort(r_[dpos])]
        self.data0 = self.A.data.copy()
        self.dX = self.X[E[:, 0]] - self.X[E[:, 1]]
        self.den = np.zeros(n)
        q = ke * (self.dX ** 2).sum(1)
        np.add.at(self.den, E[:, 0], q)
        np.add.at(self.den, E[:, 1], q)

    def local(self, Y, s_lo, s_hi):
        """Per-vertex rotation and clamped similarity scale fitting rest → Y."""
        E, ke = self.E, self.ke
        dy = Y[E[:, 0]] - Y[E[:, 1]]
        outer = ke[:, None, None] * np.einsum('ni,nj->nij', self.dX, dy)
        S = np.zeros((self.n, 3, 3))
        np.add.at(S, E[:, 0], outer)
        np.add.at(S, E[:, 1], outer)
        R = svd_rot(S)
        s = np.einsum('nij,nji->n', R, S) / np.maximum(self.den, 1e-30)
        return R, np.clip(s, s_lo, s_hi)

    def rhs(self, R, s):
        E, ke = self.E, self.ke
        SR = s[:, None, None] * R
        d = 0.5 * np.einsum('nij,nj->ni', SR[E[:, 0]] + SR[E[:, 1]], self.dX) * ke[:, None]
        b = np.zeros((self.n, 3))
        np.add.at(b, E[:, 0], d)
        np.add.at(b, E[:, 1], -d)
        return b

    def solve(self, b, diag, x0, tol=1e-7, maxiter=3000):
        self.A.data[:] = self.data0
        self.A.data[self.dpos] += diag
        return solve_spd(self.A, b, x0=x0, tol=tol, maxiter=maxiter)


def folded_faces(X, Y, F, min_area_ratio=0.05):
    """Faces of the map X → Y that are inverted (normal flips) or collapsed."""
    nX, aX = face_normals(X, F)
    nY, aY = face_normals(Y, F)
    ok = aX > 1e-14
    return ok & ((np.einsum('ij,ij->i', nX, nY) < 0) | (aY < min_area_ratio * aX))


def unfold(X, F, Y, rings=2, grow=2, max_rounds=8, min_area_ratio=0.05):
    """Repair folds of an initial map before registration.

    Linear blend skinning crosses over where two limbs' maps converge (Aris's hip
    joints sit closer to the midline than Hina's: right-leg-weighted crotch points
    are carried past left-leg-weighted ones).  ARAP from a folded start stays folded,
    so folded / collapsed patches get their *displacement* re-filled harmonically
    from the surrounding map; the patch grows until no fold is left (or max_rounds).
    Returns (Y_fixed, region_mask, faces_still_folded).
    """
    n = len(X)
    D = Y - X
    region = np.zeros(n, bool)
    E = edges_of(F)
    bad = folded_faces(X, Y, F, min_area_ratio)
    for r in range(int(max_rounds)):
        if not bad.any():
            break
        region[F[bad].ravel()] = True
        for _ in range(rings if r == 0 else grow):
            nb = np.zeros(n, bool)
            nb[E[region[E[:, 0]], 1]] = True
            nb[E[region[E[:, 1]], 0]] = True
            region |= nb
        D, _ = harmonic_fill(F, D, region)
        bad = folded_faces(X, X + D, F, min_area_ratio)
    return X + D, region, int(bad.sum())


def register(X, F, Y0, used, project, sloc, cfg, log=print):
    """Non-rigid registration of a source body onto the target surface.

    X: source rest (n,3);  Y0: initial guess (LBS + smoothed projection);
    project(Y) → (C, N, valid): closest target point, its normal, and whether the pair
    may pull (False where it lands on a hole/crevice rim: there the ARAP term bridges);
    sloc: local bone-length scale (the ARAP rest is allowed to scale around it).
    Data term is point-to-*plane* (plus a small tangential pull), its weight is
    annealed w0 → w1; pairs that are far or face the wrong way get zero weight.
    """
    n = len(X)
    Fm = F
    sys_ = ArapSystem(X, Fm)
    it_n = int(cfg.get('register_iterations', 8))
    if it_n <= 0:
        return Y0, []
    w0, w1 = float(cfg.get('register_w0', 0.3)), float(cfg.get('register_w1', 30.0))
    lo, hi = cfg.get('register_scale_range', [0.8, 1.25])
    s_lo, s_hi = lo * sloc, hi * sloc
    beta = float(cfg.get('register_tangential', 0.15))
    dmax = float(cfg.get('register_max_mm', 40.0)) * 1e-3
    ndot = float(cfg.get('register_normal_dot', 0.2))
    Y = Y0.copy()
    hist = []
    for k in range(it_n):
        w = w0 * (w1 / w0) ** (k / max(it_n - 1, 1))
        C, Nc, valid = project(Y)
        d = Y - C
        dn = np.einsum('ij,ij->i', d, Nc)
        D = Y - dn[:, None] * Nc - beta * (d - dn[:, None] * Nc)       # plane + a little point
        NY = vertex_normals(Y, Fm)
        ok = used & valid & np.isfinite(C).all(1) & (np.linalg.norm(d, axis=1) < dmax) & \
            (np.einsum('ij,ij->i', NY, Nc) > ndot)
        wd = np.where(ok, w, 0.0)
        R, s = sys_.local(Y, s_lo, s_hi)
        b = sys_.rhs(R, s) + wd[:, None] * D
        # unanchored vertices (no data, e.g. excluded parts) are held weakly at the LBS guess
        held = ~ok
        wh = np.where(held, 1e-3, 0.0)
        b += wh[:, None] * Y0
        Y, info = sys_.solve(b, wd + wh, x0=Y)
        dist = np.abs(dn[ok]) * 1e3
        hist.append(dict(it=k, w=round(w, 3), data=int(ok.sum()),
                         dist_p50_mm=round(float(np.percentile(dist, 50)), 3) if ok.any() else None,
                         dist_p95_mm=round(float(np.percentile(dist, 95)), 3) if ok.any() else None,
                         iters=info['iters']))
        log('[corr] register it%d w=%.2f data=%d |n·(Y-C)| p50/p95 = %.2f/%.2f mm (%s %d it)' %
            (k, w, ok.sum(), hist[-1]['dist_p50_mm'] or 0, hist[-1]['dist_p95_mm'] or 0, info['method'], info['iters']))
    return Y, hist
