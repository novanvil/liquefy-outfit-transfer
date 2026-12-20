# 用途: 源素体 → 新素体 对应场。
#       ① 骨架「摆动」相似变换（同名骨：缩放=骨长比，旋转=骨向最小旋转，不吃 roll 约定差异）
#       ② 用蒙皮权重做 LBS 得初值（新骨架 rest 当作源骨架的一个「姿势」）
#       ③ 按部位受限投影到新素体表面 + 位移矢量场扩散（初值）
#       ④ ARAP + 点到面 非刚性配准（NICP，GOAL4 G2）——防最近点直投在凹处塌缩/翻面
# 运行: 被 tailor.fit import
import re
import numpy as np
from .arap import folded_faces, register, unfold
from .mesh import cap_crevices, edges_of, envelope, fill_holes, rotation_between, smooth_field, vertex_normals
from .query import Surface, crevice_faces
from .regions import RegionMap, RegionSurfaces, bone_regions, group_matrix, top_regions


class Rig:
    """Rest skeleton in world space: names, heads, tails, parents."""

    def __init__(self, names, heads, tails, parents):
        self.names = list(names)
        self.index = {n: i for i, n in enumerate(self.names)}
        self.heads = np.asarray(heads, np.float64).reshape(-1, 3)
        self.tails = np.asarray(tails, np.float64).reshape(-1, 3)
        self.parents = dict(parents)

    @classmethod
    def from_dicts(cls, bones):
        return cls([b['name'] for b in bones], [b['head'] for b in bones],
                   [b['tail'] for b in bones], {b['name']: b.get('parent') for b in bones})


def _procrustes(P, Q, w=None, scale=True):
    """Weighted similarity (s,R,t) minimising Σ w‖s R p + t − q‖²."""
    w = np.ones(len(P)) if w is None else np.asarray(w, np.float64)
    ws = max(w.sum(), 1e-30)
    mp = (w[:, None] * P).sum(0) / ws
    mq = (w[:, None] * Q).sum(0) / ws
    Pc, Qc = P - mp, Q - mq
    H = (w[:, None, None] * np.einsum('ni,nj->nij', Pc, Qc)).sum(0)
    U, S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1.0, 1.0, d])
    R = Vt.T @ D @ U.T
    s = (S * np.diag(D)).sum() / max((w * (Pc ** 2).sum(1)).sum(), 1e-30) if scale else 1.0
    t = mq - s * R @ mp
    return s, R, t


class BoneTransforms:
    """Per-source-bone affine map x' = A x + t from source rest to target rest.

    Swing-only rotation (bone direction to bone direction) so a different
    roll convention between rigs can never twist a sleeve.  Bones missing in
    the target (physics bones: skirt, tail, wings) inherit their nearest
    mapped ancestor's transform; nothing mapped → global similarity.
    """

    def __init__(self, src, dst, min_len=0.004, s_clamp=(0.75, 1.35), consistency=(0.02, 0.25), trusted=None):
        self.names = src.names
        K = len(src.names)
        A = np.zeros((K, 3, 3))
        t = np.zeros((K, 3))
        s = np.ones(K)
        mapped = np.zeros(K, bool)
        common = [n for n in src.names if n in dst.index]
        hs = np.array([src.heads[src.index[n]] for n in common]) if common else np.zeros((0, 3))
        hd = np.array([dst.heads[dst.index[n]] for n in common]) if common else np.zeros((0, 3))
        if len(common) >= 3:
            gs, gR, gt = _procrustes(hs, hd)
        else:
            gs, gR, gt = 1.0, np.eye(3), (hd - hs).mean(0) if len(common) else np.zeros(3)
        self.global_ = (gs * gR, gt)
        chain = _chain_vectors(src, dst, min_len)
        self.n_chain = 0
        for i, n in enumerate(src.names):
            j = dst.index.get(n)
            if j is None:
                continue
            if n in chain:          # joint → next joint (MMD D-bones: display tails point straight up)
                ds, dd = chain[n]
                self.n_chain += 1
            else:
                ds = src.tails[i] - src.heads[i]
                dd = dst.tails[j] - dst.heads[j]
            ls, ld = np.linalg.norm(ds), np.linalg.norm(dd)
            if ls >= min_len and ld >= min_len:
                si = float(np.clip(ld / ls, *s_clamp))
                R = rotation_between(ds[None], dd[None])[0]
                A[i] = si * R
                s[i] = si
                mapped[i] = True
            else:
                A[i] = gs * gR      # tiny helper bone: global scale/rotation …
                s[i] = gs
                mapped[i] = True
            t[i] = dst.heads[j] - A[i] @ src.heads[i]   # … but its head lands exactly
        # same name, different bone: a costume bone of the target (Aris' own ヘイロー/スカート) whose head
        # is far from where its parent's map puts it is not the source's bone → take the parent's map
        self.inconsistent = []
        if consistency is not None and trusted is not None:
            # joint helpers sharing a trusted bone's head in both rigs (足/腰キャンセル/_shadow_ ≡ 足D) are trusted too
            tl = [n for n in trusted if n in src.index and n in dst.index]
            if tl:
                Ts = np.array([src.heads[src.index[n]] for n in tl])
                Td = np.array([dst.heads[dst.index[n]] for n in tl])
                extra = set()
                for n in common:
                    ds_ = np.linalg.norm(Ts - src.heads[src.index[n]], axis=1)
                    dd_ = np.linalg.norm(Td - dst.heads[dst.index[n]], axis=1)
                    if np.any((ds_ < 1e-3) & (dd_ < 1e-3)):
                        extra.add(n)
                trusted = set(trusted) | extra
        if consistency is not None:
            a_tol, r_tol = consistency
            depth = {}

            def dep(n, k=0):
                if n not in depth:
                    p = src.parents.get(n)
                    depth[n] = 0 if (p is None or p not in src.index or k > 256) else dep(p, k + 1) + 1
                return depth[n]
            for i in sorted(range(K), key=lambda q: dep(src.names[q])):
                n = src.names[i]
                if not mapped[i] or n not in dst.index or (trusted is not None and n in trusted):
                    continue
                cur, hops = src.parents.get(n), 0
                while cur is not None and (cur not in src.index or not mapped[src.index[cur]]) and hops < 64:
                    cur, hops = src.parents.get(cur), hops + 1
                if cur is None or cur not in src.index:
                    continue
                k = src.index[cur]
                pred = A[k] @ src.heads[i] + t[k]
                err = float(np.linalg.norm(pred - dst.heads[dst.index[n]]))
                ref = float(np.linalg.norm(src.heads[i] - src.heads[k]))
                if err > max(a_tol, r_tol * ref):
                    A[i], t[i], s[i] = A[k], t[k], s[k]
                    self.inconsistent.append((n, round(err * 1e3, 1)))
        # inherit for unmapped bones
        inherited = 0
        for i, n in enumerate(src.names):
            if mapped[i]:
                continue
            cur, hops = n, 0
            while cur is not None and hops < 64:
                cur = src.parents.get(cur)
                hops += 1
                k = src.index.get(cur) if cur is not None else None
                if k is not None and mapped[k] and dst.index.get(cur) is not None:
                    A[i], t[i], s[i] = A[k], t[k], s[k]
                    inherited += 1
                    break
            else:
                A[i], t[i], s[i] = gs * gR, gt, gs
        for i in range(K):
            if not np.any(A[i]):
                A[i], t[i], s[i] = gs * gR, gt, gs
        # twist bones carry their limb's map: their rest heads sit at different fractions of the
        # forearm/upper arm per rig (Hina 手捩 ≈ 70 %, Aris ≈ 55 %) → own map would slide the sleeve
        self.n_twist = 0
        for i, n in enumerate(src.names):
            if not is_twist(n):
                continue
            cur, hops = src.parents.get(n), 0
            while cur is not None and is_twist(cur) and hops < 16:
                cur, hops = src.parents.get(cur), hops + 1
            k = src.index.get(cur) if cur is not None else None
            if k is not None:
                A[i], t[i], s[i] = A[k], t[k], s[k]
                self.n_twist += 1
        self.A, self.t, self.s = A, t, s
        self.n_common = len(common)
        self.n_inherited = inherited

    def lbs(self, P, W_idx, W_val):
        """Linear blend of bone maps; rows without weights use the global map.
        Returns (P', local_scale)."""
        P = np.asarray(P, np.float64)
        out = np.zeros_like(P)
        sc = np.zeros(len(P))
        wsum = np.zeros(len(P))
        for k in range(W_idx.shape[1]):
            ok = W_idx[:, k] >= 0
            if not ok.any():
                continue
            b = W_idx[ok, k]
            w = W_val[ok, k]
            out[ok] += w[:, None] * (np.einsum('nij,nj->ni', self.A[b], P[ok]) + self.t[b])
            sc[ok] += w * self.s[b]
            wsum[ok] += w
        good = wsum > 1e-9
        out[good] /= wsum[good, None]
        sc[good] /= wsum[good]
        GA, Gt = self.global_
        out[~good] = P[~good] @ GA.T + Gt
        sc[~good] = np.cbrt(abs(np.linalg.det(GA)))
        return out, sc

    def blend_maps(self, W_idx, W_val):
        """Per-vertex blended affine map (A_v, t_v) with lbs(P) = A_v·P + t_v.
        It is linear in the weights, so smoothing it over a mesh is exactly
        smoothing the skin weights; rows without weights get the global map."""
        n = len(W_idx)
        A = np.zeros((n, 3, 3))
        t = np.zeros((n, 3))
        wsum = np.zeros(n)
        for k in range(W_idx.shape[1]):
            ok = W_idx[:, k] >= 0
            if not ok.any():
                continue
            b = W_idx[ok, k]
            w = W_val[ok, k]
            A[ok] += w[:, None, None] * self.A[b]
            t[ok] += w[:, None] * self.t[b]
            wsum[ok] += w
        good = wsum > 1e-9
        A[good] /= wsum[good, None, None]
        t[good] /= wsum[good, None]
        GA, Gt = self.global_
        A[~good] = GA
        t[~good] = Gt
        return A, t

    def map_frames(self, names, heads, tails, zaxes, shift=None):
        """Carry source bone frames to the target: head/tail through the bone's own map
        (inherited from its nearest mapped ancestor for source-only bones), the roll axis
        through its linear part, re-orthogonalised against the new bone axis.
        shift (k,3): extra translation per bone — the mean residual between where the
        fitted cloth bound to that bone actually went and where the map predicts it.
        Returns (heads', tails', zaxes') in world space."""
        ix = np.array([self.names.index(n) for n in names], np.int64)
        H = np.asarray(heads, np.float64).reshape(-1, 3)
        T = np.asarray(tails, np.float64).reshape(-1, 3)
        Z = np.asarray(zaxes, np.float64).reshape(-1, 3)
        A, t = self.A[ix], self.t[ix]
        d = np.zeros_like(H) if shift is None else np.asarray(shift, np.float64).reshape(-1, 3)
        H2 = np.einsum('nij,nj->ni', A, H) + t + d
        T2 = np.einsum('nij,nj->ni', A, T) + t + d
        Z2 = np.einsum('nij,nj->ni', A, Z)
        y = T2 - H2
        y /= np.maximum(np.linalg.norm(y, axis=1, keepdims=True), 1e-30)
        Z2 = Z2 - np.einsum('ij,ij->i', Z2, y)[:, None] * y
        Z2 /= np.maximum(np.linalg.norm(Z2, axis=1, keepdims=True), 1e-30)
        return H2, T2, Z2


def _chain_vectors(src, dst, min_len, tie=0.5):
    """Bone vector = head → head of its chain child, where that child is clear.

    A bone's tail is often display-only (MMD 足D/ひざD/足首D tails point straight
    up, IK targets, helper bones), but the joint positions are what the limb
    geometry follows.  Measured on Hina→Aris: tail-based 足D scale 1.064 vs real
    hip→knee ratio 1.14 → a ×2 stretch band above the knee.
    The chain child is the common child (≥ min_len away) carrying the largest
    subtree — helpers (ひざ補助, _shadow_/_dummy_) are leaves.  A near tie between
    different joints (下半身 → two legs, 手首 → five fingers) keeps the tail.
    """
    kids = {}
    for c, p in src.parents.items():
        if p is not None and c in dst.index and p in dst.index:
            kids.setdefault(p, []).append(c)
    size = {}

    def sub(n, depth=0):
        if n not in size:
            size[n] = 1 + (sum(sub(c, depth + 1) for c in kids.get(n, [])) if depth < 256 else 0)
        return size[n]
    out = {}
    for p, cs in kids.items():
        hs0, hd0 = src.heads[src.index[p]], dst.heads[dst.index[p]]
        cs = [c for c in cs if np.linalg.norm(src.heads[src.index[c]] - hs0) >= min_len
              and np.linalg.norm(dst.heads[dst.index[c]] - hd0) >= min_len]
        if not cs:
            continue
        cs.sort(key=lambda c: -sub(c))
        best = cs[0]
        if len(cs) > 1 and sub(cs[1]) >= tie * sub(best) and \
                np.linalg.norm(src.heads[src.index[cs[1]]] - src.heads[src.index[best]]) > min_len:
            continue
        # twist bones (腕捩/手捩) sit mid-limb at rig-specific fractions: walk through to the next joint
        hops = 0
        while is_twist(best) and kids.get(best) and hops < 8:
            best = max(kids[best], key=sub)
            hops += 1
        if is_twist(best):
            continue
        out[p] = (src.heads[src.index[best]] - hs0, dst.heads[dst.index[best]] - hd0)
    return out


_TWIST = re.compile(r'捩|twist', re.I)


def is_twist(name):
    return bool(_TWIST.search(name or ''))


class BodyData:
    """A body in rest pose: triangles, top-k skin weights (bone ids into the
    body's own rig name list), and a face mask (False = excluded, e.g. 内蔵)."""

    def __init__(self, V, F, W_idx, W_val, bone_names, face_mask=None, name='', V_reg=None):
        self.V = np.asarray(V, np.float64)
        # optional second key state of the same mesh used only for registration (anatomy vs anatomy),
        # e.g. Hina's feet with the shoe key off; binding still uses V (what the outfit was made on)
        self.V_reg = self.V if V_reg is None else np.asarray(V_reg, np.float64)
        self.F = np.asarray(F, np.int64)
        self.W_idx = np.asarray(W_idx, np.int64)
        self.W_val = np.asarray(W_val, np.float64)
        self.bone_names = list(bone_names)
        self.face_mask = np.ones(len(self.F), bool) if face_mask is None else np.asarray(face_mask, bool)
        self.name = name


class BodyMap:
    """Correspondence C: source body vertex → point (and normal) on the target body.

    Zs: smoothed, pre-projection map (low frequency: what loose cloth follows)
    Zp: projected onto the target surface (what second-skin cloth follows)
    Np: target normal at Zp;  scale: local LBS scale (bone length ratio)
    """

    def __init__(self, src, dst, src_rig, dst_rig, prof, log=print):
        cp = prof['correspondence']
        self.src, self.dst, self.prof = src, dst, prof
        # bones that skin *both* bodies are body joints: trusted even where proportions differ;
        # every other same-named bone (halo, hair, skirt, tail…) must prove it sits in the same place
        self.xf = BoneTransforms(src_rig, dst_rig, trusted=_skinning_bones(src) & _skinning_bones(dst))
        # region vocabulary shared by both bodies
        breg = bone_regions(src_rig.names, src_rig.parents)
        breg_d = bone_regions(dst_rig.names, dst_rig.parents)
        self.bone_region_src, self.bone_region_dst = breg, breg_d
        self.regions = RegionMap(sorted({r for r in list(breg.values()) + list(breg_d.values())
                                         if r and r != 'internal'}))
        self.Rs, self.src_weighted = self.regions.weights(src.W_idx, src.W_val, src.bone_names, breg)
        self.Rd, _ = self.regions.weights(dst.W_idx, dst.W_val, dst.bone_names, breg_d)
        thr, rings = cp['region_threshold'], cp['region_rings']
        bp = prof['body']
        imax = float(bp.get('inside_max_mm', 60.0)) * 1e-3
        # raw bodies: true penetration / true source defects only
        self.src_raw = Surface(src.V, src.F, faces=np.nonzero(src.face_mask)[0], inside_max=imax)
        self.dst_raw = Surface(dst.V, dst.F, faces=np.nonzero(dst.face_mask)[0], inside_max=imax)
        # cloth-bridge envelopes: what garments bind to, follow and collide with
        # crevices (slit, pressed toes, deep cleft): cloth spans them.  They are *capped* — the
        # walls flatten into a membrane across the opening — not cut out: a hole's two lips would
        # attract every nearest-point query and a narrow gusset over a slit would collapse onto
        # them.  Raw surfaces keep the true geometry.
        # small holes left by cut-away internals (a zero-width slit, an opening) are zipped shut
        # for the cloth-facing surfaces: next to a hole a crease is a convex cliff to every
        # mesh operator and never fills; the raw surfaces keep the holes.
        hmax = float(bp.get('fill_holes_max_mm', 0) or 0) * 1e-3
        Fcs, self.gmask_src, nfs = _cloth_faces(src, hmax)
        Fcd, self.gmask_dst, nfd = _cloth_faces(dst, hmax)
        self.Fc_src, self.Fc_dst = Fcs, Fcd
        log('[body] holes ≤%.0fmm perimeter zipped shut (cloth surfaces): src %d loops / %d faces | dst %d / %d' %
            (hmax * 1e3, nfs, len(Fcs) - len(src.F), nfd, len(Fcd) - len(dst.F)))
        cmm = float(bp.get('crevice_mm', 0) or 0) * 1e-3
        crings = int(bp.get('crevice_cap_rings', 1))
        gs, gd = self.gmask_src, self.gmask_dst
        cs = crevice_faces(src.V, Fcs, gs, cmm)
        cd = crevice_faces(dst.V, Fcd, gd, cmm)
        cs_reg = cs if src.V_reg is src.V else crevice_faces(src.V_reg, Fcs, gs, cmm)
        Fs_m, Fd_m = Fcs[gs], Fcd[gd]
        src_reg_raw = self.src_raw if src.V_reg is src.V else \
            Surface(src.V_reg, src.F, faces=np.nonzero(src.face_mask)[0], inside_max=imax)
        Cs_V, ms = cap_crevices(src.V, Fs_m, cs[gs], crings, lift=_lifter(self.src_raw))
        Cd_V, md = cap_crevices(dst.V, Fd_m, cd[gd], crings, lift=_lifter(self.dst_raw))
        Cs_Vr = Cs_V if src.V_reg is src.V else \
            cap_crevices(src.V_reg, Fs_m, cs_reg[gs], crings, lift=_lifter(src_reg_raw))[0]
        self.crevice_src, self.crevice_dst = ms, md
        log('[body] crevices (≤%.1fmm wall-to-wall) capped: src %d faces / %d verts moved (max %.1fmm) | '
            'dst %d / %d (max %.1fmm)' % (cmm * 1e3, int(cs.sum()), int(ms.sum()),
                                          np.linalg.norm(Cs_V - src.V, axis=1).max() * 1e3,
                                          int(cd.sum()), int(md.sum()),
                                          np.linalg.norm(Cd_V - dst.V, axis=1).max() * 1e3))
        em = float(bp.get('envelope_max_mm', 0) or 0) * 1e-3
        er = int(bp.get('envelope_rounds', 300))
        self.Vs, offs, rs = envelope(Cs_V, Fs_m, em, max_rounds=er)
        self.Vd, offd, rd = envelope(Cd_V, Fd_m, em, max_rounds=er)
        self.Vs_reg = self.Vs if src.V_reg is src.V else envelope(Cs_Vr, Fs_m, em, max_rounds=er)[0]
        offs = np.linalg.norm(self.Vs - src.V, axis=1)
        offd = np.linalg.norm(self.Vd - dst.V, axis=1)
        self.env_off_src, self.env_off_dst = offs, offd
        log('[body] envelope cap=%.0fmm: src filled %d verts >1mm (max %.1fmm, %d rounds) | dst %d (max %.1fmm, %d rounds)' %
            (em * 1e3, int((offs > 1e-3).sum()), offs.max() * 1e3, rs, int((offd > 1e-3).sum()), offd.max() * 1e3, rd))
        self.src_surf = RegionSurfaces(self.Vs, Fcs, self.Rs, self.regions, self.gmask_src, thr, rings, inside_max=imax)
        self.dst_surf = RegionSurfaces(self.Vd, Fcd, self.Rd, self.regions, self.gmask_dst, thr, rings, inside_max=imax)
        # limb groups (leg.L / arm.R / torso.C / head.C): what nearest-point queries are restricted to
        gnames, self.Gmat = group_matrix(self.regions.names)
        self.groups = RegionMap(gnames)
        self.Gs, self.Gd = self.Rs @ self.Gmat, self.Rd @ self.Gmat
        self.src_grp = RegionSurfaces(self.Vs, Fcs, self.Gs, self.groups, self.gmask_src, thr, rings, inside_max=imax)
        self.dst_grp = RegionSurfaces(self.Vd, Fcd, self.Gd, self.groups, self.gmask_dst, thr, rings, inside_max=imax)
        # src body weights are indices into src.bone_names; re-index into the rig list
        W_idx = _reindex(src.W_idx, src.bone_names, self.xf.names)
        X = self.Vs_reg
        Y, self.scale = self.xf.lbs(X, W_idx, src.W_val)
        self.Y0 = Y.copy()
        n = len(X)
        used = np.zeros(n, bool)
        used[Fs_m.ravel()] = True
        E = edges_of(Fs_m)
        ids, w = top_regions(self.Gs, cp['top_regions'], cp['min_region_weight'])
        self.ids, self.w = ids, w
        log('[corr] bones common=%d (joint-chain vectors %d, twist→limb %d) inherited=%d  LBS scale p50=%.3f' %
            (self.xf.n_common, self.xf.n_chain, self.xf.n_twist, self.xf.n_inherited, float(np.median(self.scale))))
        if self.xf.inconsistent:
            log('[corr] 同名异骨（按父骨映射）%d: %s' % (len(self.xf.inconsistent),
                ', '.join('%s(%.0fmm)' % (n, e) for n, e in self.xf.inconsistent[:12]) +
                (' …' if len(self.xf.inconsistent) > 12 else '')))
        Fm = Fs_m
        nb0 = int(folded_faces(X, Y, Fm).sum())
        Y, reg_u, left = unfold(X, Fm, Y)
        log('[corr] LBS init folds %d → %d (harmonic re-fill of %d verts)' % (nb0, left, int(reg_u.sum())))
        for it in range(int(cp['iterations'])):
            Z = self._project(Y, ids, w)
            U = Z - X
            dev = np.linalg.norm(Z - Y, axis=1)[used]
            U = smooth_field(n, E, U, cp['smooth_rounds'], cp['smooth_lambda'], pin=~used)
            Y = X + U
            log('[corr] it%d  |proj-Y| p50/p95/max = %.2f/%.2f/%.2f mm' %
                (it, *np.percentile(dev, [50, 95, 100]) * 1000))
        self.Zs = Y
        nb0 = int(folded_faces(X, Y, Fm).sum())
        Y, reg_u, left = unfold(X, Fm, Y)
        log('[corr] projected init folds %d → %d (harmonic re-fill of %d verts)' % (nb0, left, int(reg_u.sum())))
        # ④ non-rigid registration (ARAP + point-to-plane, annealed): nearest-point landing alone
        #    collapses concave areas (crotch, toe/finger gaps, thigh root) → folded correspondence.
        full = self.dst_surf.full

        def project(Yq):
            Zb = self._project(Yq, ids, w)
            C, fid, bary, _ = full.nearest(Zb)
            return C, full.normal_at(fid, bary), ~full.on_rim(fid, bary)
        self.Yr, self.register_history = register(X, Fm, Y, used, project, self.scale, cp, log=log)
        # final landing along the target normal only (point-to-plane): a nearest-point snap
        # here would re-introduce the tangential collapse the registration just removed
        C, Nc, valid = project(self.Yr)
        dn = np.einsum('ij,ij->i', self.Yr - C, Nc)
        self.Zp = self.Yr - dn[:, None] * Nc
        self.Np = Nc
        # over holes / crevices (projection lands on a rim) the registered surface itself is the
        # bridge: keep it, with its own normal (cloth spans the opening)
        self.bridge = ~valid
        if self.bridge.any():
            NY = vertex_normals(self.Yr, Fm)
            self.Zp[self.bridge] = self.Yr[self.bridge]
            self.Np[self.bridge] = NY[self.bridge]
        log('[corr] bridged source verts (target lands on a hole/crevice rim): %d' % int(self.bridge.sum()))

    def _project(self, Y, ids, w):
        C, fid, bary = self.dst_grp.nearest_blended(Y, ids, w)
        return np.einsum('nk,nki->ni', w, C)


def _cloth_faces(body, max_perimeter):
    """Faces of the cloth-facing surface: the body's faces + fills of its small holes.
    Returns (F_cloth, mask over F_cloth, n_loops_filled)."""
    if max_perimeter <= 0:
        return body.F, body.face_mask, 0
    Ff, nf, _ns = fill_holes(body.V, body.F[body.face_mask], max_perimeter)
    return (np.vstack([body.F, Ff]), np.concatenate([body.face_mask, np.ones(len(Ff), bool)]), nf)


def _lifter(raw):
    """Obstacle for crevice capping: points inside the raw body → its closest surface point."""
    def lift(P):
        C, fid, bary, _d = raw.nearest(P)
        return raw.sign_of(P, C, fid, bary)[0] < 0, C
    return lift


def _skinning_bones(body, min_total=0.5):
    tot = np.zeros(len(body.bone_names) + 1)
    idx = np.where(body.W_idx < 0, len(body.bone_names), body.W_idx)
    np.add.at(tot, idx.ravel(), body.W_val.ravel())
    return {n for n, w in zip(body.bone_names, tot[:-1]) if w >= min_total}


def _reindex(W_idx, from_names, to_names):
    lut = {n: i for i, n in enumerate(to_names)}
    m = np.array([lut.get(n, -1) for n in from_names] + [-1], np.int64)
    idx = np.where(W_idx < 0, len(from_names), W_idx)
    return m[idx]
