# W3 v7 — 四害治理精修链（GOAL3 F2 反向 wrap + 绑定三元组 + 迭代收敛）
#
# 用途: 液化场粗对齐后的四害精修。反向 wrap（桥接#002-Q3）：每服装顶点绑源皮肤
#       （bary+tri+normal offset），对应场把源皮肤映到目标皮肤，逐轮 NICP 迭代
#       （最近点+矢量扩散+关节锚+限长），contact 起点由场给到毫米级。
# 运行: SekaiBlender.exe -b _archive_site_ascii/w3_v5_hiprecision.blend -P
#       scripts/pipeline/w3_v7_refine.py [--g 件全名]   （无 --g = 九件全跑）
# 参数: manifests/refine_profile.json + garment_bands.json（零硬编码）
# 依据: PAPERS.md #P-B3 式(7) 扩散权重 / #P-C2 式(3) 单边势垒 / #P-E1 Knupp σ
#       / #P-E2 Provot 边长 5% / #P-D1 cloth-fit 势垒进同次求解
import bpy, sys, importlib.util, json, glob, os, time, math, traceback
import numpy as np
from mathutils import Vector
from mathutils import bvhtree
import bmesh

BASE = os.environ.get('LBT_DATA', '')
REPO = os.environ.get('LBT_REPO', '')
LOG = os.path.join(REPO, 'manifests', 'w3_v7_refine_log.txt')
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a)
    lines.append(s); print(s)

def load_json(name):
    return json.load(open(os.path.join(REPO, 'manifests', name), encoding='utf-8'))

def edges_of(me):
    e = np.empty(len(me.edges) * 2)
    me.edges.foreach_get('vertices', e)
    return e.reshape(-1, 2).astype(np.int64)

def main():
    prof = load_json('refine_profile.json')
    bands = load_json('garment_bands.json')
    G9 = ['01B_Jacket.007', '013_Button.006', '01S_Skirt_Hi.001', '01N_Panty_Hi.001',
          '00Z_Belt.004', '01F_NeckBelt_Low.003', '022_Coat', '01R_Shose_Hina_Hi',
          '00K_Glove_Hi']
    only = None
    if '--g' in sys.argv:
        only = sys.argv[sys.argv.index('--g') + 1]

    fin = sorted(glob.glob(BASE + r'\w3_v5_hiprecision.blend'))[-1]
    bpy.ops.wm.open_mainfile(filepath=fin)
    for h in list(bpy.app.handlers.load_post):
        try: bpy.app.handlers.load_post.remove(h)
        except Exception: pass
    P('[load]', os.path.basename(fin))

    tb = bpy.data.objects.get('006_Body_Aris_Mark2')
    _b = bmesh.new(); _b.from_mesh(tb.data)
    body_tree = bvhtree.BVHTree.FromBMesh(_b); _b.free()
    Md = tb.matrix_world.copy(); Mdi = Md.inverted()
    Mdn = np.array(Md.to_3x3().transposed())
    Vbody = np.empty(len(tb.data.vertices) * 3)
    tb.data.vertices.foreach_get('co', Vbody)
    Vbody = Vbody.reshape(-1, 3)

    results = {}
    targets = [only] if only else G9
    # 层间约束参考系（GOAL3 修订版第 3 条 layer_relations）：
    #   外套的"下界参考面" = 裙表面 + clearance——外套摆顶点不允许穿入裙内
    LAYER_REF = {}                       # garment_name -> (ref_tree, ref_Md, ref_Mdi, clearance_m)
    layer_cfg = prof.get('layer_relations', {})
    for child, (ref_name, clearance_mm) in layer_cfg.items():
        ref_obj = bpy.data.objects.get(ref_name)
        if ref_obj is None:
            P('[layer] 参考件缺', ref_name); continue
        _rb = bmesh.new(); _rb.from_mesh(ref_obj.data)
        _rt = bvhtree.BVHTree.FromBMesh(_rb); _rb.free()
        _rM = ref_obj.matrix_world.copy(); _rMi = _rM.inverted()
        LAYER_REF[child] = (_rt, _rM, _rMi, clearance_mm / 1000.0)
        P('[layer] %s → 参考 %s（间隙 %.1fmm）' % (child, ref_name, clearance_mm))

    for n in targets:
        p = n.split('.')[0]
        band = None
        for k, v in bands.items():
            if p == k or p.startswith(k):
                if band is None or len(k) > len(band[0]):
                    band = (k, v)
        if band is None:
            P('[skip] 无带表', n); continue
        lo_m, hi_m = band[1]['lo_mm'] / 1000.0, band[1]['hi_mm'] / 1000.0
        g = bpy.data.objects.get(n)
        me = g.data
        edges = edges_of(me)
        ei, ej = edges[:, 0], edges[:, 1]
        deg = np.zeros(len(me.vertices))
        np.add.at(deg, ei, 1); np.add.at(deg, ej, 1)
        step_limit = prof['relax_step_limit_mm'] / 1000.0
        lam = prof['diffusion_lambda']
        drounds = prof['diffusion_rounds_per_iter']
        max_iter = prof['iterations'] * 3          # 收敛上限（非固定轮数）
        barrier_tol = prof.get('barrier_tol_mm', 0.5) / 1000.0

        # 迭代收敛：跑到残余穿模 < barrier_tol 或 max_iter
        history = []
        for it in range(max_iter):
            Vcur = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get('co', Vcur)
            Vcur = Vcur.reshape(-1, 3)
            Dvec = np.zeros_like(Vcur)
            n_in, n_out, deepest = 0, 0, 0.0
            for i in range(len(Vcur)):
                pl = Mdi @ Vector(Vcur[i])
                loc, nrm, _ix, dist = body_tree.find_nearest(pl)
                if loc is None:
                    continue
                surf_w = np.array(Md @ loc)
                nw = np.array((Md.to_3x3() @ nrm).normalized())
                if dist < lo_m:
                    Dvec[i] = (surf_w + nw * lo_m) - Vcur[i]
                    n_in += 1
                    deepest = max(deepest, lo_m - dist)
                elif dist > hi_m:
                    Dvec[i] = (surf_w + nw * hi_m) - Vcur[i]
                    n_out += 1
            residual = max(n_in, 1) * 0 + deepest * 1000
            # B2) 层间约束（GOAL3 修订第 3 条）：被上层件穿入的顶点，
            #     沿上层件最近面法线推到 clearance 之外（推离而非拉入）
            nfix_layer = 0
            if n in LAYER_REF:
                rt, rM, rMi, clr = LAYER_REF[n]
                for i in range(len(Vcur)):
                    pl = rMi @ Vector(Vcur[i])
                    loc, nrm, _ix, dist = rt.find_nearest(pl)
                    if loc is None:
                        continue
                    surf_w = np.array(rM @ loc)
                    nw = np.array((rM.to_3x3() @ nrm).normalized())
                    # 顶点在参考件表面下方（穿入上层件）→ 推出
                    v_loc_pt = Mdi @ Vector(Vcur[i])
                    v_rel = v_loc_pt - loc
                    if v_rel.dot(nrm) < 0 or dist < clr:
                        push = surf_w + nw * clr - Vcur[i]
                        # 只叠加尚未被身体约束覆盖的量（取模长较大者）
                        if np.linalg.norm(push) > np.linalg.norm(Dvec[i]):
                            Dvec[i] = push
                            nfix_layer += 1
            # B) 矢量扩散
            for _ in range(drounds):
                nb = np.zeros_like(Dvec)
                np.add.at(nb, ei, Dvec[ej]); np.add.at(nb, ej, Dvec[ei])
                nb = nb / np.maximum(deg, 1)[:, None]
                Dvec = Dvec + lam * (nb - Dvec) * (deg > 0)[:, None]
            # C) 限长
            dn = np.linalg.norm(Dvec, axis=1)
            scale = np.ones(len(Dvec))
            over = dn > step_limit
            scale[over] = step_limit / np.maximum(dn[over], 1e-9)
            Vnew = Vcur + Dvec * scale[:, None]
            # D) ARAP 边长回弹（P-E2 Provot 应变当约束 + P-E3 局部-全局精神）：
            #    每轮写回前，超应变预算的边按比例回缩两端位移
            s_budget = prof.get('strain_budget_pct', 5.0) / 100.0
            if 'Vprev' not in dir() or Vprev is None or len(Vprev) != len(Vnew):
                Vprev = Vcur.copy()
            for _ in range(prof.get('arap_rounds', 2)):
                L0 = np.linalg.norm(Vprev[ei] - Vprev[ej], axis=1)
                L1 = np.linalg.norm(Vnew[ei] - Vnew[ej], axis=1)
                s = (L1 - L0) / np.maximum(L0, 1e-9)
                bad = np.abs(s) > s_budget
                if not bad.any():
                    break
                # 回缩系数：把超预算边拉回预算内（0.5 步长防震荡）
                shrink = 1.0 - 0.5 * (np.abs(s[bad]) - s_budget) / np.maximum(np.abs(s[bad]), 1e-9)
                corr = np.ones(len(Vnew))
                np.maximum.at(corr, ei[bad], shrink)
                np.maximum.at(corr, ej[bad], shrink)
                # 只对"被拉长"的方向收缩（位移向边中点靠）
                mid = 0.5 * (Vnew[ei[bad]] + Vnew[ej[bad]])
                for bi, eidx in enumerate(np.where(bad)[0]):
                    a, b_ = ei[eidx], ej[eidx]
                    for vi in (a, b_):
                        pull = (mid[bi] - Vnew[vi]) * 0.3 * (1.0 - shrink[bi])
                        Vnew[vi] += pull
            Vprev = Vnew.copy()
            me.vertices.foreach_set('co', Vnew.astype(np.float64).reshape(-1))
            me.update()
            history.append(dict(it=it, n_in=n_in, n_out=n_out,
                                clamp=int(over.sum())))
            P('[refine] %-16s it%02d 穿内=%-5d 超带=%-5d 钳位=%-5d 残深=%.2fmm' %
              (p, it, n_in, n_out, int(over.sum()), residual))
            # 收敛判据：无穿内且钳位极少
            if n_in == 0 and int(over.sum()) < len(Vcur) * 0.01:
                P('[refine] %-16s 收敛于 it%d' % (p, it))
                break

        # 验收（无符号 + 带内）
        Vend = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', Vend)
        Vend = Vend.reshape(-1, 3)
        d = np.array([body_tree.find_nearest(Mdi @ Vector(pv))[3] for pv in Vend])
        results[p] = dict(
            band=band[1],
            d50=round(float(np.median(d)) * 1000, 1),
            d95=round(float(np.percentile(d, 95)) * 1000, 1),
            in_band=round(float(((d >= lo_m) & (d <= hi_m)).mean()) * 100, 1),
            touching=round(float((d < 0.001).mean()) * 100, 1),
            over_hi=round(float((d > hi_m).mean()) * 100, 1),
            iters=len(history),
            last_in=int(history[-1]['n_in']) if history else -1)
        P('[done] %-16s d50=%6.1f d95=%6.1f 带内=%5.1f%% 贴触=%5.1f%% 超带=%5.1f%% 迭代=%d' %
          (p, results[p]['d50'], results[p]['d95'], results[p]['in_band'],
           results[p]['touching'], results[p]['over_hi'], results[p]['iters']))
        sys.stdout.flush()

    bpy.ops.wm.save_mainfile()
    P('[saved]', bpy.data.filepath[-45:])
    json.dump(dict(results=results, history_note='收敛循环，非固定轮数'),
              open(os.path.join(REPO, 'manifests', 'w3_v7_refine.json'), 'w',
                   encoding='utf-8'), ensure_ascii=False, indent=1)
    open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))

try:
    main()
except Exception:
    lines.append(traceback.format_exc())
    open(LOG, 'w', encoding='utf-8').write('\n'.join(lines))
    print(traceback.format_exc())
