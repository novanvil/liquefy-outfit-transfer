# 用途: tailor 在 Blender 内的入口——把源素体上的整套服装按「部位×贴身度×软硬」适配到新素体，出四害报告/渲染
# 运行: SekaiBlender.exe -b <新素体.blend> -P src/tailor/run_blender.py -- --job manifests/tailor_job_hina_to_aris.json [--apply --out X.blend]
#       （或 pip 的 bpy 模块：python src/tailor/run_blender.py --job ... --dst <新素体.blend>）
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from tailor import blender_io as BIO  # noqa: E402
from tailor import classify as CL  # noqa: E402
from tailor.correspond import BodyMap  # noqa: E402
from tailor.fit import Outfit, fit_outfit  # noqa: E402
from tailor.metrics import evaluate  # noqa: E402
from tailor.profile import load_profile  # noqa: E402


REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _expand(p):
    if not p:
        return p
    p = os.path.expandvars(os.path.expanduser(p)).replace('\\', os.sep)
    if not os.path.isabs(p) and not os.path.exists(p) and os.path.exists(os.path.join(REPO, p)):
        p = os.path.join(REPO, p)      # repo-relative (manifests/…)
    return p


def parse():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description='tailor: region/tightness/material aware garment refit')
    ap.add_argument('--job', help='job JSON (src/dst blends, bodies, garment list)')
    ap.add_argument('--src'), ap.add_argument('--dst')
    ap.add_argument('--src-body'), ap.add_argument('--dst-body')
    ap.add_argument('--garments', help='comma separated object names (overrides job)')
    ap.add_argument('--profile', help='profile JSON overriding the defaults')
    ap.add_argument('--apply', action='store_true', help='write geometry (default: dry run, report only)')
    ap.add_argument('--rebind', action='store_true', help='point garments at the target skeleton')
    ap.add_argument('--out', help='save result .blend here (never overwrites)')
    ap.add_argument('--report', help='write JSON report here')
    ap.add_argument('--npz', help='per-vertex diagnostics (alpha/tier/class/region/gaps)')
    ap.add_argument('--render-dir', help='Workbench before/after renders')
    ap.add_argument('--render-tag', default='tailor')
    a = ap.parse_args(argv)
    job = {}
    if a.job:
        with open(_expand(a.job), encoding='utf-8') as f:
            job = json.load(f)
    get = lambda k, d=None: getattr(a, k.replace('-', '_'), None) or job.get(k.replace('-', '_'), d)  # noqa: E731
    cfg = dict(src=_expand(get('src') or job.get('src_blend')), dst=_expand(get('dst') or job.get('dst_blend')),
               src_body=get('src-body'), dst_body=get('dst-body'),
               garments=(a.garments.split(',') if a.garments else job.get('garments', [])),
               profile=_expand(a.profile or job.get('profile')), job=job, args=a)
    return cfg


def main():
    cfg = parse()
    a = cfg['args']
    t0 = time.time()
    BIO.clear_load_handlers()
    if cfg['dst'] and os.path.abspath(bpy.data.filepath or '') != os.path.abspath(cfg['dst']):
        bpy.ops.wm.open_mainfile(filepath=cfg['dst'], load_ui=False)
    prof = load_profile(cfg['profile'], cfg['job'].get('profile_overrides'))
    dst_body = bpy.data.objects[cfg['dst_body']]
    dst_rig = BIO.rig_of(dst_body)
    print('[目标体] %s (%d v)  骨架 %s (%d 骨)' % (dst_body.name, len(dst_body.data.vertices),
                                             dst_rig.name, len(dst_rig.data.bones)))   # lessons L1
    got, missing = BIO.append_objects(cfg['src'], [cfg['src_body']] + list(cfg['garments']))
    if missing:
        print('[load] !! 源档里找不到: %s' % missing)
    src_body = got[cfg['src_body']]
    src_rig = BIO.rig_of(src_body)
    garments = [got[n] for n in cfg['garments'] if n in got]
    BIO.link_to_collection([src_body] + ([src_rig] if src_rig else []), 'TAILOR_ref_src')
    BIO.link_to_collection(garments, 'TAILOR_outfit')
    for g in garments:
        gr = BIO.rig_of(g)
        if gr is not None and gr.name not in bpy.context.scene.objects:
            BIO.link_to_collection([gr], 'TAILOR_ref_src')
    bpy.context.view_layer.update()
    print('[源体] %s (%d v)  骨架 %s   服装 %d 件' % (src_body.name, len(src_body.data.vertices),
                                             src_rig.name, len(garments)))

    # body shape-key state per side (job: src_body_keys / dst_body_keys; default profile body.keys).
    # e.g. Aris' ON_靴 bends her foot for her own heels — wrong target for Hina's flat shoes.
    kdef = prof['body'].get('keys', 'author')
    src_keys = cfg['job'].get('src_body_keys', kdef)
    dst_keys = cfg['job'].get('dst_body_keys', kdef)
    src_keys_reg = cfg['job'].get('src_body_keys_register')     # anatomy state for registration only
    print('[body] 键态 源 %s | 目标 %s%s' % (BIO.key_state(src_body, src_keys), BIO.key_state(dst_body, dst_keys),
          '' if src_keys_reg is None else ' | 源配准用 %s' % BIO.key_state(src_body, src_keys_reg)))
    src = BIO.read_body(src_body, src_rig, prof, src_keys, src_keys_reg)
    dst = BIO.read_body(dst_body, dst_rig, prof, dst_keys)
    print('[body] src faces %d (excluded %d)  dst faces %d (excluded %d: 体内结构)' %
          (len(src.F), int((~src.face_mask).sum()), len(dst.F), int((~dst.face_mask).sum())))
    bm = BodyMap(src, dst, BIO.read_rig(src_rig), BIO.read_rig(dst_rig), prof)
    rig_names = bm.xf.names
    pieces, subs = [], []
    for g in garments:
        gr = BIO.rig_of(g)
        if gr is not None and gr != src_rig:
            # garment on a sibling copy of the source skeleton (same names, same rest — checked)
            pass
        p, has_sub = BIO.read_piece(g, rig_names, 'author')
        pieces.append(p)
        if has_sub:
            subs.append(g.name)
    print('[outfit] SUBSURF 评估壳偏移: %s' % (subs or '无'))
    before = {g.name: p.V.copy() for g, p in zip(garments, pieces)}

    if a.render_dir:
        from tailor.render import render_views
        render_views([src_body] + garments, a.render_dir, a.render_tag + '_src')
        render_views([dst_body] + garments, a.render_dir, a.render_tag + '_before')

    outfit = Outfit(pieces, rig_names)
    res = fit_outfit(outfit, bm, prof)
    report = evaluate(res, bm, prof)
    report['inputs'] = dict(src_blend=os.path.basename(cfg['src'] or ''), dst_blend=os.path.basename(bpy.data.filepath),
                            src_body=src_body.name, dst_body=dst_body.name, src_rig=src_rig.name,
                            dst_rig=dst_rig.name, garments=[g.name for g in garments], missing=missing,
                            subsurf_offset=subs, src_body_keys=BIO.key_state(src_body, src_keys),
                            src_body_keys_register=None if src_keys_reg is None else BIO.key_state(src_body, src_keys_reg),
                            dst_body_keys=BIO.key_state(dst_body, dst_keys))
    report['solver'] = dict(seconds=round(res.seconds, 1), history=res.history,
                            bone_common=bm.xf.n_common, bone_inherited=bm.xf.n_inherited)
    report['classes'] = _class_summary(res, outfit, bm)

    if a.apply:
        writes = {}
        V = res.out_V
        for oi, (g, p) in enumerate(zip(garments, pieces)):
            sl = slice(outfit.ranges[oi], outfit.ranges[oi + 1])
            writes[g.name] = BIO.write_piece(g, V[sl], before[g.name])
        report['writes'] = writes
        bad = [k for k, v in writes.items() if not v['ok']]
        print('[write] %d 件写入，读回失败 %d %s' % (len(writes), len(bad), bad))
        if a.rebind:
            moved = {g.name: (before[g.name], V[outfit.ranges[oi]:outfit.ranges[oi + 1]])
                     for oi, g in enumerate(garments)}
            gb = BIO.graft_bones(dst_rig, src_rig, garments, bm.xf, moved)
            report['grafted_bones'] = gb
            print('[rebind] 目标骨架补骨 %d 根（链根 %s），布料残差平移 p50 %.1fmm max %.1fmm%s' %
                  (len(gb['added']), gb.get('roots', {}), gb.get('shift_mm_p50', 0.0), gb['shift_mm_max'],
                   '' if not gb.get('unplaced') else '，无布可对齐 %d 根' % len(gb['unplaced'])))
            report['rebind'] = {g.name: BIO.rebind(g, dst_rig) for g in garments}
            lost = {k: v['verts_without_live_weight'] for k, v in report['rebind'].items() if v['verts_without_live_weight']}
            print('[rebind] 无有效权重顶点（S3 断言）: %s' % (lost or 0))
        if isinstance(dst_keys, dict):
            # the target body is left in the key state the outfit was fitted to (reported)
            report['dst_body_keys_set'] = BIO.set_key_values(dst_body, dst_keys)
            print('[body] 目标体键值已设为适配时的状态: %s' % report['dst_body_keys_set'])
        bpy.context.view_layer.update()
        if a.render_dir:
            from tailor.render import render_views
            render_views([dst_body] + garments, a.render_dir, a.render_tag + '_after')
            _closeups(dst_body, dst_rig, garments, a.render_dir, a.render_tag)
        if a.out:
            out = _expand(a.out)
            if os.path.exists(out):      # S2: timestamped snapshots only; S6: never SystemExit in Blender
                print('[save] !! %s 已存在，拒绝覆盖（未保存）' % out)
            else:
                if a.render_dir:
                    from tailor.render import cleanup
                    cleanup()            # the temporary render scene/camera stay out of the result file
                bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
                print('[save] ->', out)
    if a.report:
        os.makedirs(os.path.dirname(os.path.abspath(a.report)), exist_ok=True)
        with open(a.report, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=1, default=_json_default)
        print('[report] ->', a.report)
    if a.npz:
        np.savez_compressed(a.npz, X=res.X, x=res.x, alpha=res.alpha, tier=res.tier, vcls=res.vcls,
                            region=res.ids[:, 0], h=res.h, hs_u=res.hs_u, sd=res.sd_final, vobj=res.vobj,
                            exempt=res.exempt, F=res.Fw, region_names=np.array(res.regions.names),
                            obj_names=np.array(res.obj_names))
    _print_table(report)
    print('[tailor] total %.1fs' % (time.time() - t0))
    return report


def _class_summary(res, outfit, bm):
    out = {}
    for oi, name in enumerate(outfit.obj_names):
        m = res.vobj == oi
        if not m.any():
            continue
        regs = np.bincount(res.ids[m, 0][res.ids[m, 0] >= 0], minlength=len(bm.regions.names))
        top = [(bm.regions.names[i], int(regs[i])) for i in np.argsort(-regs)[:4] if regs[i] > 0]
        isl = sum(1 for v in res.islands if m[v[0]])
        out[name] = dict(verts=int(m.sum()),
                         material=dict(zip(CL.CLASSES, np.bincount(res.vcls[m], minlength=3).tolist())),
                         tier=dict(zip(CL.TIERS, np.bincount(res.tier[m], minlength=4).tolist())),
                         alpha_mean=round(float(res.alpha[m].mean()), 3),
                         gap_src_p10_p50_p90_mm=[round(float(v) * 1000, 1) for v in np.percentile(res.hs_u[m], [10, 50, 90])],
                         regions=top, rigid_islands=isl,
                         source_penetrating=int(res.exempt[m].sum()))
    return out


def _closeups(body, rig, garments, out_dir, tag):
    from tailor.render import render_views
    spots = [('upper', '上半身2', 0.42), ('hips', '下半身', 0.42), ('hand_L', '手首.L', 0.2),
             ('knee_L', 'ひざ.L', 0.32), ('foot_L', '足首.L', 0.26), ('shoulder_L', '腕.L', 0.3)]
    for nm, bone, ext in spots:
        b = rig.data.bones.get(bone)
        if b is None:
            continue
        c = np.array(rig.matrix_world @ b.head_local)
        render_views([body] + garments, out_dir, '%s_close_%s' % (tag, nm), azimuths=(0, 90),
                     res=(700, 700), center=c, extent=ext)


def _print_table(rep):
    cols = ('verts', 'penetration_new_pct', 'penetration_inherited_pct', 'konggu_pct', 'gap_dev_p95_mm',
            'flip', 'cond_p99', 'strain_rel_p99_pct')
    print('%-28s' % 'object' + ''.join('%14s' % c[:13] for c in cols))
    for k, v in list(rep['by_object'].items()) + [('TOTAL', rep['total'])]:
        print('%-28s' % k[:28] + ''.join('%14s' % (v.get(c) if v.get(c) is not None else '-') for c in cols))
    print('rigid residual %.2e mm | islands %d | attach drift %s | sharp folds %s' %
          (rep['rigid_residual_mm'], rep['rigid_islands'], rep['attachment_drift_mm'], rep['sharp_folds']))


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


if __name__ == '__main__':
    main()
