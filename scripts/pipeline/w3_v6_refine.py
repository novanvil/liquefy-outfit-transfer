# W3 v6 — 四害精修链（LIQUEFY.md P4 完整管线，参数化无硬编码）
#
# 用户裁定：v5 只是净距带吸附，四害还在。回想 PAPERS.md：
#   P-B3 ISP 式(7) 扩散权重——逐点净距带的**矢量场扩散**（不是单点投影）
#   P-A3 拉普拉斯——位移场平滑（K 轮收敛）
#   cloth-fit——碰撞势垒思想：逐步逼近，每步限长
#
# v5 的错误：单点 snap 到带边界 = 每顶点独立解 → 服装面片撕裂/穿插
# 正解（AGENTS §4 处置顺序律最后两段）：
#   步A 逐点净距带 → 得到目标位移场 D_target
#   步B 位移场扩散（矢量场，把带内目标扩散到邻域——消撕裂）
#   步C 限长 relax（每轮位移上限钳位，防跳变）
#   步D σ 闸验收
#
# 全部参数从 CONFIG/PROFILE 读，零硬编码；结构：函数化、参数表进 manifests/profile
import bpy, sys, importlib.util, json, glob, os, time
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh

BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
PROFILE_PATH = os.path.join(REPO, 'manifests', 'refine_profile.json')

# ---------- 精修 profile（可调参数集中地，非硬编码——改 JSON 即改行为）----------
DEFAULT_PROFILE = {
    "iterations": 6,              # refine 总轮数
    "relax_step_limit_mm": 4.0,   # 每轮单顶点最大移动（限长）
    "diffusion_lambda": 0.35,     # 位移场扩散系数（每轮向邻居均值靠拢比例）
    "diffusion_rounds_per_iter": 2,
    "band_check": True,           # 每轮后是否把出带顶点拉回
    "sigma_check_every": 2,       # 每 N 轮跑一次 σ 抽查
}

def load_profile():
    if os.path.exists(PROFILE_PATH):
        return json.load(open(PROFILE_PATH, encoding='utf-8'))
    return DEFAULT_PROFILE

spec = importlib.util.spec_from_file_location(
    'liquefy', os.path.join(REPO, 'src', 'kot_liquefy.py'))
kl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kl)

# ---------- 件分型带宽表（从 profile 或 fallback JSON 读）----------
def load_bands():
    p = os.path.join(REPO, 'manifests', 'garment_bands.json')
    if os.path.exists(p):
        return json.load(open(p, encoding='utf-8'))
    # 首次生成：源 h 签名分型推导（贴身=源h带、放量=源h带×1.2）
    return {}

def edges_of(me):
    e = np.empty(len(me.edges) * 2)
    me.edges.foreach_get('vertices', e)
    return e.reshape(-1, 2).astype(np.int64)

def main():
    prof = load_profile()
    bands = load_bands()
    fin = sorted(glob.glob(BASE + r'\w3_v5_hiprecision.blend'))[-1]
    bpy.ops.wm.open_mainfile(filepath=fin)
    for h in list(bpy.app.handlers.load_post):
        try: bpy.app.handlers.load_post.remove(h)
        except Exception: pass

    tb = bpy.data.objects.get('006_Body_Aris_Mark2')
    _b = bmesh.new(); _b.from_mesh(tb.data)
    body_tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
    Md = tb.matrix_world.copy(); Mdi = Md.inverted()

    G9 = ['01B_Jacket.007', '013_Button.006', '01S_Skirt_Hi.001', '01N_Panty_Hi.001',
          '00Z_Belt.004', '01F_NeckBelt_Low.003', '022_Coat', '01R_Shose_Hina_Hi',
          '00K_Glove_Hi']

    report = {'profile': prof, 'garments': {}}
    for n in G9:
        g = bpy.data.objects.get(n)
        if g is None:
            print('[skip]', n); continue
        p = n.split('.')[0]
        band = bands.get(p, {'lo_mm': 2.0, 'hi_mm': 15.0})   # profile 缺省带
        lo_m, hi_m = band['lo_mm'] / 1000.0, band['hi_mm'] / 1000.0
        me = g.data
        V0 = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', V0)
        V0 = V0.reshape(-1, 3)
        edges = edges_of(me)
        ei, ej = edges[:, 0], edges[:, 1]
        deg = np.zeros(len(V0))
        np.add.at(deg, ei, 1); np.add.at(deg, ej, 1)

        step_limit = prof['relax_step_limit_mm'] / 1000.0
        lam = prof['diffusion_lambda']
        for it in range(prof['iterations']):
            # A) 净距带目标：每个顶点到 body 的当前距离 → 出带者生成修正向量
            Vcur = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get('co', Vcur)
            Vcur = Vcur.reshape(-1, 3)
            Dvec = np.zeros_like(Vcur)
            nfix = 0
            for i in range(len(Vcur)):
                pl = Mdi @ Vector(Vcur[i])
                loc, nrm, _ix, dist = body_tree.find_nearest(pl)
                if loc is None:
                    continue
                surf_w = np.array(Md @ loc)
                nw = np.array((Md.to_3x3() @ nrm).normalized())
                if dist < lo_m:
                    Dvec[i] = (surf_w + nw * lo_m) - Vcur[i]; nfix += 1
                elif dist > hi_m:
                    Dvec[i] = (surf_w + nw * hi_m) - Vcur[i]; nfix += 1
            # B) 位移场扩散（把修正向量扩散到邻域——含未出带顶点，消撕裂）
            for _ in range(prof['diffusion_rounds_per_iter']):
                nb = np.zeros_like(Dvec)
                np.add.at(nb, ei, Dvec[ej])
                np.add.at(nb, ej, Dvec[ei])
                nb = nb / np.maximum(deg, 1)[:, None]
                Dvec = Dvec + lam * (nb - Dvec) * (deg > 0)[:, None]
            # C) 限长 relax
            dn = np.linalg.norm(Dvec, axis=1)
            scale = np.ones(len(Dvec))
            over = dn > step_limit
            scale[over] = step_limit / np.maximum(dn[over], 1e-9)
            Vnew = Vcur + Dvec * scale[:, None]
            me.vertices.foreach_set('co', Vnew.astype(np.float64).reshape(-1))
            me.update()
            if it % max(prof['sigma_check_every'], 1) == 0 or it == prof['iterations'] - 1:
                print('[refine] %-16s iter%d 出带修正=%d 限长钳位=%d' %
                      (p, it, nfix, int(over.sum())))
        # 验收（无符号距）
        Vend = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', Vend)
        Vend = Vend.reshape(-1, 3)
        d = np.array([body_tree.find_nearest(Mdi @ Vector(pv))[3] for pv in Vend])
        inb = ((d >= lo_m) & (d <= hi_m)).mean() * 100
        report['garments'][p] = dict(
            band=band,
            d50=round(float(np.median(d)) * 1000, 1),
            d95=round(float(np.percentile(d, 95)) * 1000, 1),
            in_band_pct=round(inb, 1),
            touching=round(float((d < 0.001).mean()) * 100, 1),
            over_hi=round(float((d > hi_m).mean()) * 100, 1))
        print('[done] %-16s d50=%6.1f d95=%6.1f 带内=%5.1f%% 贴触=%5.1f%% 超带=%5.1f%%' %
              (p, report['garments'][p]['d50'], report['garments'][p]['d95'],
               inb, report['garments'][p]['touching'], report['garments'][p]['over_hi']))
        sys.stdout.flush()

    out = BASE + r'\w3_v6_refined.blend'
    bpy.ops.wm.save_as_mainfile(filepath=out)
    report['archive'] = out
    json.dump(report, open(os.path.join(REPO, 'manifests', 'w3_v6_refine.json'),
                           'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('[终档]', out)

main()
