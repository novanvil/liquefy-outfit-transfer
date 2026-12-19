# 换素体后服装怎么贴合、且不发生怪异变形 —— 三源调研报告

日期 2026-10-13。三源＝①本机 Blender 5.3 实例实测 ②本仓库 57 个 `kot_*` 动词与历史判据记录 ③外部文档/论文/社区做法。
只读调研，未改动任何几何。

## 0. 先更正三条我此前说错或说漏的

1. **`object.transfer_mesh_data` 不是 Blender 第一方**。它来自已启用的扩展 `mesh_data_transfer`
   （`<USERPROFILE>\AppData\Roaming\SekaiBlender\5.3\extensions\user_default\mesh_data_transfer\`，1183 行 `mesh_data_transfer.py`），
   无参数、bl_label 是占位的 "Simple Object Operator"。官方手册那页 "Transfer Mesh Data" 指的是
   `object.data_transfer`，实测其说明＝"Transfer data layer(s) (weights, edge sharp, etc.)"，**只传数据层、不传形变**。
   → 结论：**Blender 没有第一方的 mesh-to-mesh 形变传递**，别指望它。
2. **目的端其实没写死**：目标骨架全走 `ARIS_RIG`（17 处引用），只有 2 处字面量漏在外面
   （`tools/kei_outfit_transfer.py:1705`、`:2062`），第 100-101 行注释「目的端固定：所有 profile 都是往爱丽丝身上搬」。
   → 换素体在代码上是「把 `ARIS_RIG/ARIS_ROOT` 挪进 `PROFILES` ＋ 修 2 处字面量 ＋ 新档位配表」，不是重写。
3. **当前场景停在 rest 姿态**（帧 1、无动作；左腕/右腕/上半身/センター pose 与 rest 差 0.0mm/0.0°）。
   所以今天手套把偏移写进 rest 空间形态键、实测与评估态数字完全对得上。
   但仓库 `data/_scratch/HANDOFF_20261002.md:40-44` 记着 rest 空间 75.1% vs 冻结姿态 98.1% ——
   **一旦摆姿势或做动画，"在评估态解、反旋回 rest" 就是硬前置**，现在是侥幸躲过。

## 1. 本构建实测：现成能用的执行器（我的 CLI 一个都没用过）

| 通道 | 状态 | 对本问题的意义 |
|---|---|---|
| `MESH_DEFORM`（cage＋晶格，调和坐标） | 有 | **平滑由基函数保证**，结构上做不出单顶点鼓包；支持嵌套内 cage 做局部控制 |
| `LAPLCIAN_SMOOTH` / `CORRECTIVE_SMOOTH` | 有（`SMOOTH_BY_LENGTH` 缺） | Corrective Smooth 官方定位就是**挂在 Armature 之后**修形变失真，带 Scale 补体积 |
| `SURFACE_DEFORM` | 有 | 手册明写失效条件："越偏离目标面越出伪影" → 只适合靴/袜这类贴壳件，**裙子夹克领带不能用** |
| `DATA_TRANSFER` / `object.data_transfer` | 有 | 可用 `Nearest Face Interpolated` 反查目标身体的 defgroup，**交叉校验我的改名映射表** |
| `SHRINKWRAP`（Normal Projected＋Offset＋顶点组限幅） | 有 | 恒定间隙场，替代我"逐点顶一下"的离散外推 |
| `object.sample_weights` / `weight_copy` / `transfer_weight` | 有 | 与「绝不重算权重」纪律冲突，**只准当校验、不准当生产** |
| `apply_modifiers_with_shape_keys`（已启用） | 有 | 落笔后烘形变时不吞形态键，补上 5.3 那条形态键写路径的坑 |
| HoTools：`ho.transfer_shape_keys`、`ho.mod_weight_merge_armatures`（融合骨架）、`ho.mod_weight_snap_matching_bone_heads`（吸附同名骨 Head） | 已启用 | 后两条正是「换素体」缺的骨架侧工具；RBF 那条已判负，别再用 |
| `mesh_data_transfer` 扩展（支持 topology 模式与 UV/最近面搜索、源/目标骨架分离） | 已启用 | **把定稿解算搬到另一具身体的现成通道**，不用自己写 |

## 2. 外部文献对我两个具体症状的解释（这是最值钱的一段）

- **逐点沿法线外推、迭代收敛 = 追自己的尾巴**，而且是数学上注定的：逐点法向偏移**不可积**
  （[Sorkine, Laplacian Surface Editing](https://igl.ethz.ch/projects/Laplacian-mesh-processing/Laplacian-mesh-editing/laplacian-mesh-editing.pdf)
  与 [Botsch & Sorkine, On Linear Variational Surface Deformation Methods, TVCG 2008](https://www.computer.org/csdl/journal/tg/2008/01/ttg2008010213/13rRUwvBy8P)）。
  今天实测 106→136 点、最深 8.2→10.7mm，就是它说的"不存在的那个不动点"。
- 同一篇 TVCG 把**体积收缩**和**位移向量相交处的伪影**列为线性变分场的固有缺陷——手指/管状件正是位移必相交的地方。
  我的路线 B（拉普拉斯标量）、路线 C（逐站径向）输在这里，不是参数没调好。
- **业界正解的顺序**和我今天撞出来的顺序一致，但第三步不同：
  (a) 先全局相似/刚体 → (b) 再**局部刚性（similarity/ARAP）能量＋导向曲线（裙摆/袖口/指根环）目标**，
  并且 **(c) 把碰撞当势垒写进同一次求解**，不是事后拿应变闸门拦。
  现成开源实现：[Intersection-free Garment Retargeting, SIGGRAPH 2025 / cloth-fit](https://github.com/Huangzizhou/cloth-fit)
  （PolyFEM，有 `similarity_penalty_weight`、`curvature/twist_penalty_weight`、`curve_center_target_weight`、`barrier_stiffness/dhat`）。
- 低阶替代方案：[皮克斯调和坐标 cage FFD](https://graphics.pixar.com/library/HarmonicCoordinatesB/)，
  也就是 Blender 的 Mesh Deform —— 平滑由基函数保证，是"可接受的低阶"。
- 局部刚性最好的可 Python 调用实现排序：
  [libigl（ARAP/双调和/bounded biharmonic/delta mush）](https://libigl.github.io/tutorial/) >
  [pmp-library `arap_deformation`](https://www.pmp-library.org/tutorial.html) >
  [Open3D `deform_as_laplacian`](https://www.open3d.org/html/tutorial/Advanced/mesh_deformation.html)；
  [bounded biharmonic weights (Jacobson 2011)](https://www.researchgate.net/publication/220184737_Bounded_Biharmonic_Weights_for_Real-Time_Deformation)
  存在的目的正是给平滑场加**局部性上界**。
- **指标口径要换**：文献用逐三角的奇异值/拉伸 (σ₁,σ₂)、条件数、**scaled Jacobian**（正值是有效性底线，负值＝翻面）
  （[Knupp, Algebraic Mesh Quality Metrics](https://dcc.uchile.cl/~cgallegu/cc60q/quality_meshes.pdf)），
  布料侧用边长伸缩比硬上限（[Provot 1995](https://graphics.stanford.edu/courses/cs468-02-winter/Papers/Rigidcloth.pdf)、
  [Bender 不可拉伸布料](https://animation.rwth-aachen.de/media/papers/2008-VRIPHYS-Parallel_Inextensible_Cloth.pdf)：≲1–5% 算近不可拉伸）。
  → 我的 5% 预算和文献一致；**但我的"应变"是矢量扩散范数，文献是特征值界**——同一件事的两种口径，后者才对得上"不畸变"。
  没找到任何"服装传递专用"的公开百分位阈值，我这套 p99 说法在文献之上，但走错了空间。
- **MMD 社区实际做法**（[miu-mmd](https://ameblo.jp/miu-mmd/entry-12881194515.html)、[pesca812](https://note.com/pesca812/n/n0478dab95a77)、
  [VPVP wiki](https://w.atwiki.jp/vpvpwiki/pages/125.html)、[blomaga 归档](https://site.nicovideo.jp/ch/userblomaga_thanks/archive/ar925418)）：
  先用 stance morph 转 T-pose 再改尺寸（A-pose 大改会毁手臂）；用「比較用モデル表示」只把**服装**贴到身体上；
  骨权重不重算；**残留穿模是"藏掉"不是"解掉"**——材质 ON/OFF morph 或按骨隐藏。
  → 手套指缝那 3 处 7~8mm、手腕那条皮带，社区答案就是 morph 藏掉，这是合法定稿而不是失败。

## 3. 本仓库已经付过学费的结论（别重做）

- 已判负的执行器：离轴径向标量（路线 C，只吃 3.8% 误差能量）、拉普拉斯逐点标量（路线 B）、
  HoTools 双 cage RBF（畸变 5–9 倍）、贴身件上的"逐点法向外推＋事后应变闸门"（要 52% p99 应变才够，闸门拒落＝在提示该换执行器）。
- 已判赢：**一个参数（沿皮肤法线等距外推）吃掉 67–72% 误差能量**；刚性一次把损失 0.297→0.037 且零畸变
  （`research_conform_summary.md:47-53, 159-160`）。今天手套再验一次：相似变换 1511→106 点、四项判据同向改善。
- **仓库早就写下、但我们一直没做的那一步**：`research_conform_summary.md:85-101` ——
  袜子朴素 100% 达标但 p99 应变 +100.8%，smooth-108 只剩 59.7% 覆盖，结论是
  **"在当前网格密度下，平滑度与覆盖率互斥"**；而 `research_conform_summary.md:186` 规定的顺序里
  第三步之后明确是 **(subdivide + re-baseline)** —— 先加密再重定基线。
  → 这是本次调研最可能的真瓶颈：**手指/脚趾这类高曲率件网格太稀**，任何光滑场都只能二选一。
- 定稿容差已在案：pen_tol 2mm、可见面积 0.07%（`wrapfit_tol2.txt`、`sock_verify2.txt`）。

## 4. 建议的正式流程（分级，待你拍板后我再动）

**P1 结构前置（低风险，不改几何）**
1. 把 `ARIS_RIG/ARIS_ROOT` 并入 `PROFILES`，修 `:1705`/`:2062` 两处字面量 → 目标端参数化，换素体＝加档位。
2. 判据补 σ 空间口径：`kot_conform`/`kot_exam` 的应变从矢量范数换成逐三角 σ₁/σ₂ 与 scaled Jacobian>0，
   保留现有 p99 作为对照，先跑一遍历史定稿件看两套口径差多少。
3. 落笔前置闸：任何"贴身/硬壳"件在解算前先看顶点密度，密度不足就走**加密＋重定基线**，不再调 smooth 轮数。

**P2 新执行器（按性价比排序，都要先在手套上试、渲出来再定）**
4. `LAPLACIAN_DEFORM` ＋锚点顶点组（只给裙摆/靴口/袖口/指根环），`Repeat` 5–10 —— 移动的是环不是点。
5. 分件 `MESH_DEFORM` cage（每根手指一个细胶囊 cage、靴筒一个），Precision 拉高 —— 平滑由基函数担保。
6. `SHRINKWRAP` Normal Projected＋Offset＋顶点组限幅，做袜子/靴内衬的恒定间隙场。
7. Armature 之后挂 `CORRECTIVE_SMOOTH`（Scale>1、rest 绑 Bind Coordinates）治摆姿势后的失真。
8. 外部求解器：cloth-fit / libigl ARAP，把应变预算写成特征值界＋碰撞势垒，一次解而不是迭代顶。
9. 用 `mesh_data_transfer` 扩展把已定稿解算跨身体搬运（省掉重解）。

**P3 合法定稿（不是失败）**
10. 指缝 3 处与手腕皮带若 P2 仍关不掉，按 MMD 社区做法出材质 ON/OFF morph 藏掉，并记进台账。

## 5. 本次没覆盖、不能替你保证的

- P2 的 4–7 条**只验证了"本构建有这个能力"，没在我们的数据上跑过一次**。
- cloth-fit / libigl 需要 Blender 之外的 Python 环境与编译依赖，本机是否装得上未测。
- 日奈身体 6 块开壳 ↔ Aris 身体的对应关系能否自动建立（最近面搜索）还是必须手点地标，未测。
- `mesh_data_transfer` 扩展在**不同拓扑**下的实际精度未测（它同时有 topology 模式和搜索模式，我们属于后者）。
- 文献里没有"服装跨身体传递"的公开阈值标准，第 2 节末尾那条口径建议属于我自己的推断，不是引用。
