# 用途: tailor 底层件单测——CSR/PCG、最近点（BVH 对拍暴力）、焊接、连通域、骨变换、部位/材质分类
# 运行: python -m pytest tests/test_tailor_core.py -q
import numpy as np
import pytest

import synth  # noqa: F401  (adds src/ to sys.path)
from tailor import classify as CL
from tailor.correspond import BoneTransforms
from tailor.mesh import connected_components, edges_of, rotation_between, weld
from tailor.profile import load_profile
from tailor.query import Surface, closest_point_triangles
from tailor.regions import bone_regions, part_of, side_of
from tailor.sparse import CSR, pcg


def test_csr_pcg_matches_dense():
    rng = np.random.default_rng(0)
    n = 60
    M = rng.normal(size=(n, n))
    A = M @ M.T + n * np.eye(n)
    r, c = np.nonzero(np.abs(A) > 0)
    S = CSR(n, r, c, A[r, c])
    assert np.allclose(S.to_dense(), A)
    b = rng.normal(size=(n, 3))
    assert np.allclose(S.dot(b), A @ b)
    x, it, rel = pcg(S, b, tol=1e-12)
    assert rel < 1e-10
    assert np.allclose(x, np.linalg.solve(A, b), atol=1e-8)


def test_csr_sums_duplicates():
    S = CSR(3, [0, 0, 1], [0, 0, 2], [1.0, 2.0, 5.0])
    D = S.to_dense()
    assert D[0, 0] == 3.0 and D[1, 2] == 5.0 and D[2, 2] == 0.0


def test_closest_point_vs_brute_and_bvh():
    V, F = synth.uv_sphere(0.3, 16, 8)
    rng = np.random.default_rng(1)
    P = rng.normal(size=(200, 3)) * 0.4
    s_np = Surface(V, F, backend='numpy')
    C, fid, bary, dist = s_np.nearest(P)
    # brute reference over all triangles
    A, B, Cc = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    for i in range(0, 200, 37):
        cc = closest_point_triangles(np.repeat(P[i:i + 1], len(F), 0), A, B, Cc)
        d = np.linalg.norm(cc - P[i], axis=1)
        assert abs(d.min() - dist[i]) < 1e-12
    s = Surface(V, F)
    if s.backend == 'bvh':
        C2, _f2, _b2, d2 = s.nearest(P)
        assert np.allclose(d2, dist, atol=1e-7)
    # sign: just inside the sphere negative, outside positive
    sd = s.signed(np.array([[0, 0, 0.27], [0, 0, 0.5]]))[0]
    assert sd[0] < 0 < sd[1]
    # far field (deeper than inside_max) is outside by design; widen it and it is inside again
    assert s.signed(np.array([[0, 0, 0.0]]))[0][0] > 0
    assert Surface(V, F, inside_max=1.0).signed(np.array([[0, 0, 0.0]]))[0][0] < 0


def test_sign_at_open_rim_is_outside():
    # open tube = body with an open neck: a point above the opening is nearest to the rim,
    # its normal-dot is negative, but it is *outside* (cat ears / halo above the neck)
    V, F = synth.tube(0.05, 0.0, 0.2, nz=11, nth=24, caps=False)
    s = Surface(V, F)
    P = np.array([[0.0, 0.0, 0.26],      # above the opening, on the axis
                  [0.03, 0.0, 0.1],      # really inside the tube wall region
                  [0.08, 0.0, 0.1]])     # outside the wall
    sd = s.signed(P)[0]
    assert sd[0] > 0 and sd[1] < 0 and sd[2] > 0


def test_weld_merges_seams_and_components():
    V, F = synth.cube((0, 0, 0), 1.0)
    # duplicate every vertex per face (a fully split mesh, like PMX UV seams)
    V2 = V[F.ravel()] + 1e-9
    F2 = np.arange(len(V2)).reshape(-1, 3)
    rep, U = weld(V2, 1e-5)
    assert len(U) == 8
    comp = connected_components(len(U), edges_of(rep[F2]))
    assert comp.max() == 0
    comp_split = connected_components(len(V2), edges_of(F2))
    assert comp_split.max() == len(F2) - 1


def test_rotation_between_batched():
    rng = np.random.default_rng(2)
    a = rng.normal(size=(50, 3))
    b = rng.normal(size=(50, 3))
    b[0] = -a[0]
    R = rotation_between(a, b)
    an = a / np.linalg.norm(a, axis=1, keepdims=True)
    bn = b / np.linalg.norm(b, axis=1, keepdims=True)
    assert np.allclose(np.einsum('nij,nj->ni', R, an), bn, atol=1e-9)
    assert np.allclose(np.linalg.det(R), 1.0)


def test_bone_transforms_swing_scale_and_inherit():
    src = synth.rig([('センター', (0, 0, 0), (0, 0, 0.2), None),
                     ('ひじ.L', (0, 0, 0.2), (0, 0, 0.4), 'センター'),
                     ('スカート1', (0.1, 0, 0.1), (0.1, 0, 0.0), 'センター')])   # src-only physics bone
    a = np.radians(30)
    tip = np.array([np.sin(a), 0, np.cos(a)]) * 0.24 + np.array([0, 0, 0.22])
    dst = synth.rig([('センター', (0, 0, 0), (0, 0, 0.22), None),
                     ('ひじ.L', (0, 0, 0.22), tuple(tip), 'センター')])
    xf = BoneTransforms(src, dst)
    i = xf.names.index('ひじ.L')
    # head lands on head, tail on tail
    assert np.allclose(xf.A[i] @ [0, 0, 0.2] + xf.t[i], [0, 0, 0.22])
    assert np.allclose(xf.A[i] @ [0, 0, 0.4] + xf.t[i], tip)
    assert abs(xf.s[i] - 1.2) < 1e-12
    k = xf.names.index('スカート1')
    c = xf.names.index('センター')
    assert np.allclose(xf.A[k], xf.A[c]) and np.allclose(xf.t[k], xf.t[c])


def test_region_names():
    assert part_of('足首D.L') == 'foot' and side_of('足首D.L') == 'L'
    assert part_of('手首.R') == 'hand' and side_of('手首.R') == 'R'
    assert part_of('足_中指2.L') == 'toe'
    assert part_of('人指３.L') == 'finger'
    assert part_of('腕捩1.R') == 'upper_arm'
    assert part_of('手捩.L') == 'forearm'
    assert part_of('首') == 'neck'
    assert part_of('LeftUpperLeg') == 'thigh' and side_of('LeftUpperLeg') == 'L'
    assert part_of('内蔵') == 'internal'
    reg = bone_regions(['下半身', 'スカート_0_1', 'X'], {'スカート_0_1': '下半身', 'X': 'スカート_0_1'})
    assert reg['X'] == 'hip.C'


def test_material_classes():
    prof = load_profile()
    assert CL.material_class('Jacket_Metal_Hina', '01D_Jacket_Metal', prof) == 'rigid'
    assert CL.material_class('Jacket_Blue_Hina', '01B_Jacket', prof) == 'soft'
    assert CL.material_class('Shose_NBlue_Hina', '01Q_Shose', prof) == 'semi'
    assert CL.material_class('Belt_Hina', '00Z_Belt', prof) == 'semi'
    assert CL.material_class('BeltMetal_Hina', '011_Belt_Metal', prof) == 'rigid'
    assert CL.material_class('Socks_Purple_Hina', '00M_Socks', prof) == 'soft'
    assert CL.material_class('HairACC2_Hina', '02N_HairACC_Ring.002', prof) == 'rigid'
    assert CL.material_class('String_Hina', 'Strings', prof) == 'soft'      # not a "ring"
    prof2 = load_profile(overrides={'objects': {'Socks': {'material': 'semi'}}})
    assert CL.material_class('Socks_Purple_Hina', '00M_Socks', prof2) == 'semi'


def test_tightness_monotone():
    h = np.linspace(-0.002, 0.05, 200)
    a = CL.tightness(h, 0.004, 0.025)
    assert a[0] == 1.0 and a[-1] == 0.0 and np.all(np.diff(a) <= 1e-12)
    t = CL.tier_of(np.array([0.001, 0.01, 0.02, 0.04]), np.full(4, 0.004), np.full(4, 0.025))
    assert t.tolist() == [0, 1, 2, 3]


if __name__ == '__main__':
    pytest.main([__file__, '-q'])
