# 用途: 自造稀疏线性代数——CSR 矩阵 + 多右端 Jacobi 预条件共轭梯度（PCG）
# 运行: 被 tailor.fit import。Blender 自带 Python 没有 scipy，这里不依赖它；
#       若环境里恰好有 scipy，solve_spd 会用它的直接分解加速（结果在容差内一致）
"""Small sparse toolkit: the solver only needs SPD systems (graph Laplacian +
diagonal penalties + a few coupling springs), so CSR + PCG is enough.
"""
import os
import numpy as np


class CSR:
    """Compressed sparse row matrix (square, float64). Duplicates are summed."""

    def __init__(self, n, rows, cols, vals):
        rows = np.asarray(rows, np.int64)
        cols = np.asarray(cols, np.int64)
        vals = np.asarray(vals, np.float64)
        # guarantee a (possibly zero) diagonal so no row is empty (reduceat)
        d = np.arange(n, dtype=np.int64)
        rows = np.concatenate([rows, d])
        cols = np.concatenate([cols, d])
        vals = np.concatenate([vals, np.zeros(n)])
        key = rows * n + cols
        order = np.argsort(key, kind='stable')
        key = key[order]
        vals = vals[order]
        uniq, start = np.unique(key, return_index=True)
        data = np.add.reduceat(vals, start)
        self.n = n
        self.indices = (uniq % n).astype(np.int64)
        r = (uniq // n).astype(np.int64)
        self.indptr = np.zeros(n + 1, np.int64)
        np.add.at(self.indptr, r + 1, 1)
        self.indptr = np.cumsum(self.indptr)
        self.data = data
        self._rows = r

    def dot(self, x):
        prod = self.data.reshape((-1,) + (1,) * (x.ndim - 1)) * x[self.indices]
        return np.add.reduceat(prod, self.indptr[:-1], axis=0)

    def diagonal(self):
        m = self._rows == self.indices
        d = np.zeros(self.n)
        d[self._rows[m]] = self.data[m]
        return d

    def to_dense(self):
        A = np.zeros((self.n, self.n))
        np.add.at(A, (self._rows, self.indices), self.data)
        return A

    def triplets(self):
        return self._rows, self.indices, self.data


def pcg(A, b, x0=None, tol=1e-10, maxiter=2000):
    """Jacobi-preconditioned CG for SPD `A`, many right-hand sides at once.

    b: (n,) or (n,k).  Each column runs its own CG (alpha/beta per column).
    Returns (x, iters, rel_residual).
    """
    squeeze = b.ndim == 1
    B = b[:, None] if squeeze else b
    X = np.zeros_like(B) if x0 is None else (x0[:, None] if x0.ndim == 1 else x0).astype(np.float64).copy()
    Minv = 1.0 / np.maximum(A.diagonal(), 1e-300)
    R = B - A.dot(X)
    Z = Minv[:, None] * R
    P = Z.copy()
    rz = np.einsum('ij,ij->j', R, Z)
    bn = np.maximum(np.linalg.norm(B, axis=0), 1e-300)
    it = 0
    rel = np.linalg.norm(R, axis=0) / bn
    while it < maxiter and np.any(rel > tol):
        AP = A.dot(P)
        pAp = np.einsum('ij,ij->j', P, AP)
        alpha = np.where(pAp > 0, rz / np.maximum(pAp, 1e-300), 0.0)
        active = rel > tol
        alpha = np.where(active, alpha, 0.0)
        X += alpha * P
        R -= alpha * AP
        Z = Minv[:, None] * R
        rz_new = np.einsum('ij,ij->j', R, Z)
        beta = np.where(rz > 0, rz_new / np.maximum(rz, 1e-300), 0.0)
        P = Z + beta * P
        rz = rz_new
        rel = np.linalg.norm(R, axis=0) / bn
        it += 1
    return (X[:, 0] if squeeze else X), it, float(rel.max())


def _scipy():
    if os.environ.get('TAILOR_NO_SCIPY'):
        return None
    try:
        import scipy.sparse as sp
        import scipy.sparse.linalg as spl
        return sp, spl
    except Exception:
        return None


def solve_spd(A, b, x0=None, tol=1e-10, maxiter=4000):
    """Solve A x = b (A SPD).  scipy's sparse LU if importable, else own PCG.

    Returns (x, info) where info = dict(method, iters, rel).
    """
    s = _scipy()
    if s is not None:
        sp, spl = s
        r, c, v = A.triplets()
        M = sp.csc_matrix((v, (r, c)), shape=(A.n, A.n))
        lu = spl.splu(M)
        x = lu.solve(b)
        res = np.linalg.norm(b - A.dot(x), axis=0) / np.maximum(np.linalg.norm(b, axis=0), 1e-300)
        return x, dict(method='scipy.splu', iters=0, rel=float(np.max(res)))
    x, it, rel = pcg(A, b, x0=x0, tol=tol, maxiter=maxiter)
    return x, dict(method='pcg', iters=int(it), rel=rel)
