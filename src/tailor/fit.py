# 用途: 跨素体服装适配主解算器（部位 × 贴身度 × 软硬）
#   1) 全套服装拼成一个系统（T5 全套整体）：焊接重合点（UV/材质缝、件与件相接处）防开缝
#   2) 每顶点：部位（服装自身蒙皮权重→部位，受限绑定到源素体同部位表面）
#             贴身度 α（源净距 h 对部位阈值）→ 目标 = α·贴体目标 + (1-α)·骨骼目标
#             软硬（材质规则）→ ARAP 刚度与允许缩放区间；全 rigid 连通域 = 刚性岛（只做相似变换）
#   3) 局部-全局 ARAP + 落位软约束 + 刚性岛形状匹配 + 小件贴大件弹簧 + 新素体碰撞活动集
# 运行: 纯 numpy；Blender 侧入口见 tailor/run_blender.py
import time
import numpy as np
from . import classify as CL
from .arap import svd_rot
from .correspond import _reindex
from .mesh import (connected_components, cotan_weights, edges_of, face_normals, heat_smooth, rotation_between,
                   smooth_field, vertex_areas, vertex_normals, weld)
from .profile import object_override, region_param
from .query import Surface
from .regions import top_regions
from .sparse import CSR, solve_spd


class Piece:
    """One garment object in world space (rest pose, author shape keys applied)."""

    def __init__(self, name, V, F, face_mat, mat_names, W_idx, W_val, bone_names, offset=None):
        self.name = name
        self.V = np.asarray(V, np.float64)
        self.F = np.asarray(F, np.int64)
        self.face_mat = np.asarray(face_mat, np.int64)
        self.mat_names = list(mat_names)
        self.W_idx = np.asarray(W_idx, np.int64)
        self.W_val = np.asarray(W_val, np.float64)
        self.bone_names = list(bone_names)
        # cage → evaluated-surface offset (SUBSURF shrink, lessons: 量在评估壳)
        self.offset = np.zeros_like(self.V) if offset is None else np.asarray(offset, np.float64)


class Outfit:
    """All pieces concatenated into one system (shared vertex numbering)."""

    def __init__(self, pieces, rig_names):
        self.pieces = pieces
        self.obj_names = [p.name for p in pieces]
        mats, mat_index = [], {}
        Vs, Fs, fm, fo, vo, Wi, Wv, Off = [], [], [], [], [], [], [], []
        base = 0
        kmax = max([p.W_idx.shape[1] for p in pieces] + [1])
        for oi, p in enumerate(pieces):
            n = len(p.V)
            Vs.append(p.V)
            Off.append(p.offset)
            Fs.append(p.F + base)
            gm = []
            for m in p.mat_names:
                if m not in mat_index:
                    mat_index[m] = len(mats)
                    mats.append(m)
                gm.append(mat_index[m])
            gm = np.array(gm + [-1], np.int64)
            fm.append(gm[np.where((p.face_mat >= 0) & (p.face_mat < len(p.mat_names)), p.face_mat, -1)])
            fo.append(np.full(len(p.F), oi))
            vo.append(np.full(n, oi))
            wi = _reindex(p.W_idx, p.bone_names, rig_names)
            pad = kmax - wi.shape[1]
            Wi.append(np.pad(wi, ((0, 0), (0, pad)), constant_values=-1))
            Wv.append(np.pad(p.W_val, ((0, 0), (0, pad))))
            base += n
        self.V = np.concatenate(Vs, 0)
        self.offset = np.concatenate(Off, 0)
        self.F = np.concatenate(Fs, 0)
        self.face_mat = np.concatenate(fm)
        self.face_obj = np.concatenate(fo)
        self.vert_obj = np.concatenate(vo)
        self.W_idx = np.concatenate(Wi, 0)
        self.W_val = np.concatenate(Wv, 0)
        self.mat_names = mats
        self.ranges = np.cumsum([0] + [len(p.V) for p in pieces])


_svd_rot = svd_rot


def _similarity(P, Q, s_lo, s_hi):
    """Procrustes P→Q with scale clamped; returns (s,R,t)."""
    mp, mq = P.mean(0), Q.mean(0)
    H = (P - mp).T @ (Q - mq)
    U, S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0
    D = np.diag([1.0, 1.0, d])
    R = Vt.T @ D @ U.T
    den = max(((P - mp) ** 2).sum(), 1e-30)
    s = float(np.clip((S * np.diag(D)).sum() / den, s_lo, s_hi))
    return s, R, mq - s * R @ mp


class FitResult:
    pass


def fit_outfit(outfit, bodymap, prof, log=print):
    t0 = time.time()
    fp, cp = prof['fit'], prof['correspondence']
    mm = 1e-3
    xf = bodymap.xf
    # ------------------------------------------------------------ weld
    rep, Xc = weld(outfit.V, max(prof.get('weld_mm', 0.01), 1e-6) * mm)
    N = len(Xc)
    cnt = np.bincount(rep, minlength=N).astype(np.float64)
    off = np.zeros((N, 3))
    np.add.at(off, rep, outfit.offset)
    off /= cnt[:, None]
    X = Xc + off                                   # rest *surface* positions
    Fw = rep[outfit.F]
    good = (Fw[:, 0] != Fw[:, 1]) & (Fw[:, 1] != Fw[:, 2]) & (Fw[:, 0] != Fw[:, 2])
    Fw, face_obj, face_mat = Fw[good], outfit.face_obj[good], outfit.face_mat[good]
    # representative member per welded vertex (strongest weights)
    wsum_all = outfit.W_val.sum(1)
    order = np.lexsort((-wsum_all, rep))
    first = np.ones(len(order), bool)
    first[1:] = rep[order][1:] != rep[order][:-1]
    rep_member = np.empty(N, np.int64)
    rep_member[rep[order][first]] = order[first]
    W_idx, W_val = outfit.W_idx[rep_member], outfit.W_val[rep_member]
    vobj = outfit.vert_obj[rep_member]
    log('[fit] pieces=%d verts=%d → welded %d (seams merged %d) faces=%d' %
        (len(outfit.pieces), len(outfit.V), N, len(outfit.V) - N, len(Fw)))

    # ------------------------------------------------------------ topology / classes
    E = edges_of(Fw)
    # coarse cloth: a vertex with an incident edge longer than coarse_cloth_mm (see body_pokes)
    Le = np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1)
    Lv = np.zeros(len(X))
    np.maximum.at(Lv, E[:, 0], Le)
    np.maximum.at(Lv, E[:, 1], Le)
    coarse_v = Lv > float(fp.get('coarse_cloth_mm', 0) or 0) * mm
    comp = connected_components(N, E)
    fcls = CL.face_classes(face_mat, face_obj, outfit.mat_names, outfit.obj_names, prof)
    fcls, promoted = CL.promote_small_closed(X, Fw, fcls, comp, prof)
    vcls = CL.vertex_classes(N, Fw, fcls)
    isl_max = float(prof['materials'].get('rigid_island_max_mm', 0) or 0) * mm
    islands, long_rigid = CL.rigid_islands(X, Fw, fcls, comp, isl_max or None)
    classes = prof['materials']['classes']
    stiff = np.array([classes[c]['stiffness'] for c in CL.CLASSES])[vcls]
    s_lo = np.array([classes[c]['scale_min'] for c in CL.CLASSES])[vcls]
    s_hi = np.array([classes[c]['scale_max'] for c in CL.CLASSES])[vcls]
    rigid_scale_body = prof['materials'].get('rigid_scale', 'body') == 'body'
    log('[fit] components=%d  rigid islands=%d (small-closed promoted %d, long rigid strips bendable %d)'
        '  verts soft/semi/rigid = %s' % (comp.max() + 1, len(islands), len(promoted), len(long_rigid),
                                          np.bincount(vcls, minlength=3).tolist()))

    # ------------------------------------------------------------ regions of garment vertices
    regions = bodymap.regions
    Rg, weighted = regions.weights(W_idx, W_val, xf.names, bodymap.bone_region_src)
    src_full = bodymap.src_surf.full
    Cn, fn_, bn_, _ = src_full.nearest(X)
    if (~weighted).any():                          # unweighted: take the body's regions there
        Rg[~weighted] = src_full.interp(fn_[~weighted], bn_[~weighted], bodymap.Rs)
    ids, rw = top_regions(Rg, cp['top_regions'], cp['min_region_weight'])       # fine: thresholds
    gid, gw = top_regions(Rg @ bodymap.Gmat, cp['top_regions'], cp['min_region_weight'])  # limb: queries

    # ------------------------------------------------------------ bind to source body (limb restricted)
    k = gid.shape[1]
    Cs, fs, bs = bodymap.src_grp.nearest_blended(X, gid, gw)
    h_slot = np.zeros((N, k))
    B_slot = np.zeros((N, k, 3))
    ns_slot = np.zeros((N, k, 3))
    sc_slot = np.zeros((N, k))
    for s in range(k):
        ns = src_full.normal_at(fs[:, s], bs[:, s])
        ns_slot[:, s] = ns
        h_slot[:, s] = src_full.sign_of(X, Cs[:, s], fs[:, s], bs[:, s])[0]   # rim/far-field aware
        sc_slot[:, s] = src_full.interp(fs[:, s], bs[:, s], bodymap.scale)
    h = np.einsum('nk,nk->n', gw, h_slot)
    sloc = np.einsum('nk,nk->n', gw, sc_slot)
    # unrestricted source signed distance to the envelope (design gap) and to the raw body
    # (true source defects → exemption; a garment lying in a crease is *not* a defect)
    hs_u = src_full.sign_of(X, Cn, fn_, bn_)[0]
    hs_raw = bodymap.src_raw.signed(X)[0]

    # thresholds blended over the vertex's regions (+ per-object overrides)
    def rparam(key):
        out = np.zeros(N)
        for s in range(ids.shape[1]):
            vals = np.array([region_param(prof, regions.names[r] if r >= 0 else None, key) for r in range(-1, len(regions.names))])
            out += rw[:, s] * vals[ids[:, s] + 1]
        return out
    tight_m, loose_m, clear_m = rparam('tight_mm') * mm, rparam('loose_mm') * mm, rparam('clear_mm') * mm
    for oi, on in enumerate(outfit.obj_names):
        ov = object_override(prof, on)
        m = vobj == oi
        for key, arr in (('tight_mm', tight_m), ('loose_mm', loose_m), ('clear_mm', clear_m)):
            if key in ov:
                arr[m] = float(ov[key]) * mm
    alpha0 = CL.tightness(h, tight_m, loose_m)
    tier = CL.tier_of(h, tight_m, loose_m)

    # ------------------------------------------------------------ attachments (small piece → host)
    att = _attachments(X, Fw, comp, islands, fp, mm, log)
    # ------------------------------------------------------------ layers (outer garment rides on the inner one)
    lay = _layers(X, Fw, vobj, face_obj, comp, hs_u, att, fp, mm, log)
    n_att = 0 if att is None else len(att[0])
    if lay is not None:
        att = lay if att is None else tuple(np.concatenate([a, b], 0) for a, b in zip(att, lay))
    layered = np.zeros(N, bool)
    if att is not None:
        layered[att[0]] = True
        # a piece riding on another layer takes that layer's tightness: its own body gap
        # includes the inner layer's thickness (a strap on the vamp ≈ 9mm → "loose" while
        # the vamp is fitted), and a tightness step across a small piece tears its blended
        # target apart.  Repeated so chains (buckle → strap → vamp) propagate.
        for _ in range(4):
            alpha0[att[0]] = np.einsum('nk,nk->n', att[2], alpha0[att[1]])
    alpha, alpha_t = CL.spread_alpha(X, Fw, alpha0, float(fp.get('alpha_smooth_mm', 0) or 0) * mm)

    # ------------------------------------------------------------ targets
    # body-follow target B: bound point → target body (projected map) + transported offset
    for s in range(k):
        zp = src_full.interp(fs[:, s], bs[:, s], bodymap.Zp)
        cD, fD, bD = bodymap.dst_grp.nearest_blended(zp, gid[:, s:s + 1], np.ones((N, 1)))
        cD, fD, bD = cD[:, 0], fD[:, 0], bD[:, 0]
        nD = bodymap.dst_surf.full.normal_at(fD, bD)
        # landing on a hole/crevice rim: don't snap to the lip — bridge on the registered surface
        rimD = bodymap.dst_surf.full.on_rim(fD, bD)
        if rimD.any():
            cD[rimD] = zp[rimD]
            nb = src_full.interp(fs[rimD, s], bs[rimD, s], bodymap.Np)
            nD[rimD] = nb / np.maximum(np.linalg.norm(nb, axis=1, keepdims=True), 1e-30)
        Q = rotation_between(ns_slot[:, s], nD)
        o = np.einsum('nij,nj->ni', Q, X - Cs[:, s])
        hn = np.einsum('ij,ij->i', o, nD)
        tang = (o - hn[:, None] * nD) * sc_slot[:, s][:, None]
        gscale = 1.0 + (sc_slot[:, s] - 1.0) * (1.0 - alpha)        # skin keeps absolute gap
        hn2 = np.where(hn >= 0, hn * gscale, hn)
        # never aim inside the clearance shell (except carried-over source defects)
        src_bad = hs_raw < -fp['source_pen_tol_mm'] * mm
        keep_neg = src_bad & (not fp.get('fix_source_penetration', False))
        hn2 = np.where(keep_neg, hn2, np.maximum(hn2, clear_m))
        B_slot[:, s] = cD + hn2[:, None] * nD + tang
    B = np.einsum('nk,nki->ni', gw, B_slot)
    # the body-follow displacement is smoothed over the garment's own mesh: correspondence
    # noise (p95 ≈ 2mm) must not become wrinkles/strain on a skin-tight piece (lessons:
    # 平滑的是位移向量本身)。Clearance is restored afterwards by the collision set.
    # Radius is physical (σ of an implicit heat step on the garment's own rest mesh, σ² = 2t),
    # not a round count: rounds scale with edge length and a fine gusset got almost none.
    r_s = float(fp.get('target_smooth_mm', 0) or 0) * mm
    if r_s > 0:
        Bs, sinfo = heat_smooth(X, Fw, B - X, 0.5 * r_s * r_s)
        B = X + Bs
        log('[fit] body-follow target smoothing: heat σ=%.1fmm (%s %d it, rel %.1e)' %
            (r_s / mm, sinfo['method'], sinfo['iters'], sinfo['rel']))
    h_tgt = np.where(h >= 0, h * (1.0 + (sloc - 1.0) * (1.0 - alpha)), h)
    hu_tgt = np.where(hs_u >= 0, hs_u * (1.0 + (sloc - 1.0) * (1.0 - alpha)), hs_u)
    # rig-follow target R: the garment's own skin weights through the bone maps, as a per-vertex
    # blended affine map A_v·x + t_v (unweighted vertices: the body displacement as a shift)
    Av, tv = xf.blend_maps(W_idx, W_val)
    if (~weighted).any():
        Av[~weighted] = np.eye(3)
        tv[~weighted] = src_full.interp(fn_[~weighted], bn_[~weighted], bodymap.Zs - bodymap.Vs)
    # the blended maps are smoothed over the garment — exactly smoothing the skin weights (the
    # map is linear in them): a flap tip painted half to the hip, half to the thigh bone pinches
    # (the jacket's front tip: 3.6× local stretch in R alone).  Smoothing the displacement
    # instead would bend a rigidly rotating cuff at its open rim; a constant map stays exact.
    r_r = float(fp.get('rig_smooth_mm', 0) or 0) * mm
    if r_r > 0:
        Mv, rinfo = heat_smooth(X, Fw, np.concatenate([Av.reshape(N, 9), tv], 1), 0.5 * r_r * r_r)
        Av, tv = Mv[:, :9].reshape(N, 3, 3), Mv[:, 9:]
        log('[fit] rig-follow skin weights smoothed: heat σ=%.1fmm (%s %d it, rel %.1e)' %
            (r_r / mm, rinfo['method'], rinfo['iters'], rinfo['rel']))
    Rt = np.einsum('nij,nj->ni', Av, X) + tv
    # rig-follow corrected by the body-follow trend of its snug neighbourhood.  R and B can
    # disagree by 2-3cm where the bone map misses the body (Aris's foot is longer and sits
    # differently on its bones than Hina's); any α change across a piece then shears the
    # blend by Δα·|B-R| — a strap tears although B and R are each clean.  R' = R + heat(α·(B-R))
    # / max(heat(α), a0): a normalised, α-weighted low-pass of the disagreement, trusted only
    # where the neighbourhood is snug (a free hem far from any snug part keeps pure R).
    r_c = float(fp.get('rig_correct_mm', 0) or 0) * mm
    if r_c > 0:
        a0 = float(fp.get('rig_correct_trust', 0.5))
        num, i1 = heat_smooth(X, Fw, alpha[:, None] * (B - Rt), 0.5 * r_c * r_c)
        den, _ = heat_smooth(X, Fw, alpha, 0.5 * r_c * r_c)
        corr = num / np.maximum(den, a0)[:, None]
        Rt = Rt + corr
        cn = np.linalg.norm(corr, axis=1)
        log('[fit] rig-follow corrected by snug body trend: heat σ=%.0fmm  |corr| p50 %.1fmm p95 %.1fmm max %.1fmm' %
            (r_c / mm, np.median(cn) / mm, np.percentile(cn, 95) / mm, cn.max() / mm))
    # positions blend with the purely smoothed α (a step in α shears T by Δα·|B-R|);
    # the fit weight keeps the rim-preserving α (a step in weight shears nothing)
    T = alpha_t[:, None] * B + (1.0 - alpha_t[:, None]) * Rt
    wfit = fp['w_loose'] + (fp['w_tight'] - fp['w_loose']) * alpha ** 2

    exempt = np.zeros(N, bool)
    if not fp.get('fix_source_penetration', False):
        exempt = hs_raw < -fp['source_pen_tol_mm'] * mm
    log('[fit] tiers skin/fitted/loose/free = %s   source-penetrating (kept) = %d' %
        (np.bincount(tier, minlength=4).tolist(), int(exempt.sum())))

    if lay is not None:
        # a layered vertex follows its inner layer first, the body only weakly
        wfit[lay[0]] *= float(fp.get('layer_fit_scale', 0.2))
    # ------------------------------------------------------------ stacking (outer stays outside inner)
    stk = _stack_pairs(X, Fw, vobj, face_obj, comp, hs_u, fp, mm, log)

    # ------------------------------------------------------------ system matrix
    _, cw = cotan_weights(X, Fw)
    ke = cw * 0.5 * (stiff[E[:, 0]] + stiff[E[:, 1]])
    rows = [E[:, 0], E[:, 1], E[:, 0], E[:, 1]]
    cols = [E[:, 1], E[:, 0], E[:, 0], E[:, 1]]
    vals = [-ke, -ke, ke, ke]
    rigid_w = np.zeros(N)
    isl_of = -np.ones(N, np.int64)
    for ii, vids in enumerate(islands):
        rigid_w[vids] = fp['rigid_weight']
        isl_of[vids] = ii
    if att is not None:
        ai, hv, hb, ao, aw = att
        J_idx = np.concatenate([ai[:, None], hv], 1)                     # (A,4)
        J_val = np.concatenate([np.ones((len(ai), 1)), -hb], 1)          # (A,4)
        for p in range(4):
            for q in range(4):
                rows.append(J_idx[:, p])
                cols.append(J_idx[:, q])
                vals.append(aw * J_val[:, p] * J_val[:, q])
    base_diag = wfit + rigid_w
    rows.append(np.arange(N)); cols.append(np.arange(N)); vals.append(base_diag)
    A = CSR(N, np.concatenate(rows), np.concatenate(cols), np.concatenate(vals))
    r_, c_, _ = A.triplets()
    dpos = np.nonzero(r_ == c_)[0]
    dpos = dpos[np.argsort(r_[dpos])]
    data0 = A.data.copy()

    # ------------------------------------------------------------ local-global iterations
    x = T.copy()
    Rv = np.repeat(np.eye(3)[None], N, 0)
    sv = sloc.copy()
    dX = X[E[:, 0]] - X[E[:, 1]]
    den = np.zeros(N)
    np.add.at(den, E[:, 0], ke * (dX ** 2).sum(1))
    np.add.at(den, E[:, 1], ke * (dX ** 2).sum(1))
    wcoll = np.zeros(N)
    P = np.zeros((N, 3))
    active = np.zeros(N, bool)
    dst = bodymap.dst_surf.full
    clear_eff = clear_m.copy()
    stack_act = np.zeros(0 if stk is None else len(stk[0]), bool)
    n_stack = 0
    G = np.zeros((N, 3))
    Tc = T
    hist = []
    for it in range(int(fp['iterations'])):
        # local: per-vertex rotation + clamped similarity scale
        dx = x[E[:, 0]] - x[E[:, 1]]
        S = np.zeros((N, 3, 3))
        outer = ke[:, None, None] * np.einsum('ni,nj->nij', dX, dx)
        np.add.at(S, E[:, 0], outer)
        np.add.at(S, E[:, 1], outer)
        Rv = _svd_rot(S)
        num = np.einsum('nij,nji->n', Rv, S)
        s_opt = num / np.maximum(den, 1e-30)
        sv = np.clip(s_opt, s_lo * sloc, s_hi * sloc)
        # rigid islands: one similarity per island (shape matching)
        for ii, vids in enumerate(islands):
            sl = float(np.median(sloc[vids])) if rigid_scale_body else 1.0
            lo, hi = classes['rigid']['scale_min'] * sl, classes['rigid']['scale_max'] * sl
            s_, R_, t_ = _similarity(X[vids], x[vids], lo, hi)
            G[vids] = s_ * X[vids] @ R_.T + t_
            Rv[vids] = R_
            sv[vids] = s_
        # global
        SR = sv[:, None, None] * Rv
        d = 0.5 * np.einsum('nij,nj->ni', SR[E[:, 0]] + SR[E[:, 1]], dX) * ke[:, None]
        b = np.zeros((N, 3))
        np.add.at(b, E[:, 0], d)
        np.add.at(b, E[:, 1], -d)
        b += wfit[:, None] * Tc + rigid_w[:, None] * G + wcoll[:, None] * P
        if att is not None:
            r_att = np.einsum('nij,nj->ni', Rv[hv[np.arange(len(ai)), np.argmax(hb, 1)]], ao) * aw[:, None]
            np.add.at(b, ai, r_att)
            for q in range(3):
                np.add.at(b, hv[:, q], -hb[:, q:q + 1] * r_att)
        A.data[:] = data0
        A.data[dpos] += wcoll
        x_new, info = solve_spd(A, b, x0=x, tol=fp['pcg_tol'], maxiter=int(fp['pcg_maxiter']))
        dv = np.linalg.norm(x_new - x, axis=1)
        imax = int(np.argmax(dv))
        step = float(dv[imax])
        x = x_new
        # collisions with the target body (active set, sticky)
        n_act = 0
        n_poke = 0
        if it + 1 >= int(fp['collision_start']):
            sd, Cc, Nc, _f, _b = dst.signed(x)
            # face-level: raw body vertices poking through garment *triangles* (coarse sock over a
            # finer, fuller thigh) raise the clearance those triangle corners must keep (sticky, capped)
            if fp.get('face_collision', True):
                pv, pa = _body_pokes(x, Fw, bodymap.dst_raw, clear_m, exempt, fp, mm, VN=bodymap.dst_surf.full.VN)
                n_poke = int(len(pa))
                if len(pv):
                    clear_eff[pv] = np.minimum(np.maximum(clear_eff[pv], sd[pv] + pa),
                                               clear_m[pv] + float(fp.get('face_collision_max_mm', 3.0)) * mm)
            need = (sd < clear_eff) & ~exempt
            keep = active & (sd < clear_eff + 1.0 * mm) & ~exempt
            active = need | keep
            P[active] = Cc[active] + clear_eff[active, None] * Nc[active]
            # stacking: the outer layer stays outside the plane of its inner-layer triangle
            if stk is not None:
                sv_, sf_, sb_, ss_, sc_ = stk
                Q = x[sv_].copy()
                Q[active[sv_]] = P[sv_][active[sv_]]
                Tq = x[Fw[sf_]]
                Cq = np.einsum('nk,nki->ni', sb_, Tq)
                nq = np.cross(Tq[:, 1] - Tq[:, 0], Tq[:, 2] - Tq[:, 0])
                nq = ss_[:, None] * nq / np.maximum(np.linalg.norm(nq, axis=1, keepdims=True), 1e-30)
                dq = np.einsum('ij,ij->i', Q - Cq, nq)
                hit = dq < sc_
                keep_s = stack_act & (dq < sc_ + 1.0 * mm)
                stack_act = hit | keep_s
                if stack_act.any():
                    m_ = stack_act
                    Q[m_] += np.maximum(sc_[m_] - dq[m_], 0.0)[:, None] * nq[m_]
                    P[sv_[m_]] = Q[m_]
                    active[sv_[m_]] = True
                n_stack = int(stack_act.sum())
            wcoll = np.where(active, fp['collision_weight'], 0.0)
            # the fit target never aims inside the clearance a corner is being pushed to: body pokes
            # raise a coarse sock's corner clearance (0.4 → 1.5mm), its body-follow target still sits
            # at the source gap, and fit (w_tight) against collision leaves it ~1/7 short — exactly the
            # margin that kept the finer skin from showing between its vertices (specks on the thigh).
            # Weights stay as they are: stiffening the collision instead tears the crotch midline.
            # Coarse cloth only: on a fine gusset squeezed in a narrow crotch the raised targets
            # over-stretch the strip (strain p99 96 → 130%), and fine cloth samples the skin well.
            raised = active & (clear_eff > clear_m + 0.01 * mm) & coarse_v
            Tc = T
            if raised.any():
                dn = np.einsum('ij,ij->i', P[raised] - T[raised], Nc[raised])
                Tc = T.copy()
                Tc[raised] += np.maximum(dn, 0.0)[:, None] * Nc[raised]
            n_act = int(active.sum())
            pen = int(((sd < -0.0) & ~exempt).sum())
        else:
            pen = -1
        step_obj = outfit.obj_names[vobj[imax]]
        hist.append(dict(it=it, step_mm=round(step / mm, 3), step_p99_mm=round(float(np.percentile(dv, 99)) / mm, 3),
                         step_at=step_obj, active=n_act, penetrating=pen, body_pokes=n_poke, stacked=n_stack,
                         solver=info['method'], iters=info['iters'], rel=info['rel']))
        log('[fit] it%02d step max %.3fmm @%s  p99 %.3fmm  collide-active %d  penetrating %s  body-pokes %d  stacked %d  (%s %d it, rel %.1e)' %
            (it, step / mm, step_obj, hist[-1]['step_p99_mm'], n_act, pen, n_poke, n_stack, info['method'], info['iters'], info['rel']))
    # exact rigidity at the end (shape matching projection)
    for vids in islands:
        sl = float(np.median(sloc[vids])) if rigid_scale_body else 1.0
        lo, hi = classes['rigid']['scale_min'] * sl, classes['rigid']['scale_max'] * sl
        s_, R_, t_ = _similarity(X[vids], x[vids], lo, hi)
        x[vids] = s_ * X[vids] @ R_.T + t_
        Rv[vids] = R_
    # surface → cage (offset rotated with the local frame), then un-weld
    cage = x - np.einsum('nij,nj->ni', Rv, off)
    out_V = cage[rep] + (outfit.V - Xc[rep])

    res = FitResult()
    res.__dict__.update(dict(
        rep=rep, X=X, x=x, Fw=Fw, E=E, comp=comp, vcls=vcls, fcls=fcls, islands=islands,
        regions=regions, ids=ids, rw=rw, Rg=Rg, alpha=alpha, alpha0=alpha0, tier=tier,
        h=h, h_tgt=h_tgt, hs_u=hs_u, hs_raw=hs_raw, hu_tgt=hu_tgt, sloc=sloc, T=T, B=B, Rt=Rt, wfit=wfit,
        exempt=exempt, clear=clear_m, clear_eff=clear_eff, Rv=Rv, sv=sv, vobj=vobj, out_V=out_V, history=hist,
        attachments=att, n_attach=n_att, layered=layered, promoted=promoted, long_rigid=long_rigid, seconds=time.time() - t0, face_obj=face_obj,
        obj_names=list(outfit.obj_names)))
    log('[fit] done in %.1fs' % res.seconds)
    return res


def _attachments(X, Fw, comp, islands, fp, mm, log):
    """Small pieces (rigid islands + compact components: bbox ≤ attach_small_mm
    and area ≤ attach_small_area × largest) are tied to the nearest host
    surface within attach_mm, keeping their offset (rotated with the host).
    Buttons stay on the jacket, metal on the belt.  A host is any piece that is
    not small, or a *larger* small piece: a decal on a pendant rides the pendant,
    which rides the skirt — tying the decal straight to the skirt lets the
    pendant (a rigid island, free to tilt) slide out from under it.  The strict
    size order means no cycles; chains propagate through the joint solve."""
    d_m = float(fp.get('attach_mm', 0) or 0) * mm
    if d_m <= 0 or comp.max() == 0:
        return None
    _, fa = face_normals(X, Fw)
    fcomp = comp[Fw[:, 0]]
    nc = comp.max() + 1
    area = np.bincount(fcomp, weights=fa, minlength=nc)
    lo = np.full((nc, 3), np.inf)
    hi = np.full((nc, 3), -np.inf)
    np.minimum.at(lo, comp, X)
    np.maximum.at(hi, comp, X)
    diag = np.linalg.norm(hi - lo, axis=1)
    # small = compact *and* tiny in area: a whole sock or the coat is never "small"
    small = (area < float(fp.get('attach_small_area', 0.02)) * area.max()) & \
            (diag <= float(fp.get('attach_small_mm', 80.0)) * mm)
    for vids in islands:
        small[comp[vids[0]]] = True
    if not small.any() or small[fcomp].all():
        return None
    rank = np.empty(nc, np.int64)
    rank[np.lexsort((np.arange(nc), area))] = np.arange(nc)          # strict size order
    used = np.zeros(len(X), bool)
    used[Fw.ravel()] = True
    flo = X[Fw].min(1)
    fhi = X[Fw].max(1)
    host_ok = ~small[fcomp]
    out = []
    for c in np.nonzero(small)[0]:
        vv = np.nonzero((comp == c) & used)[0]
        if not len(vv):
            continue
        blo, bhi = X[vv].min(0) - d_m, X[vv].max(0) + d_m
        cand = np.nonzero((host_ok | (rank[fcomp] > rank[c])) & (fcomp != c) &
                          np.all(fhi >= blo, 1) & np.all(flo <= bhi, 1))[0]
        if not len(cand):
            continue
        _C, fid, bary, dist = Surface(X, Fw, faces=cand).nearest(X[vv])
        ok = (fid >= 0) & (dist <= d_m)
        if ok.any():
            out.append((vv[ok], Fw[fid[ok]], bary[ok]))
    if not out:
        return None
    ai = np.concatenate([o[0] for o in out])
    hv = np.concatenate([o[1] for o in out], 0)
    hb = np.concatenate([o[2] for o in out], 0)
    ao = X[ai] - np.einsum('nk,nki->ni', hb, X[hv])
    aw = np.full(len(ai), float(fp['attach_weight']))
    log('[fit] attachments: %d vertices of %d small components tied to hosts (≤%.1fmm)' %
        (len(ai), len(np.unique(comp[ai])), d_m / mm))
    return ai, hv, hb, ao, aw


def _outer_hosts(X, Fw, vobj, face_obj, comp, mv_all, d_m, valid):
    """Nearest valid point on *another* garment surface for the vertices mv_all,
    within d_m.

    "Another" = a face of another object, or of another connected component of
    the same object: a shoe's strap and buckle are separate shells of the shoe
    mesh lying on its vamp, a jacket's collar on its body.  Without the second
    case a strap can only find the sock under the shoe, ~7 mm away, and falls
    back to following the body — it crumples on the instep.
    valid(mv, C, fid, bary) → bool mask decides whether a candidate host point
    qualifies; per vertex the nearer qualifying candidate of the two searches
    wins, so a sibling shell that does not qualify (a coincident back sheet)
    never hides a qualifying inner garment.
    Returns (mv, C, fid, bary, dist) or None; fid indexes Fw."""
    fcomp = comp[Fw[:, 0]]
    flo = X[Fw].min(1)
    fhi = X[Fw].max(1)
    keep = []

    def take(best, ix, mv, hit):
        C2, f2, b2, d2 = hit
        ok = (f2 >= 0) & (d2 <= d_m)
        if ok.any():
            ok[ok] = valid(mv[ok], C2[ok], f2[ok], b2[ok])
        better = ok & (d2 < best[3][ix])
        if better.any():
            j = ix[better]
            best[0][j], best[1][j], best[2][j], best[3][j] = C2[better], f2[better], b2[better], d2[better]

    for oi in np.unique(vobj[mv_all]):
        mv = mv_all[vobj[mv_all] == oi]
        of = face_obj == oi
        best = (np.full((len(mv), 3), np.nan), -np.ones(len(mv), np.int64), np.zeros((len(mv), 3)),
                np.full(len(mv), np.inf))
        hf = np.nonzero(~of)[0]
        if len(hf):
            take(best, np.arange(len(mv)), mv, Surface(X, Fw, faces=hf).nearest(X[mv]))
        if len(np.unique(fcomp[of])) > 1:
            for c in np.unique(comp[mv]):
                sel = np.nonzero(comp[mv] == c)[0]
                lo = X[mv[sel]].min(0) - d_m
                hi = X[mv[sel]].max(0) + d_m
                cand = np.nonzero(of & (fcomp != c) & np.all(fhi >= lo, 1) & np.all(flo <= hi, 1))[0]
                if len(cand):
                    take(best, sel, mv[sel], Surface(X, Fw, faces=cand).nearest(X[mv[sel]]))
        ok = best[1] >= 0
        if ok.any():
            keep.append((mv[ok],) + tuple(b[ok] for b in best))
    if not keep:
        return None
    return tuple(np.concatenate([k[i] for k in keep], 0) for i in range(5))


def _layers(X, Fw, vobj, face_obj, comp, hs_u, att, fp, mm, log):
    """Layer binding: a vertex lying just outside *another* garment surface (within
    layer_mm along its normal; another object, or another shell of the same
    object) and farther from the body than it rides on it — chain on skirt, pouch
    on belt, coat lining on jacket, strap on the shoe's vamp.  It is tied to its
    spot on the inner layer (offset rotated with the host), so the outer layer
    neither sinks into nor floats off the inner one when the inner one is pushed
    out by a fuller body.  Returns the attachment tuple format."""
    d_m = float(fp.get('layer_mm', 0) or 0) * mm
    if d_m <= 0:
        return None
    taken = np.zeros(len(X), bool)
    if att is not None:
        taken[att[0]] = True
    used = np.zeros(len(X), bool)
    used[Fw.ravel()] = True
    VN = vertex_normals(X, Fw)

    def valid(mv, C, fid, bary):
        nh = np.einsum('nk,nki->ni', bary, VN[Fw[fid]])
        nh /= np.maximum(np.linalg.norm(nh, axis=1, keepdims=True), 1e-30)
        side = np.einsum('ij,ij->i', X[mv] - C, nh)
        h_host = np.einsum('nk,nk->n', bary, hs_u[Fw[fid]])
        # outside the host (or touching it) and farther from the body than the host point
        return (side >= -0.5 * mm) & (hs_u[mv] > h_host + 0.3 * mm)

    hit = _outer_hosts(X, Fw, vobj, face_obj, comp, np.nonzero(used & ~taken)[0], d_m, valid)
    if hit is None:
        return None
    ai, _C, fid, hb, _d = hit
    hv = Fw[fid]
    ao = X[ai] - np.einsum('nk,nki->ni', hb, X[hv])
    aw = np.full(len(ai), float(fp.get('layer_weight', 8.0)))
    log('[fit] layers: %d vertices ride on an inner garment (≤%.1fmm)' % (len(ai), d_m / mm))
    return ai, hv, hb, ao, aw


def _plane_side(X, Fw, mv, C, fid):
    T = X[Fw[fid]]
    nf = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    nf /= np.maximum(np.linalg.norm(nf, axis=1, keepdims=True), 1e-30)
    return np.einsum('ij,ij->i', X[mv] - C, nf)


def _stack_pairs(X, Fw, vobj, face_obj, comp, hs_u, fp, mm, log):
    """Stacking: a vertex that in the source lies *outside* another garment surface
    within stack_mm (and farther from the body than it) must stay outside that
    triangle in the result — a roomy toe cap over a sock, a coat over the jacket,
    a strap over its shoe.  Body collision alone lets a loose outer layer settle
    onto the skin, through the tight inner layer, losing the design room.
    One-sided: only the outer moves.
    Returns (verts, host faces, bary, side sign, clearance) or None."""
    d_m = float(fp.get('stack_mm', 0) or 0) * mm
    if d_m <= 0:
        return None
    c_m = float(fp.get('stack_clear_mm', 0.4)) * mm
    used = np.zeros(len(X), bool)
    used[Fw.ravel()] = True

    def valid(mv, C, fid, bary):
        h_host = np.einsum('nk,nk->n', bary, hs_u[Fw[fid]])
        # outer: farther from the body than the host point, and clearly off its plane
        return (hs_u[mv] > h_host + 0.3 * mm) & (np.abs(_plane_side(X, Fw, mv, C, fid)) > 0.05 * mm)

    hit = _outer_hosts(X, Fw, vobj, face_obj, comp, np.nonzero(used)[0], d_m, valid)
    if hit is None:
        return None
    mv, C, fid, bary, _d = hit
    side = _plane_side(X, Fw, mv, C, fid)
    res = (mv, fid, bary, np.sign(side), np.minimum(c_m, np.abs(side)))
    log('[fit] stacking: %d vertices kept outside an inner garment (≤%.0fmm in the source)' % (len(res[0]), d_m / mm))
    return res


def body_pokes(x, Fw, body, clear_v, exempt, max_d, normal_dot=0.3, VN=None, centroid_edge=0.0):
    """Raw body vertices that are outside a garment triangle (or within its clearance).

    Vertex-only collision misses the skin bulging *between* the corners of a
    coarse garment triangle.  For every body vertex near the garment: closest
    garment point, garment normal oriented by the body normal, poke =
    (v − c)·n + clearance.  Points nearest to an open garment edge (sock top,
    cuff) are skipped, as are edge-on triangles.
    VN: the body's *cloth-facing* (envelope) vertex normals.  The raw normals inside
    a slit or on the rim of an opening point sideways; orienting the garment by them
    turns a vertex deep inside the slit into a false poke (cloth pumped into lumps).
    Returns (body sample ids — vertex id, or -1-face for a centroid —, garment face ids,
    bary, poke depth, oriented normal).
    """
    Vb = body.V
    VNb = body.VN if VN is None else VN
    used = np.zeros(len(Vb), bool)
    Fb = body.F[body.fids]
    used[Fb.ravel()] = True
    bi = np.nonzero(used)[0]
    # body vertices + face centroids: between its own vertices a body face can still cut a coarse
    # garment triangle by a hair (a 0.02mm margin z-fights into skin specks on a stocking);
    # centroid samples get id -1 - face index
    P, NP = Vb[bi], VNb[bi]
    if centroid_edge > 0:
        P = np.concatenate([P, Vb[Fb].mean(1)], 0)
        NP = np.concatenate([NP, VNb[Fb].mean(1)], 0)
        bi = np.concatenate([bi, -1 - np.arange(len(Fb))])
    gs = Surface(x, Fw)
    C, fid, bary, dist = gs.nearest(P)
    ok = (fid >= 0) & (dist < max_d)
    bi, P, NP, C, fid, bary = bi[ok], P[ok], NP[ok], C[ok], fid[ok], bary[ok]
    T = Fw[fid]
    # a centroid sample only counts under a *coarse* garment triangle: its chord cuts into a curved
    # body by ~L²/8R (L=10mm over a 60mm thigh ≈ 0.2mm, half the clearance; L=2mm ≈ 0.008mm).
    # Under fine cloth (gusset, glove fingers) vertices sample enough, and centroids in a crease
    # only raise conflicting clearances on both walls.
    cen = bi < 0
    if cen.any() and centroid_edge > 0:
        Tg = x[Fw[fid[cen]]]
        L = np.linalg.norm(Tg - np.roll(Tg, 1, axis=1), axis=2).max(1)
        keep = np.ones(len(bi), bool)
        keep[cen] = L > centroid_edge
        bi, P, NP, C, fid, bary, T = bi[keep], P[keep], NP[keep], C[keep], fid[keep], bary[keep], T[keep]
    support = bary > 1e-4
    on_rim = np.all(gs.rim[T] | ~support, axis=1)
    ng = gs.normal_at(fid, bary)
    nb = NP
    dot = np.einsum('ij,ij->i', ng, nb)
    ng = ng * np.where(dot < 0, -1.0, 1.0)[:, None]
    cl = np.einsum('nk,nk->n', bary, clear_v[T])
    poke = np.einsum('ij,ij->i', P - C, ng) + cl
    sel = (poke > 0) & ~on_rim & (np.abs(dot) > normal_dot) & ~exempt[T].any(1)
    return bi[sel], fid[sel], bary[sel], poke[sel], ng[sel]


def _body_pokes(x, Fw, body, clear_v, exempt, fp, mm, VN=None):
    """Per garment vertex: the extra outward distance needed so no body vertex pokes
    through the triangles around it (max over the pokes it supports)."""
    _bi, fid, bary, poke, _n = body_pokes(x, Fw, body, clear_v, exempt,
                                          float(fp.get('face_collision_search_mm', 6.0)) * mm, VN=VN,
                                          centroid_edge=float(fp.get('coarse_cloth_mm', 0) or 0) * mm)
    if len(poke) == 0:
        return np.zeros(0, np.int64), np.zeros(0)
    T = Fw[fid]
    acc = np.zeros(len(x))
    for k in range(3):
        m = bary[:, k] > 0.05
        np.maximum.at(acc, T[m, k], poke[m])
    v = np.nonzero(acc > 0)[0]
    return v, acc[v]
