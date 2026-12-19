# 用途: tailor 端到端合成基准——贴身/放量/刚性/半硬/部位受限 五类场景，四害解析可判
# 运行: python -m pytest tests/test_tailor_fit.py -q
import numpy as np
import pytest

import synth
from tailor.correspond import BodyMap
from tailor.fit import Outfit, fit_outfit
from tailor.metrics import evaluate
from tailor.profile import load_profile

MM = 1e-3
quiet = lambda *a, **k: None  # noqa: E731


def run(src_body, dst_body, src_rig, dst_rig, pieces, overrides=None):
    prof = load_profile(overrides=overrides)
    bm = BodyMap(src_body, dst_body, src_rig, dst_rig, prof, log=quiet)
    outfit = Outfit(pieces, bm.xf.names)
    res = fit_outfit(outfit, bm, prof, log=quiet)
    rep = evaluate(res, bm, prof)
    return bm, res, rep


def sphere_case(dst_axes=(0.5, 0.5, 0.45)):
    rig = synth.rig([('センター', (0, 0, 0), (0, 0, 0.3), None)])
    V, F = synth.uv_sphere(0.5, 48, 24)
    W = synth.one_bone_weights(len(V))
    src = synth.body(V, F, *W, ['センター'])
    Vd = V * (np.array(dst_axes) / 0.5)
    dst = synth.body(Vd, F, *W, ['センター'])
    return rig, src, dst, V, F


def test_skin_tight_shell_keeps_absolute_gap_on_new_shape():
    rig, src, dst, V, F = sphere_case()
    Vg = synth.offset_mesh(V, F, 2.0 * MM)
    bm, res, rep = run(src, dst, rig, rig, [synth.piece('suit', Vg, F)])
    t = rep['total']
    assert t['penetration_new_pct'] == 0.0
    # every vertex is skin tier and keeps ~2mm to the *new* surface
    assert (res.tier == 0).all()
    assert abs(float(np.median(res.sd_final)) - 2.0 * MM) < 0.3 * MM
    assert t['gap_dev_p95_mm'] < 1.0
    assert t['konggu_pct'] == 0.0
    assert t['flip'] == 0


def test_loose_sleeve_follows_bone_rotation_rigidly():
    # limb along z: upper 0-0.2, lower 0.2-0.4; target bends the lower bone 30°
    names = ['腕.L', 'ひじ.L']
    src_rig = synth.rig([('腕.L', (0, 0, 0), (0, 0, 0.2), None), ('ひじ.L', (0, 0, 0.2), (0, 0, 0.4), '腕.L')])
    a = np.radians(30)
    dst_rig = synth.rig([('腕.L', (0, 0, 0), (0, 0, 0.2), None),
                         ('ひじ.L', (0, 0, 0.2), (0.2 * np.sin(a), 0, 0.2 + 0.2 * np.cos(a)), '腕.L')])
    V, F = synth.tube(0.05, 0.0, 0.4, nz=41, nth=32)
    Vd, t = synth.bend_about_y(V, 0.2, 30)
    W_idx = np.stack([np.zeros(len(V), int), np.ones(len(V), int)], 1)
    W_val = np.stack([1 - t, t], 1)
    src = synth.body(V, F, W_idx, W_val, names)
    dst = synth.body(Vd, F, W_idx, W_val, names)
    # loose sleeve: 20mm gap (> forearm loose 18mm) on the lower part only
    Vg, Fg = synth.tube(0.07, 0.27, 0.38, nz=12, nth=32, caps=False)
    pc = synth.piece('sleeve', Vg, Fg, W_idx=np.ones((len(Vg), 1), int), W_val=np.ones((len(Vg), 1)), names=names)
    bm, res, rep = run(src, dst, src_rig, dst_rig, [pc])
    t_ = rep['total']
    assert (res.tier == 3).all()
    assert t_['penetration_new_pct'] == 0.0 and t_['flip'] == 0
    assert t_['cond_p99'] < 1.02            # shape kept (版型): no anisotropic distortion
    assert t_['strain_rel_p99_pct'] < 1.0
    # compare with the exact rigid rotation of the sleeve
    pivot = np.array([0, 0, 0.2])
    R = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    exact = (Vg - pivot) @ R.T + pivot
    assert np.abs(res.out_V - exact).max() < 1.0 * MM


def test_tight_sleeve_follows_bent_surface():
    names = ['腕.L', 'ひじ.L']
    src_rig = synth.rig([('腕.L', (0, 0, 0), (0, 0, 0.2), None), ('ひじ.L', (0, 0, 0.2), (0, 0, 0.4), '腕.L')])
    a = np.radians(30)
    dst_rig = synth.rig([('腕.L', (0, 0, 0), (0, 0, 0.2), None),
                         ('ひじ.L', (0, 0, 0.2), (0.2 * np.sin(a), 0, 0.2 + 0.2 * np.cos(a)), '腕.L')])
    V, F = synth.tube(0.05, 0.0, 0.4, nz=41, nth=32)
    Vd, t = synth.bend_about_y(V, 0.2, 30)
    Vd[:, :2] *= 1.1          # and the target limb is 10% thicker
    W_idx = np.stack([np.zeros(len(V), int), np.ones(len(V), int)], 1)
    W_val = np.stack([1 - t, t], 1)
    src = synth.body(V, F, W_idx, W_val, names)
    dst = synth.body(Vd, F, W_idx, W_val, names)
    Vg, Fg = synth.tube(0.052, 0.05, 0.35, nz=31, nth=32, caps=False)        # 2mm, across the joint
    zt = synth.smoothstep((Vg[:, 2] - 0.17) / 0.06)
    pc = synth.piece('sock', Vg, Fg, W_idx=np.stack([np.zeros(len(Vg), int), np.ones(len(Vg), int)], 1),
                     W_val=np.stack([1 - zt, zt], 1), names=names)
    bm, res, rep = run(src, dst, src_rig, dst_rig, [pc])
    t_ = rep['total']
    assert t_['penetration_new_pct'] == 0.0 and t_['flip'] == 0
    assert t_['gap_dev_p95_mm'] < 1.0 and t_['konggu_pct'] == 0.0


def test_rigid_button_stays_rigid_and_on_its_host():
    rig, src, dst, V, F = sphere_case((0.5, 0.5, 0.42))
    Vg = synth.offset_mesh(V, F, 3.0 * MM)
    r_eq = np.sqrt(0.5 ** 2 - 0.08 ** 2)                         # sphere radius at z=0.08
    cube_c = np.array([0.0, -(r_eq + 3.0 * MM + 1.0 * MM + 3.0 * MM), 0.08])
    Vb, Fb = synth.cube(cube_c, 6.0 * MM)                       # 6mm button, 1mm above the shell
    pieces = [synth.piece('shirt', Vg, F), synth.piece('button', Vb, Fb, mat='Button_Metal')]
    bm, res, rep = run(src, dst, rig, rig, pieces)
    assert rep['rigid_islands'] == 1
    assert rep['rigid_residual_mm'] < 1e-6
    assert rep['attachment_drift_mm']['p95'] < 0.5
    assert rep['total']['penetration_new_pct'] == 0.0
    # the button is the same 6mm cube (scale clamp around local scale 1.0)
    b = res.out_V[len(Vg):]
    edges = np.linalg.norm(b[1] - b[0])
    assert abs(edges - 6.0 * MM) < 0.1 * MM


def test_semi_material_bridges_instead_of_conforming():
    rig = synth.rig([('上半身', (0, 0, 0), (0, 0, 0.3), None)])
    V, F = synth.tube(0.1, -0.1, 0.1, nz=41, nth=64)
    W = synth.one_bone_weights(len(V))
    src = synth.body(V, F, *W, ['上半身'])
    Vd = V.copy()
    ang = np.arctan2(V[:, 1], V[:, 0])
    bump = 8.0 * MM * np.exp(-((ang / 0.25) ** 2 + (V[:, 2] / 0.03) ** 2))
    rad = np.linalg.norm(V[:, :2], axis=1)
    Vd[:, :2] *= ((rad + bump) / np.maximum(rad, 1e-9))[:, None]
    dst = synth.body(Vd, F, *W, ['上半身'])
    Vg, Fg = synth.tube(0.102, -0.04, 0.04, nz=17, nth=64, caps=False)
    out = {}
    for mat in ('Cloth', 'Belt_Leather'):
        pc = synth.piece('band', Vg, Fg, mat=mat, names=['上半身'])
        bm, res, rep = run(src, dst, rig, rig, [pc])
        out[mat] = rep['total']
        assert rep['total']['penetration_new_pct'] == 0.0
    assert out['Belt_Leather']['strain_rel_p99_pct'] < out['Cloth']['strain_rel_p99_pct']
    # soft cloth hugs the bump at its design gap; the stiff belt is allowed to bridge
    assert out['Cloth']['gap_dev_p95_mm'] < 1.0


def test_region_restriction_keeps_sock_on_its_own_leg():
    # two legs 2mm apart; a 1.5mm sock on the left leg is *closer* to the right
    # leg on its inner side, so unrestricted nearest-point binding would tear it
    names = ['足.L', '足.R']
    rig = synth.rig([('足.L', (0.051, 0, 0.8), (0.051, 0, 0.0), None),
                     ('足.R', (-0.051, 0, 0.8), (-0.051, 0, 0.0), None)])
    VL, FL = synth.tube(0.05, 0.0, 0.8, nz=33, nth=48, cx=0.051)
    VR, FR = synth.tube(0.05, 0.0, 0.8, nz=33, nth=48, cx=-0.051)
    V = np.concatenate([VL, VR])
    F = np.concatenate([FL, FR + len(VL)])
    W_idx = np.concatenate([np.zeros(len(VL), int), np.ones(len(VR), int)])[:, None]
    src = synth.body(V, F, W_idx, np.ones((len(V), 1)), names)
    # target: legs spread to 40mm apart
    Vd = V.copy()
    Vd[:len(VL), 0] += 0.019
    Vd[len(VL):, 0] -= 0.019
    rig_d = synth.rig([('足.L', (0.07, 0, 0.8), (0.07, 0, 0.0), None),
                       ('足.R', (-0.07, 0, 0.8), (-0.07, 0, 0.0), None)])
    dst = synth.body(Vd, F, W_idx, np.ones((len(V), 1)), names)
    Vg, Fg = synth.tube(0.0515, 0.2, 0.6, nz=21, nth=48, caps=False, cx=0.051)
    pc = synth.piece('sock', Vg, Fg, W_idx=np.zeros((len(Vg), 1), int), W_val=np.ones((len(Vg), 1)), names=names)
    bm, res, rep = run(src, dst, rig, rig_d, [pc])
    t_ = rep['total']
    assert t_['penetration_new_pct'] == 0.0 and t_['flip'] == 0
    # the whole sock moved with the left leg: centre at x≈0.07, radius ≈ 51.5mm
    c = res.out_V.mean(0)
    assert abs(c[0] - 0.07) < 1.0 * MM
    r = np.linalg.norm(res.out_V[:, :2] - c[:2], axis=1)
    assert np.abs(r - 0.0515).max() < 0.6 * MM
    assert t_['strain_rel_p99_pct'] < 2.0


if __name__ == '__main__':
    pytest.main([__file__, '-q'])
