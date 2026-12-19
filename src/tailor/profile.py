# 用途: tailor 参数表——部位×贴身度阈值、材质软硬分级规则、求解器权重；可被 manifests/tailor_profile.json 覆盖
# 运行: load_profile(path) 深合并 JSON 到默认表；阈值一律 mm（报告口径），代码内转米（lessons L4）
import copy
import json
import re

DEFAULT_PROFILE = {
    "version": 1,
    # ---- 部位 × 贴身度 ----
    # tight_mm: 源净距 ≤ 此值 → 贴身(skin)，全量跟随新素体表面、保持绝对净距
    # loose_mm: 源净距 ≥ 此值 → 自由(free)，只跟骨骼形变 + 保形，靠碰撞闸防穿
    # clear_mm: 与新素体的最小间隙（穿模判据的容差也用它）
    "regions": {
        "default":   {"tight_mm": 4.0, "loose_mm": 25.0, "clear_mm": 0.5},
        "finger":    {"tight_mm": 1.5, "loose_mm": 6.0, "clear_mm": 0.2},
        "hand":      {"tight_mm": 2.0, "loose_mm": 10.0, "clear_mm": 0.3},
        "forearm":   {"tight_mm": 3.0, "loose_mm": 18.0, "clear_mm": 0.4},
        "upper_arm": {"tight_mm": 3.0, "loose_mm": 18.0, "clear_mm": 0.4},
        "shoulder":  {"tight_mm": 4.0, "loose_mm": 25.0},
        "breast":    {"tight_mm": 4.0, "loose_mm": 25.0},
        "chest":     {"tight_mm": 4.0, "loose_mm": 25.0},
        "abdomen":   {"tight_mm": 4.0, "loose_mm": 30.0},
        "hip":       {"tight_mm": 4.0, "loose_mm": 30.0},
        "thigh":     {"tight_mm": 3.0, "loose_mm": 20.0, "clear_mm": 0.4},
        "calf":      {"tight_mm": 3.0, "loose_mm": 20.0, "clear_mm": 0.4},
        "foot":      {"tight_mm": 3.0, "loose_mm": 15.0, "clear_mm": 0.4},
        "toe":       {"tight_mm": 2.5, "loose_mm": 12.0, "clear_mm": 0.3},
        "neck":      {"tight_mm": 3.0, "loose_mm": 15.0, "clear_mm": 0.4},
        "head":      {"tight_mm": 3.0, "loose_mm": 20.0},
    },
    # ---- 材质软硬 ----
    # 规则按顺序匹配「材质名」，再匹配「物体名」；先中先得。
    # soft  = 布料：可伸缩（相对局部体型比例 scale_min..scale_max），弯折自由
    # semi  = 皮革/鞋/腰带/项圈/链：高刚度、几乎不伸缩，可弯
    # rigid = 金属/纽扣/眼镜/光环/角：整块（连通域）只做相似变换，形状分毫不动
    "materials": {
        "rules": [
            [r"metal|金属|金具|button|ボタン|buckle|バックル|glasses|眼鏡|メガネ|lens|レンズ|halo|ヘイロー"
             r"|horn|claw|jewel|宝石|gem|badge|バッジ|bell|鈴|(^|[_\s.])ring([_\s.]|$)|_ball|armor|アーマー|装甲", "rigid"],
            [r"shoe|shose|靴|boot|ブーツ|sole|ソール|belt|ベルト|collar|カラー|首輪|neck_?belt|neck_?band"
             r"|choker|チョーカー|leather|革|armband|腕章|strap|ストラップ|chain|チェーン|harness|garter|ガーター"
             r"|acc_|accessor|アクセ|装飾", "semi"],   # 饰品（ACC）不是布：金属件上的珐琅/背板不该随布拉伸
        ],
        "classes": {
            "soft":  {"stiffness": 1.0,  "scale_min": 0.90, "scale_max": 1.15},
            "semi":  {"stiffness": 8.0,  "scale_min": 0.97, "scale_max": 1.04},
            "rigid": {"stiffness": 40.0, "scale_min": 0.99, "scale_max": 1.01},
        },
        # 小而闭合的连通域（纽扣珠子铆钉）即使材质名没写也按 rigid 处理；0 关闭
        "small_closed_rigid_mm": 25.0,
        # 刚性岛只给「紧凑件」（包围盒对角 ≤ 此值）；更长的金属条/拉链仍是 rigid 刚度，但可随布弯
        "rigid_island_max_mm": 60.0,
        # rigid 件的整体缩放：body = 跟随局部体型比例；keep = 保持原尺寸
        "rigid_scale": "body",
    },
    # ---- 求解器 ----
    "fit": {
        "w_tight": 10.0,           # 贴身顶点的落位权
        "w_loose": 0.02,           # 自由顶点（只保形）的落位权，>0 防奇异
        "alpha_smooth_mm": 10.0,   # 贴身度在服装网格上扩散的物理半径（热核 σ；防同一片布跳档、防目标被贴身度台阶撕裂）
        "iterations": 14,          # 局部-全局（ARAP）外层轮数
        "collision_start": 1,      # 从第几轮起启用碰撞活动集
        "collision_weight": 60.0,
        "rigid_weight": 200.0,     # 刚性岛形状匹配弹簧
        "attach_mm": 3.0,          # 小件贴大件（纽扣贴夹克/金属件贴腰带）判定距离
        "attach_weight": 25.0,
        "face_collision": True,    # 素体顶点 vs 服装三角面（粗网格袜子中间被皮肤顶穿）
        "face_collision_search_mm": 6.0,
        "face_collision_max_mm": 3.0,
        "coarse_cloth_mm": 5.0,    # 粗布阈值：服装边长 > 此值 → ①也检查素体面中心（弦垂 ≈ L²/8R，皮肤会在顶点之间透出）②被碰撞抬起的顶点贴合目标随之抬起；细布（裆布/指缝）两样都不做
        "layer_mm": 6.0,           # 外层件贴在另一件外 ≤ 此距离 → 跟随内层（链子在裙上、挂件在腰带上）
        "layer_weight": 8.0,
        "layer_fit_scale": 0.2,    # 被分层绑定的顶点：贴体目标权重乘此系数（先跟内层）
        # 叠穿碰撞：源上外层件在内层件外 ≤ 此距离（鞋头罩袜子、外套罩夹克）→ 外层不得穿进内层那片面
        "stack_mm": 15.0,
        "stack_clear_mm": 0.4,
        "target_smooth_mm": 5.0,   # 贴体目标位移在服装网格上做向量平滑的物理半径（去对应噪声）
        "rig_smooth_mm": 10.0,     # 骨骼跟随目标位移的物理平滑半径（去权重绘制噪声：一个尖角半刷髋骨半刷大腿骨会被捏扁）
        "rig_correct_mm": 30.0,    # 骨骼跟随目标按「贴身邻域的贴体趋势」修正的热核半径（骨骼映射与体表不一致时防混合撕裂）
        "rig_correct_trust": 0.5,  # 邻域平均贴身度达到此值即全量修正；更松的邻域按比例减弱（远离贴身处的自由下摆保持纯骨骼跟随）
        "attach_small_mm": 80.0,   # 「小件」= 刚性岛，或 包围盒对角 ≤ 此值 且 面积 ≤ 最大件 2%
        "attach_small_area": 0.02,
        "fix_source_penetration": False,   # 源上就嵌肉的点：False=原样搬（源缺陷不算新病）
        "source_pen_tol_mm": 0.5,
        "pcg_tol": 1e-7,
        "pcg_maxiter": 3000,
    },
    # ---- 素体对应场（源素体 → 新素体）----
    "correspondence": {
        "iterations": 4,
        "smooth_rounds": 10,
        "smooth_lambda": 0.5,
        "region_threshold": 0.1,
        "region_rings": 1,
        "top_regions": 2,
        "min_region_weight": 0.15,
        # 非刚性配准（ARAP 正则 + 点到面，数据权 w0→w1 几何退火）
        "register_iterations": 10,
        "register_w0": 0.3,
        "register_w1": 30.0,
        "register_scale_range": [0.8, 1.25],   # 相对骨长比的局部缩放允许区间（围度可与骨长不同步）
        "register_tangential": 0.15,           # 点到点成分（防沿边缘滑出开口）
        "register_max_mm": 40.0,               # 超此距离的配对不用
        "register_normal_dot": 0.2,            # 法向夹角过大的配对不用（防贴到对侧面）
    },
    # ---- 素体读取 ----
    "body": {
        "exclude_materials": r"internal|内蔵|organ",   # 体内结构（Aris 内蔵）不参与最近点/带号距
        "exclude_bones": r"内蔵",
        "keys": "author",                              # author=作者开键态 / zero=全归零
        "inside_max_mm": 60.0,                         # 带号距：离体超此值一律算体外（开放壳远场符号不可信）
        # 布桥包络：素体凹处（乳沟/胸下/臀缝/趾缝/解剖细节）只许沿法向外推、迭代到收敛填平；
        # 衣服绑定/跟随/碰撞都对包络，穿模仍对原始素体量。0 = 关
        "envelope_max_mm": 15.0,
        # 缝隙：顶点沿外法向射线在此距离内又打到自身 = 两壁相对的窄缝（会阴裂/并拢的趾/乳下贴合），布跨过不进入
        "crevice_mm": 2.5,
        "crevice_cap_rings": 1,
        # 小洞（切掉内部结构留下的开口、零宽缝）对布面一律缝合：洞边对网格算子是凸崖，旁边的沟永远填不平
        "fill_holes_max_mm": 100.0,
        "envelope_rounds": 300,
    },
    "weld_mm": 0.01,
    # ---- 逐件覆盖：物体名正则 → {"material": "rigid", "tight_mm": 2, ...} ----
    "objects": {},
}


def _merge(a, b):
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict):
            _merge(a[k], v)
        else:
            a[k] = copy.deepcopy(v)
    return a


def load_profile(path=None, overrides=None):
    prof = copy.deepcopy(DEFAULT_PROFILE)
    if path:
        with open(path, encoding='utf-8') as f:
            _merge(prof, json.load(f))
    if overrides:
        _merge(prof, overrides)
    return prof


def region_param(prof, region, key):
    """Region-name ('thigh.L') aware lookup with fallback to 'default'."""
    part = region.split('.')[0] if region else 'default'
    r = prof['regions'].get(part, {})
    if key in r:
        return float(r[key])
    return float(prof['regions']['default'][key])


def object_override(prof, obj_name):
    out = {}
    for rx, ov in prof.get('objects', {}).items():
        if re.search(rx, obj_name or ''):
            out.update(ov)
    return out
