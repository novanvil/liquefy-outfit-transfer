# 用途: 合成几何（GOAL4-G0 基准思路）——球/管/带/立方体 + 骨架与蒙皮，真值可解析
# 运行: 被 tests/test_tailor_*.py import
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from tailor.correspond import BodyData, Rig  # noqa: E402
from tailor.fit import Piece  # noqa: E402


def uv_sphere(R=0.5, nu=48, nv=24, center=(0, 0, 0)):
    V = [(0, 0, R)]
    for i in range(1, nv):
        th = np.pi * i / nv
        for j in range(nu):
            ph = 2 * np.pi * j / nu
            V.append((R * np.sin(th) * np.cos(ph), R * np.sin(th) * np.sin(ph), R * np.cos(th)))
    V.append((0, 0, -R))
    V = np.array(V) + np.asarray(center, float)
    F = []
    for j in range(nu):
        F.append((0, 1 + j, 1 + (j + 1) % nu))
    for i in range(nv - 2):
        a, b = 1 + i * nu, 1 + (i + 1) * nu
        for j in range(nu):
            j2 = (j + 1) % nu
            F.append((a + j, b + j, b + j2))
            F.append((a + j, b + j2, a + j2))
    last = len(V) - 1
    a = 1 + (nv - 2) * nu
    for j in range(nu):
        F.append((a + j, last, a + (j + 1) % nu))
    return V, np.array(F)


def tube(r, z0, z1, nz=24, nth=32, caps=True, cx=0.0, cy=0.0):
    """Tube along +z. `r` scalar or callable r(z)."""
    rf = r if callable(r) else (lambda z: r)
    V = []
    zs = np.linspace(z0, z1, nz)
    for z in zs:
        for j in range(nth):
            ph = 2 * np.pi * j / nth
            V.append((cx + rf(z) * np.cos(ph), cy + rf(z) * np.sin(ph), z))
    F = []
    for i in range(nz - 1):
        for j in range(nth):
            a, b = i * nth + j, i * nth + (j + 1) % nth
            c, d = (i + 1) * nth + (j + 1) % nth, (i + 1) * nth + j
            F.append((a, b, c))
            F.append((a, c, d))
    if caps:
        bot = len(V)
        V.append((cx, cy, z0))
        top = len(V)
        V.append((cx, cy, z1))
        for j in range(nth):
            F.append((bot, (j + 1) % nth, j))
            F.append((top, (nz - 1) * nth + j, (nz - 1) * nth + (j + 1) % nth))
    return np.array(V, float), np.array(F)


def cube(center, size):
    c = np.asarray(center, float)
    h = size / 2
    V = np.array([(x, y, z) for x in (-h, h) for y in (-h, h) for z in (-h, h)]) + c
    Q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    F = []
    for a, b, cc, d in Q:
        F.append((a, b, cc))
        F.append((a, cc, d))
    return V, np.array(F)


def offset_mesh(V, F, d):
    from tailor.mesh import vertex_normals
    return V + vertex_normals(V, F) * d


def one_bone_weights(n, bone=0):
    return np.full((n, 1), bone, np.int64), np.ones((n, 1))


def rig(bones):
    """bones: list of (name, head, tail, parent)."""
    return Rig([b[0] for b in bones], [b[1] for b in bones], [b[2] for b in bones],
               {b[0]: b[3] for b in bones})


def body(V, F, W_idx, W_val, names, name='body'):
    return BodyData(V, F, W_idx, W_val, names, name=name)


def piece(name, V, F, mat='Cloth', W_idx=None, W_val=None, names=('センター',)):
    if W_idx is None:
        W_idx, W_val = one_bone_weights(len(V))
    return Piece(name, V, F, np.zeros(len(F), np.int64), [mat], W_idx, W_val, list(names))


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def bend_about_y(P, z_joint, ang_deg, blend=0.03):
    """Rotate the part above z_joint by ang about the y axis through (0,0,z_joint),
    blended over ±blend.  Returns (P', t) where t is the lower-bone weight."""
    t = smoothstep((P[:, 2] - (z_joint - blend)) / (2 * blend))
    a = np.radians(ang_deg)
    R = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    pivot = np.array([0, 0, z_joint])
    rot = (P - pivot) @ R.T + pivot
    return (1 - t)[:, None] * P + t[:, None] * rot, t
