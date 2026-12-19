# GAP70.md — Blend 工程全套迭代任务书（70 件直配体系，自动化执行体 执行版）

> 读取顺序：`AGENTS.md`（宪法，S1-S8 全继承）→ `LIQUEFY.md`（液化场主任务书，已完成 P0-P5）→ 本文件。
> 执行体：自动化执行体。工作区 `<LBT_WORKSPACE>`。
> 前提事实（已验证，不得重查）：PMX 71 部件 ↔ hi1.blend 编号件**直配 70/71**
> （`site_ascii/pmx_blend_gap.json`），唯一缺件 070 ヘアアクセ2 按缺件处理不阻塞。

## 0. 目标

在 **hi1.blend 工程体系**（70 件直配）上，把全套服装从 Hina 素体迭代到临战 Aris 素体：
以 `liquefy_ARCHIVE_*.blend` 的九件成果为起点，**逐批扩展到 70 件全量**，
每批过四害闸（穿模/空鼓/畸变 σ/露肉）+ GUI 展示，收口成一套完整的
"Aris 版 Hina 制服工程档"。

## 1. 执行体注意（Flash 版简化约束）

- **小步执行**：每轮只处理一个批次（5-8 件），不要一口气全量
- **复用不重写**：`kot_liquefy.py`（场）、`p4b_iter.py`（K 轮外推）、`p5b_sigma.py`（σ）
  的函数直接 import，禁止重抄
- **出错即停**：任何异常先落日志再停，不要 try-except 吞错继续跑
- **每批必落盘**：JSON 指标 + blend 快照 + 报告 md 三件套，缺一不可

## 2. 件清单与批次（从 hi1 编号件按集合分组）

| 批 | 内容 | 件名示例（gap json 内查全）| 已完成（跳过）|
|---|---|---|---|
| B0 | 九件核心（已收口）| Jacket/Skirt/Panty/Belt/NeckBelt/Coat/Shose/Glove/Button | ✅ ARCHIVE 档 |
| B1 | 身体基础件 | Body/Leg/Arm/胸等素体替代件（000-00F 段）| — |
| B2 | 头部件 | Head/耳/表情叠加（000-003 段非服装）| 按需（多数不动）|
| B3 | 发件+发饰 | Hair/髪リボン/HairACC 族（02x 段）| — |
| B4 | 翼/尾/光环 | Wing/Wing2/Tail/Halo（01x-02x 段）| — |
| B5 | 内着细件 | ニプレス/胸垫/Sweat/band-aid | — |
| B6 | 其余全部 | 按 gap json 顺序清尾 | — |

## 3. 每批流程（固定模板）

```
1. 列件：从 pmx_blend_gap.json matched 里取该批 idx → hi1 件名
2. append 进 aris.blend（B1 模板：SRC_BODY+件；缺件记 missing 不阻塞）
3. 场迁移：Liquefy(GARMENTS=[批件]) → sample/build_phi/apply_anchors/warp
4. 烘焙前判：位移 p90>120mm 或 NaN>5% → 停查（B1 身件阈值放宽 150）
5. K 轮外推：软料 6 轮；硬壳/饰件 0 轮（直取场态）
6. σ 抽查：每批抽 2 件量 flip/cond（对照 hi1 原件基线）
7. 落盘三件套 + GUI live
```

## 4. 判据（继承 LIQUEFY.md B4，Flash 简化版）

| 判据 | 阈值 | 工具 |
|---|---|---|
| 位移 | p90 <120mm（身件 150）| warp 输出 |
| 穿模 | 贴身件 ≤8%（B0 实测可达线）；饰件不判 | signed_all |
| σ | 抽查件 flip=0 | p5b_sigma.sigma_metrics |
| 空鼓 | 贴身件 ≤8%；饰件不判 | d vs h·1.083 |

## 5. 硬边界（浓缩自 AGENTS+LIQUEFY，违反即停）

- 不删任何件；备份先行（fake_user）；FAIL 回退本轮
- 直写顶点不建形态键（T3）；每轮 GUI 可见（T4）
- 素体/服装 B1 分侧；datablock 读几何（B2b）
- 070 缺件记档跳过，禁止臆造

## 6. 完成定义

70 件里可动件全部过批次闸（不可动件=素体替代/表情件，记"不动"），
终档命名 `hina_on_aris_FULL_<TS>.blend` + 总报告（四害终表+批次链）。
