# 用途: 身体部位划分——骨名（MMD 日文 / VRM·Unity 英文）→ 部位×左右；蒙皮权重 → 逐顶点部位软权重；
#       按部位建受限查询面（防止袖子绑到躯干、左腿绑到右腿这类跨部位错绑）
# 运行: 被 tailor.correspond / tailor.fit import
import re
import numpy as np
from .mesh import dilate_faces
from .query import Surface

# 部位表：顺序即优先级（先匹配先得；前臂必须排在上臂前、脚趾排在手指前）
PARTS = ['head', 'neck', 'breast', 'chest', 'abdomen', 'hip', 'shoulder', 'forearm',
         'upper_arm', 'hand', 'toe', 'finger', 'foot', 'calf', 'thigh']
SIDED = {'breast', 'shoulder', 'forearm', 'upper_arm', 'hand', 'finger', 'toe', 'foot', 'calf', 'thigh'}

_RULES = [
    ('internal', r'内蔵|internal|organ'),
    ('head', r'^頭|head|^目|眉|eye|顎|jaw|舌|tongue|^歯|teeth|髪|hair|アホ毛|耳'),
    # 手首/足首 含「首」——必须排在 neck 前（实测：曾被误归 neck.C）
    ('hand', r'手首|手のひら|^hand|wrist(?!_?twist)|palm|ダミー.*手'),
    ('foot', r'足首|ankle|^foot|feet'),
    ('toe', r'つま先|^足_|足先|toe'),          # 足_中指 是脚趾，排在 finger 前
    ('neck', r'^首|neck'),
    ('breast', r'^胸(?!親)|breast|bust|^乳|oppai'),
    ('chest', r'上半身[2２3３]|胸親|upper_?chest|^chest|spine[23]|spine\.00[23]'),
    ('abdomen', r'上半身|^spine|abdomen|^腹|stomach'),
    ('hip', r'下半身|^hips?$|^hips?\b|pelvis|^腰|センター|center|グルーブ|groove|全ての親|^root|^尻|お尻|butt|しっぽ|tail|スカート|skirt'),
    ('shoulder', r'肩|shoulder|clavicle'),
    ('forearm', r'ひじ|肘|elbow|lower_?arm|forearm|手捩|wrist_?twist'),
    ('upper_arm', r'腕|upper_?arm|^arm'),
    ('finger', r'親指|人指|人差指|中指|薬指|小指|thumb|index|middle|ring|little|pinky|finger'),
    ('calf', r'ひざ|膝|knee|lower_?leg|calf|shin'),
    ('thigh', r'^足|leg|thigh|upper_?leg|もも'),
]
_RULES = [(p, re.compile(rx, re.I)) for p, rx in _RULES]


def side_of(name):
    if re.search(r'(\.|_|\s)L(\.\d+)?$', name) or name.startswith('左') or re.search(r'left', name, re.I):
        return 'L'
    if re.search(r'(\.|_|\s)R(\.\d+)?$', name) or name.startswith('右') or re.search(r'right', name, re.I):
        return 'R'
    return 'C'


def part_of(name):
    base = re.sub(r'(\.|_)(L|R|l|r)(\.\d+)?$', '', name)
    base = re.sub(r'^(左|右)', '', base)
    base = re.sub(r'^(_dummy_|_shadow_)', '', base)
    for p, rx in _RULES:
        if rx.search(base):
            return p
    return None


def region_name(part, side):
    if part is None:
        return None
    return '%s.%s' % (part, side if part in SIDED else 'C')


def bone_regions(bone_names, parents=None):
    """Map every bone to a region name ('thigh.L', 'hip.C', …).

    Unknown names (physics/helper bones) inherit their nearest classified
    ancestor; 'internal' is kept so callers can exclude it.
    """
    parents = parents or {}
    direct = {}
    for b in bone_names:
        p = part_of(b)
        direct[b] = None if p is None else ('internal' if p == 'internal' else region_name(p, side_of(b)))
    out = {}
    for b in bone_names:
        r, cur, seen = direct.get(b), b, 0
        while r is None and cur in parents and parents[cur] and seen < 64:
            cur = parents[cur]
            r = direct.get(cur) if cur in direct else (region_name(part_of(cur), side_of(cur)) if part_of(cur) else None)
            seen += 1
        out[b] = r
    return out


class RegionMap:
    """Region vocabulary + per-vertex soft region weights for one mesh."""

    def __init__(self, names):
        self.names = list(names)
        self.index = {n: i for i, n in enumerate(self.names)}

    @classmethod
    def from_bones(cls, bone_region):
        names = sorted({r for r in bone_region.values() if r and r != 'internal'})
        return cls(names)

    def weights(self, W_idx, W_val, bone_names, bone_region):
        """(n,R) region weights from top-k skin weights (bone ids into bone_names)."""
        n = len(W_idx)
        R = np.zeros((n, len(self.names)))
        lut = np.array([self.index.get(bone_region.get(b), -1) for b in bone_names] + [-1], np.int64)
        idx = np.where(W_idx < 0, len(bone_names), W_idx)
        ridx = lut[idx]
        for k in range(W_idx.shape[1]):
            m = ridx[:, k] >= 0
            np.add.at(R, (np.nonzero(m)[0], ridx[m, k]), W_val[m, k])
        s = R.sum(1, keepdims=True)
        return R / np.maximum(s, 1e-12), s[:, 0] > 1e-9


# 肢体组：最近点查询只按「哪条肢体」受限（左腿/右臂/躯干/头），不按细部位——
# 两个模型的 大腿/小腿 权重分界高度不同，细部位受限会把点拽到分界线上（实测：膝后 ×2 拉伸带）
_GROUP = {'thigh': 'leg', 'calf': 'leg', 'foot': 'leg', 'toe': 'leg',
          'upper_arm': 'arm', 'forearm': 'arm', 'hand': 'arm', 'finger': 'arm', 'head': 'head'}


def group_name(region):
    part, _, side = region.partition('.')
    g = _GROUP.get(part, 'torso')
    return '%s.%s' % (g, side if g in ('leg', 'arm') else 'C')


def group_matrix(region_names):
    """(group names, (R,G) indicator) so that G_weights = R_weights @ M."""
    gn = sorted({group_name(r) for r in region_names})
    gi = {g: i for i, g in enumerate(gn)}
    M = np.zeros((len(region_names), len(gn)))
    for i, r in enumerate(region_names):
        M[i, gi[group_name(r)]] = 1.0
    return gn, M


def top_regions(R, k=2, min_w=0.15):
    """Top-k region ids and renormalised weights per row; id -1 = unused."""
    k = min(k, R.shape[1])
    order = np.argsort(-R, axis=1)[:, :k]
    w = np.take_along_axis(R, order, 1)
    w = np.where(w >= min_w, w, 0.0)
    w[:, 0] = np.where(w.sum(1) == 0, 1.0, w[:, 0])   # always keep the best one
    ids = np.where(w > 0, order, -1)
    w = w / np.maximum(w.sum(1, keepdims=True), 1e-12)
    return ids, w


class RegionSurfaces:
    """One closest-point index per region (faces touching that region, dilated)."""

    def __init__(self, V, F, vert_R, regions, face_mask=None, thr=0.1, rings=1, VN=None, inside_max=0.06):
        self.V, self.F, self.regions = V, F, regions
        self.full = Surface(V, F, faces=None if face_mask is None else np.nonzero(face_mask)[0], VN=VN,
                            inside_max=inside_max)
        self.VN = self.full.VN
        fm = np.ones(len(F), bool) if face_mask is None else face_mask
        self._surf = {}
        self._faces = {}
        for ri in range(len(regions.names)):
            m = (vert_R[F, ri] >= thr).any(axis=1) & fm
            if m.any():
                m = dilate_faces(F, m, rings) & fm
            self._faces[ri] = np.nonzero(m)[0]

    def surface(self, ri):
        if ri < 0 or len(self._faces.get(ri, ())) == 0:
            return self.full
        s = self._surf.get(ri)
        if s is None:
            s = Surface(self.V, self.F, faces=self._faces[ri], VN=self.VN, rim=self.full.rim,
                        inside_max=self.full.inside_max)
            self._surf[ri] = s
        return s

    def nearest_blended(self, P, ids, w):
        """Region-restricted nearest points, one query per (point, region) pair.

        Returns per-slot arrays of shape (n,k,...) so callers can blend any
        quantity they derive (targets, gaps) with weights `w`.
        """
        n, k = ids.shape
        C = np.zeros((n, k, 3))
        fid = -np.ones((n, k), np.int64)
        bary = np.zeros((n, k, 3))
        for slot in range(k):
            for ri in np.unique(ids[:, slot]):
                if ri < 0:
                    continue
                m = ids[:, slot] == ri
                c, f, b, _ = self.surface(int(ri)).nearest(P[m])
                C[m, slot], fid[m, slot], bary[m, slot] = c, f, b
        # slots whose region query failed fall back to the unrestricted index
        bad = (fid < 0) & (w > 0)
        if bad.any():
            rows, slots = np.nonzero(bad)
            c, f, b, _ = self.full.nearest(P[rows])
            C[rows, slots], fid[rows, slots], bary[rows, slots] = c, f, b
        return C, fid, bary
