# 素体换装：研究方向定稿（2026-10-24）

本文是「继续研究角色的换装」的方向性文件。输入＝多轮实战记录挖掘 + 工作区 5 份既有研究报告交叉复核 + 外部文献核验。
只读调研，未改任何几何与代码。

---

## 0. 背景与现状（一段话）

目标：把 A 体型的服装（Kei_制服1.0 / Hina_Uniform_1.0 / Elaina 全套）穿到 B 体型素体（Aris/爱丽丝）身上，保版型、不畸变、可穿 PMX/MMD、可动画。
当前在产档：`archive/recovery/ALIS_glove_20261005T205420.blend`（13 件已贴，含靴筒加粗、鞋内衬、手套相似变换、袖子膨胀、夹克 conform）。
工具链：`tools/kei_outfit_transfer.py`（503KB，90+ 个 `kot_*` 动词）+ 前身 `tools/elaina_outfit_transfer.py`（`ec_*`，约 3500 行试验史）。
会话依据：`1bedd70a`（Kei/Hina→Aris 主战场，79 轮）、`4fff2a29`（Elaina→Aris，`ec_` 时代）、`b2d670d6`（PMX 部件替换+软体物理）。

## 1. 已经钉死的技术结论（不许重做，直接引用）

### 1.1 处置顺序律（两次独立会话实测一致）

```
bake_xform（烘手捏矩阵）
→ 骨骼映射+权重换组（绝不重算权重）
→ 相似变换粗对齐（kot_wrapfit / ec_fit）
→ A-P 前后向对中（ec_ap_shift）
→ 刚性搜索（ec_seat：损失 0.297→0.037，零畸变）
→ 逐点净距带（矢量场扩散，不是标量）
→ 限长 relax（只收超长棱）
→ （最后才是）subdivide + re-baseline
```

**"逐点解算修不了刚性错位——它会把偏移抹进形状里"** 是这条顺序的全部理由。

### 1.2 误差结构（本仓库最值钱的定量发现）

- **一个参数（沿皮肤法线等距外推 X mm）吃掉 67~72% 误差能量** → 三件主病（袜/夹克/手套）是"整件偏小"，不是形状错。
- 逐站**径向**外推只吃 3.8%（基向量选错：埋入方向是皮肤法线不是离轴径向）。
- 作者体型键对袜子/夹克/手套权威 <10%（是 1~2mm 微调量级，不是 7mm 撑筒量级）；裙子例外 82%。
- **平滑与覆盖在当前网格密度下互斥**：袜子要 100% 达标 = p99 应变 +100%（撕裂）；≤1% 应变只治 60%。1,332 顶点摊不开整圈 +7mm（周长 +16%）。

### 1.3 判据体系（G1~G19 护栏，散见四份报告，此处归并）

| 类 | 结论 |
|---|---|
| 内外判定 | 射线奇偶（多向投票，不一致率 0.13%），非法线符号（背面片把"埋 8mm"报成"离 8mm"） |
| 开放壳 | 奇偶会跳变 → 缝合成闭合体积的带符号间隙（`kot_bodyproxy` 三重自检） |
| 双向 | 只看内嵌是瘸的；外浮同样要量（Aris 比 Elaina 薄，默认偏松悬空） |
| 可见性 | 隐藏身体部件读数虚低 → 拒测（`_blind()`）；alpha=0 的隐形件拒收当 hidden_by 盾牌 |
| 撕裂闸 | 位移场粗糙度 p99 >10mm（薄件 5mm）拒写，**闸必须前移到任何写之前** |
| 评估壳 | 基架干净 ≠ 成品干净：SUBSURF 把笼内收最多 20mm；基架越贴壳层越陷（1.33%→2.24%）；量必须量评估壳，KDTree 重映射回基架写 |
| 回退 | Python 改顶点不进 undo 栈 → 唯一回退 = 参数快照 + 确定性重放 + 时间戳 .blend |
| 破坏闸 | 空基线拒删、删除量过半拒删（一次事故差点删光 317 件） |
| 权重 | 搬运后 live_loss==0 / per_vertex_sum==1 / orphans==[] 三断言 |
| 边面分布 | 棱长分位、跨棱折角、>150° 折棱计数、边界环 scallop（净距完全看不见的失败类） |

### 1.4 保版型的唯一机制

**逐顶点源间隙签名**（`ec_gap_signature` → npz，现档 `gap_sig_hina.npz`）：把作者每件衣服的原始离体距离存下来，pull-in 阈值 = `max(float_max, authored_gap + slack)`。
没有它，收紧松量会把本该悬空的裙摆/吊带拽成漆皮；有了它才能判"Bra 悬空 35mm 是作者原样、Pantsu 悬空 34mm 才是缺陷"。
适用边界：只适用于贴身衣片；头/颈/手件本就离皮 3~12cm（住在头发里），不适用。

### 1.5 已判负的执行器（不要回头）

离轴径向标量（路线 C）、拉普拉斯逐点标量（路线 B）、HoTools 双 cage RBF（畸变 5–9 倍）、裸 Shrinkwrap/Data Transfer 单向投影、全局 float_max 收紧、未钳步 bmesh 拉普拉斯（572mm 事故）、Surface Deform 用于薄小件、ρ 无量纲归一（刚性层误差 <2%，绝对 mm 就够）。

## 2. 当前卡点（1bedd70a 会话末尾的精确现场）

1. **「贴完再分件」三处代码已修完并验证**：
   - `_clone_part` 携带形态键（实测 4 键逐点偏差 0.00e+00）；
   - `kot_merge_clean` 判据改 `_srcm_victims()`（旧判据会把 6 个已贴副本一起删掉）；
   - `kot_merge(apply=False)` 不再无条件真删；A9 顶点区间记录已加。
2. **两个新 bug 等放行**（未动）：
   - (a) `kot_merge` 在当前会话合不动：`Hina_制服1.0_合件源` 集合被视口禁用 → join 只合活动件那一片。修法 = 建期间临时启用集合 + join 前断言选中数==副本数。
   - (b) 预演清理漏件（14 个 `KOTTMP_*` 已手工清掉）。修法 = 按 `KOTTMP_` 前缀全清 + 放进 finally。
3. **分件路线已钉死可行性**：PMX 71 材质块 ↔ 场景 71 编号件三角面数 100% 对上（`hina_pmx_pieces.json` 台账）；`object.join` 保顶点连续 + 材质槽 1:1 → 按材质分件可机械复现，切完对台账面数自检，不一致拒收。
4. **悬而未决的执行决策**：`kot_undo(apply=True)` 拆掉当前 13 件重贴（回退点已存），重贴时补上**一直没做的 subdivide + re-baseline**。
5. **授权无障碍**：Hina PMX 允许修改/二创/商用/转格式，禁原样再分发，标 © Tarara Tarako 2022。出厂 alpha=0 的猫耳/尾/靴重贴后要重跑 `kot_alpha`。

## 3. 技术方向分析（核心章节）

方向按"离产线远近"排序，前两条是主干。

### 方向一：密度瓶颈攻关（真瓶颈，最高优先）

**问题本质**：袜子/手套这类高曲率细件网格太稀（1,332 / 2,108 顶点），任何光滑场只能二选一（覆盖 vs 平滑）。
**文献对应**：逐点法向偏移不可积（Sorkhine Laplacian Surface Editing；Botsch & Sorkine TVCG 2008），线性变分场的固有缺陷就是体积收缩+位移相交伪影——手指/管状件正是位移必相交处。
**路线**：
1. `kot_refine` 加密（细分一级）→ **必须重跑** `kot_gapsig`/`kot_quality` 基线（细分本身让壳往里缩，签名失效，要按重心坐标迁签名 npz）；
2. 加密后在新拓扑上重跑 conform 链，平滑场才有分辨率摊开高频分量；
3. 袜子特殊：需要的是低频大幅值（整圈 +7mm 半径 = 周长 +16%），加密救一半——先接受一次等距形变再精修，或换皮路线（`kot_reskin`，09-30 试过放弃，可再评估）。
**铁律**：先纯切向（不动拓扑，签名安全），后重拓扑（先迁签名）。

### 方向二：判据口径升级（便宜且先做，不动几何）

- 应变从"矢量扩散范数"改成**逐三角 σ₁/σ₂ + scaled Jacobian>0**（Knupp 网格质量度量；负值=翻面）；
- 布料侧边长伸缩比硬上限 ≲1–5%（Provot 1995；Bender 不可拉伸布料）——现有 5% 预算与文献一致但空间错了；
- 做法：先拿历史定稿件跑对照，看两套口径差多少，再定新预算。保留现有 p99 作对照列。

### 方向三：目标端参数化（换素体=加档位）

`ARIS_RIG/ARIS_ROOT` 并入 `PROFILES` + 修 `:1705`/`:2062` 两处字面量。之后任何新素体（第三具身体）= 配表工作，不是重写。
这也是"研究方向"的规模化前提：不参数化，每具新身体都要重付一遍学费。

### 方向四：新执行器（本构建已有能力、未在我们的数据上跑过）

按性价比排序（全部"能力在构建里已验证、数据上零次"）：
1. `LAPLACIAN_DEFORM` + 锚环顶点组（裙摆/靴口/袖口/指根环）——移动的是环不是点；
2. 分件 `MESH_DEFORM` cage（每根手指一个细胶囊 cage）——调和坐标，平滑由基函数担保（皮克斯 Harmonic Coordinates 就是它）；
3. `SHRINKWRAP` Normal Projected + Offset + 顶点组限幅——袜子/靴内衬的恒定间隙场；
4. Armature 之后挂 `CORRECTIVE_SMOOTH`（Scale>1，rest 绑定）——治摆姿势后的失真（当前全在 rest 姿态是侥幸，HANDOFF 记录 rest 空间 75.1% vs 冻结姿态 98.1%）；
5. `mesh_data_transfer` 扩展——已定稿解算跨身体搬运，省掉重解（拓扑不同走搜索模式，精度未测）。

### 方向五：外部求解器（中期备选）

- [cloth-fit（SIGGRAPH 2025 Intersection-free Garment Retargeting）](https://github.com/Huangzizhou/cloth-fit)：PolyFEM 后端，`similarity_penalty_weight`/`curve_center_target_weight`/`barrier_stiffness`，把碰撞当势垒写进同一次求解——正是文献口径的"正解顺序"第三步。**代价**：需 Blender 外的 Python 环境与编译依赖，本机未测。
- libigl（ARAP/双调和/BBW/delta mush）> pmp-library > Open3D `deform_as_laplacian`；[BBW（Jacobson 2011）](https://igl.ethz.ch/projects/bbw/)就是给平滑场加局部性上界的权重。
- 定位：它们解决的是"场迁移把 contact 起点从厘米级拉到毫米级，contact 带降级为精修器+裁判"。等方向一二收口、判据换轨后再上，别现在引第三方复杂度。

### 方向六：合法定稿层（不是失败）

MMD 社区通行做法：残留穿模（手套指缝 3 处 7~8mm、手腕皮带）用**材质 ON/OFF morph 藏掉**，记进台账。这是社区认的定稿方式，与"解掉"同等级。
另：rest 姿态之外的一切数字都会变——摆姿势前重烘代理（`kot_bodyproxy` 位姿变了要重烘）。

### 方向七：贴完再分件（自研顺序，无先例）

文献里没有"先贴后拆"的先例（两轮调研确认），靠无损审计兜底：
- A9 顶点区间 + 材质槽面数台账双重外部真值；
- 切完逐片比面数对 `hina_pmx_pieces.json`，不一致拒收；
- 分件后 `CONFORM_TIERS`/`CLASS_FIX`/`gap_sig_hina.npz`/`kot_exam` 都按件名+顶点数索引，新件名要同步补表，否则静默退回"半贴身"档。

## 4. 研究方向裁决（建议的执行顺序）

```
R1  修 bug (a)(b)（合件集合视口禁用 + KOTTMP 清理进 finally）    ← 地基，半小时级
R2  判据换轨 σ₁/σ₂ + scaled Jacobian，历史定稿件跑对照           ← 零几何风险
R3  目标端参数化（PROFILES 化 + 修两处字面量）                   ← 零几何风险
R4  kot_undo 拆旧 → 原件重搬 → 重贴（顺序：作者键→刚体/相似→低阶→
    局部刚性新执行器→conform 收边），同时补 subdivide+re-baseline  ← 主战场，有回退点
R5  密度瓶颈：手套先试（refine→re-baseline→elastic），袜子三选一
    （等距形变/加密后治 60%/换皮）待拍板                          ← 真瓶颈验证
R6  新执行器逐个上数据（锚环 LAPLACIAN_DEFORM → 指 cage → SHRINKWRAP 间隙场
    → CORRECTIVE_SMOOTH 挂 Armature 后）                         ← 每个先手套试、渲出来再定
R7  贴完再分件（A9 + 材质台账 + 无损审计 + 补索引表）              ← 在 R4 之后
R8  残差 morph 藏掉层（材质 ON/OFF）+ 台账                         ← 收尾定稿
R9  （远期）cloth-fit / libigl ARAP 外部求解器试点                 ← 判据换轨后再说
```

R1–R3 是无几何风险的工程收尾；R4–R5 是真瓶颈攻关；R6 是执行器梯度；R7–R8 是产线闭环。R9 前置条件是 R2 完成。

## 5. 明确的未知清单（诚实账）

1. R4 的 `kot_undo` 会不会连带删 `Hina_鞋_内衬`（271 顶点，无 kot_ 键）——执行前先数它点到的对象清单。
2. 材质切在族内材质↔片非 1:1 的族上会不会退化（外套族 065_黄 是饰片，边界未必干净）。
3. 分件后接缝连续性：理论无缝（同一套位移带走），材质边界与网格边界不重合时露缝——未实测。
4. 位移后的互穿代价未量：袜子外推 7mm 会顶鞋内壁，`kot_clash` 要重跑。
5. 按材质切在 PMX 层面会开缝（跨片共享顶点普遍，合计唯一顶点 148k vs 78,745）——但场景层面每片本就独立物体，切片轴是材质/面块不是 PMX 顶点区间。
6. cloth-fit / libigl 本机可装性未测；`mesh_data_transfer` 跨拓扑精度未测。
7. 层间账：袜子/手套外层穿模里有多少被鞋/夹克/裙挡着（covered 列只统计了"埋肉同时被盖"）。
8. 全部数字取在当前位姿；动画/抬手弯腰后结论会变。

## 6. 信源

内部（工作区 `data/_scratch/`）：
- `research_refit_then_split.md`（10-13，重贴+分件可行性）
- `research_body_swap_fit.md`（10-13，三源调研：本机构建实测+57 动词判据+外部文献）
- `research_conform_summary.md`（10-02，批量顶点适配：误差结构/密度互斥/算子盘点）
- `research_prior_sessions.md`（10-02，四会话挖掘：ec_ 家族史+G1~G19+配方原话）
- `tools/kei_outfit_transfer.py`（90+ 动词头注释，口径自述）
- 会话：`历史实战记录`

外部（本次核验在案）：
- [Intersection-free Garment Retargeting, SIGGRAPH 2025 / cloth-fit](https://github.com/Huangzizhou/cloth-fit)（[论文 PDF](https://cims.nyu.edu/~zh1476/assets/img/research/cloth/paper.pdf)、[补充材料](https://cims.nyu.edu/gcl/papers/2025-Garment-Supplemental.pdf)）
- [Bounded Biharmonic Weights for Real-Time Deformation (Jacobson et al. 2011)](https://igl.ethz.ch/projects/bbw/bounded-biharmonic-weights-siggraph-2011-slides-jacobson-et-al.pdf)
- [BG3 Lazy Tailor — Outfit Refitting Tools for Blender](https://github.com/V0ln0/BG3_Lazy_Tailor)（同类问题的游戏模组侧工具箱，参考其交互分层）
- [Dress Anyone: Automatic Physically-Based Garment Pattern Refitting (2024)](http://export.arxiv.org/abs/2405.19148)（板片级重合身，与我们的网格级路线互补）
- [LUIVITON: Learned Universal Interoperable Virtual Try-ON (TOG 2025)](https://dl.acm.org/doi/abs/10.1145/3811307)（学习派，供远期参照）
