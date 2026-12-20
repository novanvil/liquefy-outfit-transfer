# liquefy-outfit-transfer

法向方位场液化（liquefy field）服装迁移：把 **A 体型**（Hina_Uniform_1.0 等）
的全套服装迁移到 **B 体型素体**（Aris 素体）——保版型、零畸变（σ 口径）、
可验算、可复现。

工作环境：Blender 5.x（开发于 SekaiBlender 1.0，Blender 5.3 Alpha fork）。

> ⚠️ 本仓库**不含任何模型文件**。`.blend` / `.pmx` / 贴图体积大且受各模型作者
> 二次创作规约约束，一律不进 git（见 `assets/MANIFEST.md` 的索引表与
> `LICENSES.md` 的授权条款）。仓库只提供**代码 + 判据台账 + 渲染证据**。

## 架构

```
hi1.blend (A 体型源) ──▶ ① 投影 M1   q,h = 法向方位(源素体)
                          │
                          ▼
                      ② 迁移 Φ    骨引导 + W2 混合 + 拉普拉斯平滑 + 乳头锚
                          │
                          ▼
                      ③ 重建      p' = q' + h·s(q')·n(q')
                          │
                          ▼
aris.blend (B 体型素体) ◀── 服装落位 + σ 验收（flip / cond / med_scale）
```

核心解算器：`src/kot_liquefy.py`（`kot_liquefy` v0.4，W2 骨混合 + 平滑修复 +
乳头锚）。前身解算器 `src/kot_simfit.py`（跨边一致性 + 初始距离偏置 + 势垒 +
rim 曲线）。PMX 侧部件替换 `src/pmx_part_replace.py`。

## tailor：部位 × 贴身度 × 软硬 适配器

`src/tailor/` 是一条独立流水线。整套服装焊成一个系统，用局部-全局 ARAP 一次解完：

- 每个顶点按三个维度决定怎么跟：
  - **部位**：服装自身的蒙皮权重决定它在身体哪个部位。
  - **贴身度**：源上的净距 h 对部位阈值。贴身的跟新素体表面走，宽松的跟骨骼走。
  - **软硬**：材质规则决定刚度与可缩放范围，刚性件只做相似变换。
- 件与件之间：小件挂大件，外层随内层，外层不得压进内层。
- 碰撞：对新素体做顶点 + 面级碰撞。
- 写回后重指目标骨架，不重算权重；目标骨架缺的服装物理骨按对应场补上。

```bash
LBT_DATA=<数据目录> python src/tailor/run_blender.py --job manifests/tailor_job_hina_to_aris.json \
  --apply --rebind --out <输出>.blend --report <输出>.json --render-dir <渲染目录>
```

设计与机制：`docs/tailor.md`。Hina → Aris 实测：`docs/reports/tailor_Hina到Aris_报告.md`。
单测：`python -m pytest -q tests`（纯 numpy，不需要 Blender）。

## 环境变量

脚本不再硬编码任何本机路径，全部通过环境变量解析：

| 变量 | 含义 | 示例 |
|---|---|---|
| `LBT_DATA` | 数据目录，存放 `hi1.blend` / `aris.blend` 等 | `D:/work/site_ascii` |
| `LBT_SITE` | 站点/工作目录，含原始模型包 | `D:/work/site` |
| `LBT_REPO` | 本仓库根目录（脚本用 `manifests/` 与 `docs/reports/img/`）| `D:/work/liquefy-outfit-transfer` |
| `LBT_WORKSPACE` | 仓库的上级工作区 | `D:/work` |
| `LBT_MODELS` | 外部模型包目录（Hina / Kei / Aris / Elaina）| `G:/models` |
| `USERPROFILE` | 用户主目录（部分脚本从 `Downloads/` 取第三方工具包）| — |

## 快速开始

```powershell
# 1) 指路
$env:LBT_DATA   = "D:/work/site_ascii"     # hi1.blend / aris.blend 所在
$env:LBT_REPO   = "D:/work/liquefy-outfit-transfer"
$env:LBT_MODELS = "G:/models"

# 2) 跑阶段脚本（Blender 4.x+ / 5.x）
& "path/to/blender.exe" -b "<目标档>.blend" -P scripts/pipeline/<stage>.py
```

> Blender 5.x 注意：`-b <file>` 必须在 `--python` **之前**，否则脚本会跑在空的
> factory 场景里。

## 目录

| 路径 | 内容 |
|---|---|
| `src/` | 核心解算器（`kot_liquefy` / `kot_simfit` / `pmx_part_replace`）|
| `src/tailor/` | 部位×贴身度×软硬 适配器（纯 numpy 核 + Blender 适配层，见 `docs/tailor.md`）|
| `tests/` | tailor 合成几何单测（pytest）|
| `scripts/pipeline/` | 阶段主线：P1-P5 场构建→精修→终验、B1-B45 批次迁移、W1 姿势、W3 四害精修、集合管理 |
| `scripts/verify/` | 判据验收：gap 对账 / 量尺 / 骨映射检查 / 贴图审计 / 渲染 |
| `scripts/maint/` | 维护：视图清理 / 骨架恢复 / 贴图修复 |
| `docs/AGENTS.md` | 工程宪法（安全限制 S1-S8、判据口径、处置顺序律）|
| `docs/PAPERS.md` | 方法引用库（变形传递 / 拉普拉斯平滑 / 扩散权重 / cloth-fit…）|
| `docs/tasks/` | 任务书（GOAL / GAP70 / LIQUEFY…）|
| `docs/reports/` | 阶段报告、实测数字、事故教训（`lessons.md` 全记录）|
| `docs/reports/img/` | 渲染验收证据（四方位 / 贴图审计 / 基准对照）|
| `manifests/` | 判据台账（71 件对账 / gap 签名 / σ 验收 JSON、参数 profile）|
| `assets/MANIFEST.md` | blend 大件索引（本体不进 git）|

## 判据速查

- **σ 口径**：逐三角 σ₁/σ₂ + cond_p99 ≤ 5 + scaled Jacobian > 0（flip = 0）
- **贴合**：带号距用「最近面法线点积」定向——**开放壳上 Y 射线奇偶不可信**
- **验收永远量对目标素体**（按**集合**归属锁目标体，不靠名字前缀猜）
- **保版型**：逐顶点源间隙签名（gap signature）是唯一机制；裙摆/吊带不许贴成漆皮
- **边面分布**：棱长分位、跨棱折角、>150° 折棱计数、边界环 scallop、周长对源 ±6%

## 已判负执行器（不要回头）

裸 Shrinkwrap / Data Transfer 单向投影 · 无钳位 bmesh 拉普拉斯 · 离轴径向标量 /
拉普拉斯逐点标量 · 双 cage RBF · 全局 float_max 收紧 · Surface Deform 用于薄小件。

**定律**：刚性错位逐点修会把偏移抹进形状里——先刚体对中，后逐点。

详见 `docs/reports/lessons.md`。

## 第三方参考实现

`cloth-fit`（*Intersection-free Garment Retargeting*, SIGGRAPH 2025，
PolyFEM 后端）是本方法的重要参考，**未内置于本仓库**——请自行 clone 上游：

```bash
git clone https://github.com/Huangzizhou/cloth-fit
```

## 授权

代码：MIT（见 `LICENSE`）。
模型与贴图：**不进本仓库**，各自受原作者规约约束（见 `LICENSES.md`）。
