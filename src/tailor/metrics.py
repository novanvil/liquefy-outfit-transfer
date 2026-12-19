# 用途: 四害验收（对目标素体量）——穿模（新增 vs 源上已有）、空鼓（贴身档实测净距对设计净距偏离>3mm）、
#       畸变（逐三角 σ₁/σ₂、翻面、cond、扣除应有体型缩放后的边应变）、刚性岛残差、小件贴附偏移、新增尖褶；
#       按 物体 / 部位 / 贴身档 / 软硬 四个维度分账
# 运行: 被 tailor.run_blender / 单测 import
import numpy as np
from . import classify as CL
from .mesh import face_normals, vertex_areas


def tri_sigma(X, x, F):
    """Singular values of the per-triangle deformation gradient (rest X → x)."""
    a, b, c = X[F[:, 0]], X[F[:, 1]], X[F[:, 2]]
    e1, e2 = b - a, c - a
    u = e1 / np.maximum(np.linalg.norm(e1, axis=1, keepdims=True), 1e-30)
    nrm = np.cross(e1, e2)
    nl = np.linalg.norm(nrm, axis=1)
    v = np.cross(nrm / np.maximum(nl, 1e-30)[:, None], u)
    Dm = np.stack([np.stack([np.einsum('ij,ij->i', e1, u), np.einsum('ij,ij->i', e2, u)], 1),
                   np.stack([np.einsum('ij,ij->i', e1, v), np.einsum('ij,ij->i', e2, v)], 1)], 1)  # (m,2,2)
    det = Dm[:, 0, 0] * Dm[:, 1, 1] - Dm[:, 0, 1] * Dm[:, 1, 0]
    ok = np.abs(det) > 1e-18
    inv = np.zeros_like(Dm)
    inv[ok, 0, 0] = Dm[ok, 1, 1] / det[ok]
    inv[ok, 1, 1] = Dm[ok, 0, 0] / det[ok]
    inv[ok, 0, 1] = -Dm[ok, 0, 1] / det[ok]
    inv[ok, 1, 0] = -Dm[ok, 1, 0] / det[ok]
    Ds = np.stack([x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]], 2)   # (m,3,2)
    Fm = np.einsum('mij,mjk->mik', Ds, inv)
    s = np.linalg.svd(Fm, compute_uv=False)
    return s[:, 0], s[:, 1], ok


def _pct(a, q):
    return float(np.percentile(a, q)) if len(a) else float('nan')


def _share(mask, w):
    tot = w.sum()
    return float(100.0 * w[mask].sum() / tot) if tot > 0 else 0.0


def evaluate(res, bodymap, prof, konggu_mm=3.0, pen_tol_mm=0.5):
    """Four-harm table for a FitResult.  All mm in the output."""
    mm = 1e-3
    X, x, F = res.X, res.x, res.Fw
    N = len(X)
    from .fit import body_pokes
    sd = bodymap.dst_surf.full.signed(x)[0]            # to the cloth-bridge envelope (design gap)
    # skin through cloth *between* garment vertices (raw body vertex outside a garment triangle)
    _bi, pf, _pb, pdepth, _pn = body_pokes(x, F, bodymap.dst_raw, np.zeros(N), res.exempt, 6.0 * mm,
                                           VN=bodymap.dst_surf.full.VN)
    poke_face = np.zeros(len(F), bool)
    poke_face[pf] = True                                 # faces the skin shows through (any depth)
    sd_raw = bodymap.dst_raw.signed(x)[0]               # to the raw body (penetration)
    area = vertex_areas(X, F, N)
    pen_new = (sd_raw < -pen_tol_mm * mm) & ~res.exempt
    pen_old = (sd_raw < -pen_tol_mm * mm) & res.exempt
    # 空鼓 applies to skin + fitted vertices whose design gap is to the *body*; vertices riding on
    # another garment (attachments + layers) are judged by their drift from that host instead
    layered = getattr(res, 'layered', np.zeros(N, bool))
    snug = (res.alpha >= 0.5) & ~layered
    dev = sd - res.hu_tgt
    konggu = snug & (dev > konggu_mm * mm)
    # distortion: σ relative to the allowed local body scale
    s1, s2, ok = tri_sigma(X, x, F)
    fs = res.sloc[F].mean(1)
    r1, r2 = s1 / fs, s2 / fs
    nX, aX = face_normals(X, F)
    nx, _ = face_normals(x, F)
    Rf = res.Rv[F[:, 0]]
    flip = (np.einsum('ij,ij->i', nx, np.einsum('nij,nj->ni', Rf, nX)) < 0) & ok
    cond = s1 / np.maximum(s2, 1e-12)
    E = res.E
    L0 = np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1)
    L1 = np.linalg.norm(x[E[:, 0]] - x[E[:, 1]], axis=1)
    es = 0.5 * (res.sloc[E[:, 0]] + res.sloc[E[:, 1]])
    strain = np.abs(L1 / np.maximum(L0 * es, 1e-30) - 1.0)
    strain_raw = L1 / np.maximum(L0, 1e-30) - 1.0
    # new sharp folds (B3): dihedral > 150° counted before/after
    sharp0, sharp1 = _sharp_count(X, F), _sharp_count(x, F)
    # rigid residual & attachment drift
    rig_res = 0.0
    for vids in res.islands:
        P, Q = X[vids], x[vids]
        mp, mq = P.mean(0), Q.mean(0)
        H = (P - mp).T @ (Q - mq)
        U, S, Vt = np.linalg.svd(H)
        R = Vt.T @ np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T)) or 1]) @ U.T
        s = (S.sum()) / max(((P - mp) ** 2).sum(), 1e-30)
        rig_res = max(rig_res, float(np.abs(s * (P - mp) @ R.T + mq - Q).max()))
    att_drift, layer_drift = None, None
    if res.attachments is not None:
        ai, hv, hb, ao, _aw = res.attachments
        host_pt = np.einsum('nk,nki->ni', hb, x[hv])
        Rh = res.Rv[hv[np.arange(len(ai)), np.argmax(hb, 1)]]
        drift = np.linalg.norm(x[ai] - host_pt - np.einsum('nij,nj->ni', Rh, ao), axis=1)
        na = int(getattr(res, 'n_attach', len(ai)))
        if na > 0:
            d = drift[:na]
            att_drift = dict(p50=_pct(d, 50) / mm, p95=_pct(d, 95) / mm, max=float(d.max() / mm))
        if len(ai) > na:
            d = drift[na:]
            # host normal now: a layered vertex below its host surface = sank into the inner layer
            hn = np.cross(x[hv[na:, 1]] - x[hv[na:, 0]], x[hv[na:, 2]] - x[hv[na:, 0]])
            hn /= np.maximum(np.linalg.norm(hn, axis=1, keepdims=True), 1e-30)
            side0 = np.einsum('ij,ij->i', ao[na:], np.cross(X[hv[na:, 1]] - X[hv[na:, 0]], X[hv[na:, 2]] - X[hv[na:, 0]]))
            sgn = np.where(side0 >= 0, 1.0, -1.0)
            side = sgn * np.einsum('ij,ij->i', x[ai[na:]] - host_pt[na:], hn)
            layer_drift = dict(p50=_pct(d, 50) / mm, p95=_pct(d, 95) / mm, max=float(d.max() / mm),
                               sunk_pct=round(100.0 * float((side < -0.3 * mm).mean()), 3))

    def block(vm, fm, em):
        d = dict(verts=int(vm.sum()))
        if not vm.any():
            return d
        w = area[vm]
        d.update(
            penetration_new_pct=round(_share(pen_new[vm], w), 3),
            penetration_inherited_pct=round(_share(pen_old[vm], w), 3),
            pen_depth_p95_mm=round(_pct(-sd_raw[vm & pen_new], 95) / mm, 2) if (vm & pen_new).any() else 0.0,
            konggu_pct=round(_share(konggu[vm] & snug[vm], w), 3) if snug[vm].any() else None,
            gap_dev_p50_mm=round(_pct(dev[vm & snug], 50) / mm, 2) if (vm & snug).any() else None,
            gap_dev_p95_mm=round(_pct(np.abs(dev[vm & snug]), 95) / mm, 2) if (vm & snug).any() else None,
            gap_src_p50_mm=round(_pct(res.hs_u[vm], 50) / mm, 2),
            gap_dst_p50_mm=round(_pct(sd[vm], 50) / mm, 2),
        )
        if fm.any():
            d.update(skin_pokes=int(poke_face[fm].sum()))
            d.update(flip=int(flip[fm].sum()), cond_p99=round(_pct(cond[fm & ok], 99), 3),
                     sigma_max_rel_p99=round(_pct(r1[fm & ok], 99), 3),
                     sigma_min_rel_p01=round(_pct(r2[fm & ok], 1), 3),
                     area_scale_med=round(float(np.median((s1 * s2)[fm & ok])), 4))
        if em.any():
            d.update(strain_rel_p99_pct=round(100 * _pct(strain[em], 99), 2),
                     strain_raw_p50_pct=round(100 * _pct(strain_raw[em], 50), 2))
        return d

    fobj = res.face_obj
    vobj = res.vobj
    eobj = vobj[E[:, 0]]
    report = dict(
        total=block(np.ones(N, bool), np.ones(len(F), bool), np.ones(len(E), bool)),
        sharp_folds=dict(before=int(sharp0), after=int(sharp1)),
        rigid_residual_mm=round(rig_res / mm, 6),
        rigid_islands=len(res.islands),
        attachment_drift_mm=att_drift,
        layer_drift_mm=layer_drift,
        by_object={}, by_region={}, by_tier={}, by_material={},
    )
    names = getattr(res, 'obj_names', None) or []
    for oi in np.unique(vobj):
        key = names[oi] if oi < len(names) else str(oi)
        report['by_object'][key] = block(vobj == oi, fobj == oi, eobj == oi)
    dom = res.ids[:, 0]
    fdom = dom[F[:, 0]]
    edom = dom[E[:, 0]]
    for ri in np.unique(dom):
        nm = res.regions.names[ri] if ri >= 0 else 'none'
        report['by_region'][nm] = block(dom == ri, fdom == ri, edom == ri)
    ft, et = res.tier[F[:, 0]], res.tier[E[:, 0]]
    for ti, tn in enumerate(CL.TIERS):
        report['by_tier'][tn] = block(res.tier == ti, ft == ti, et == ti)
    fc, ec = res.vcls[F[:, 0]], res.vcls[E[:, 0]]
    for ci, cn in enumerate(CL.CLASSES):
        report['by_material'][cn] = block(res.vcls == ci, fc == ci, ec == ci)
    res.sd_final = sd
    res.sd_raw_final = sd_raw
    return report


def _sharp_count(V, F, deg=150.0):
    n, _ = face_normals(V, F)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 0)
    fi = np.tile(np.arange(len(F)), 3)
    e.sort(axis=1)
    key = e[:, 0] * (int(F.max()) + 1) + e[:, 1]
    o = np.argsort(key, kind='stable')
    key, fi = key[o], fi[o]
    same = key[1:] == key[:-1]
    a, b = fi[:-1][same], fi[1:][same]
    cosang = np.einsum('ij,ij->i', n[a], n[b])
    # dihedral angle between faces = 180 - angle between normals; >150° fold ⇔ normals > 150° apart
    return int((cosang < np.cos(np.radians(deg))).sum())
