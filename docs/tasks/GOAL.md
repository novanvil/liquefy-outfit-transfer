# GOAL.md — 素体换装工程任务书（可变层）

> 配套 `AGENTS.md`（宪法层，先读）。本文件按阶段推进更新「进度台账」节；阶段定义本身改动需用户放行。
> 长任务用目标（goal）机制承载：每阶段收口后切换到下一阶段目标，直到收尾。
> 生成日期：2026-10-24。依据：`data/_scratch/research_direction_20261024.md`（方向定稿）。

## 0. 总目标

把 Hina_Uniform_1.0（13 件）完整穿到 Aris 素体上：保版型、不畸变、贴完能按材质分件回 71 个编号件、过全部判据闸门、可导 PMX/MMD、可摆姿势动画。副产物：目标端参数化（第三具身体=加档位）与判据换轨（σ₁/σ₂ 口径）。

## 1. 阶段总览与依赖

```
R1 修 bug (a)(b) ──→ R2 判据换轨 ──→ R3 PROFILES 参数化 ──→ R4 拆旧重贴（含 subdivide+re-baseline）
                                                      │
                                                      ├─→ R5 密度瓶颈（手套/袜子）
                                                      ├─→ R6 新执行器梯度
                                                      └─→ R7 贴完再分件 ──→ R8 morph 藏层收尾 ──→ R9 外部求解器试点（前置=R2）
```

R1–R3 零几何风险；R4 起每步有回退点；R5/R6 可与 R4 后半并行；R7 必须在 R4 完成后。

## 2. 阶段任务书

### R1 修 bug (a)(b) — 合件地基【免授权，代码修复】

**入口条件**：在产档已开，`kot_status()` 报 src=ok 13 件。
**动作**：
1. bug (a)：`kot_merge` 期间临时启用被视口禁用的 `Hina_制服1.0_合件源` 集合（跑完还原）；join 前断言「选中数 == 副本数」，不够拒合。
2. bug (b)：临时件清理改成按 `KOTTMP_` 前缀全清 + 放进 `finally` 块。
**闸门**：改完先 `kot_merge(apply=False)` 预演——场景净变化必须为 0（docstring 承诺），A1/A1c/A4 审计全过，SRCM_* 顶点数对上台账（夹克 4087 等 6 族）。
**验收**：预演输出存 `data/_scratch/merge_a9_preview_v2.txt`；无 KOTTMP_* 残留；`kot_gate()` 拓扑指纹不动。
**收口汇报**：两 bug 的 diff 位置 + 预演数字。**放行请求**：R4 要不要真跑 `kot_merge(apply=True)` 建源。

### R2 判据换轨 — σ₁/σ₂ + scaled Jacobian【免授权，只读+落盘】

**动作**：
1. 给 `kot_exam`/`kot_conform` 增加逐三角奇异值口径：σ₁/σ₂、条件数、scaled Jacobian（>0 为有效底线，负=翻面）。
2. 拿历史定稿件（袜子/夹克/手套/裙/内裤 5 件）跑新旧口径对照表。
**闸门**：新口径不得改变既有 p99 列（保留作对照）；翻面三角计数必须为 0 才算定稿件合格。
**验收**：对照表落 `data/_scratch/strain_sigma_vs_norm.md`，含两口径差值最大的件与差值解读。
**收口汇报**：差值结论 + 是否调整 5% 预算的建议。

### R3 目标端参数化 — PROFILES 化【免授权，代码修复】

**动作**：`ARIS_RIG/ARIS_ROOT` 并入 `PROFILES` 表；修 `kei_outfit_transfer.py:1705`/`:2062` 两处字面量引用；新档位=加一行配置。
**闸门**：改完 `kot_status()` 在 hina/kei 两档输出必须与改前逐字段一致（回归无漂移）。
**验收**：回归对照落 `data/_scratch/profiles_regression.txt`；README 头注释更新「换素体=加档位」说明。

### R4 拆旧重贴 — 主战场【每步停闸，需手打确认】

**入口条件**：R1–R3 全收口；用户手打放行。
**动作序列**（每步一快照一汇报）：
1. 另存时间戳档 `archive/recovery/ALIS_refit_<TS>.blend`（当前态再保一份）。
2. **预检**：数清 `kot_undo` 将点到的对象清单——特别核对 `Hina_鞋_内衬`（271 顶点、无 kot_ 键）是否在删除半径内；在则先挪出。
3. `kot_undo(apply=True)` 删 13 件已贴副本（解算归零，回退点=第 1 步快照）。← **停闸①**
4. `kot_transfer(apply=True)` 从原件重搬 → `kot_verify()` → `kot_visibility(apply=True)`；出厂 alpha=0 件重跑 `kot_alpha`。← **停闸②**
5. 重贴按定案顺序：作者键 → 刚体/相似（kot_wrapfit/kot_rigidfit）→ 低阶（kot_flare/kot_loft）→ 局部刚性新执行器 → kot_conform 收边。**这次补上 subdivide + re-baseline**：加密前先按重心坐标迁 gap 签名 npz，加密后重跑 `kot_gapsig`/`kot_quality` 基线。
**闸门**：每件落笔前过撕裂闸（粗糙度 p99 ≤10mm/薄件 5mm）+ 应变闸（新口径）+ 不许新增内埋（`kot_buried` 前后对比）。
**验收**：13 件逐件 `kot_exam` 前后对照表；4 视角渲染（前/后/左/右）人工过目；权重三断言全绿。
**收口汇报**：对照表 + 渲染路径 + 与 10-05 定稿版的得失账。

### R5 密度瓶颈 — 手套先行【需放行】

**动作**：手套 `kot_refine` 加密一级 → 迁签名 → re-baseline → elastic conform；对比加密前后达标率/应变曲线。
**袜子三选一待拍板**：①接受 +16% 周长等距形变 ②加密后治 60% ③换皮（kot_reskin 重评估）。
**闸门**：加密只买分辨率，不买周长——若 elastic 仍二选一，如实报「数学互斥」不硬凑。
**验收**：手套达标率应显著上升（对照 68.4% 基线）；袜子出三路线代价对比表供拍板。

### R6 新执行器梯度【每器先手套试、渲出来再定】

顺序：①锚环 `LAPLACIAN_DEFORM`（裙摆/靴口/袖口/指根环）→ ②分指 `MESH_DEFORM` cage（每指一细胶囊）→ ③`SHRINKWRAP` Normal Projected+Offset+顶点组限幅（袜/靴内衬恒定间隙场）→ ④Armature 后挂 `CORRECTIVE_SMOOTH`（Scale>1，rest 绑定，治摆姿势失真）。
**闸门**：每执行器单独预演+落笔+渲染对比，输赢记台账；判负即弃，不恋战。
**验收**：`data/_scratch/executor_ledger.md` 台账（执行器×件×前后数字×判定）。

### R7 贴完再分件【自研顺序，需放行】

**动作**：新分件动词（按 material_index 切，携形态键）→ 逐片面数对 `hina_pmx_pieces.json` 71 行台账，不一致拒收 → 无损审计（切完重 join 逐点比回 SRCM_*）→ 分件后补 `CONFORM_TIERS`/`CLASS_FIX`/`kot_exam` 索引表（防静默退回半贴身档）。
**已知风险照登**：外套族 065_黄 饰片边界未必干净；材质边界≠网格边界时露缝；PMX 层面共享顶点开缝（场景层每片本就独立，不继承此问题）。
**验收**：分件后 71 件面数台账 100% 对上；重 join 逐点偏差 0；渲染查接缝。

### R8 morph 藏层收尾【需放行】

**动作**：R4–R7 后仍关不掉的残差（手套指缝 3 处 7~8mm、手腕皮带等）做材质 ON/OFF morph 藏掉，记台账（MMD 社区合法定稿方式，不是失败）。
**验收**：残差台账（位置/深度/藏法/可见性验证）；最终 4 视角+特写渲染全家福。

### R9 外部求解器试点【远期，前置=R2】

**动作**：cloth-fit（SIGGRAPH 2025，PolyFEM 后端，碰撞势垒进同一求解）或 libigl ARAP 拿最差的一件试点；先解决 Blender 外 Python 环境与编译依赖的安装回退方案（S5 需显式放行）。
**定位**：场迁移把 contact 起点从厘米级拉到毫米级，contact 降级为精修器+裁判；判据闸门原样保留。
**验收**：与 kot 链同件同判据对照表；装不上如实报阻断，不硬凑。

## 3. 通用闸门（每阶段收口必过）

| 闸 | 判据 |
|---|---|
| G-拓扑 | `kot_gate()` 指纹不动；未动件 rest 指纹零漂移 |
| G-权重 | live_loss==0 / sum==1 / orphans==[] / 未加权顶点=0 |
| G-应变 | 新口径 σ 空间 + 翻面=0；对照列 p99 ≤5%（薄件更严） |
| G-撕裂 | 粗糙度 p99 ≤10mm（薄件 5mm），写前拦 |
| G-穿模 | `kot_buried(proxy=True)` 不新增；外露面积对账 |
| G-渲染 | 真渲真看；4 视角 + 问题区特写 |
| G-回退 | 每次几何写入前快照在档；收口汇报回退点路径 |

## 4. 进度台账（收口时更新）

| 阶段 | 状态 | 收口日期 | 证据文件 | 备注 |
|---|---|---|---|---|
| R1 | ✅ 完成 | 2026-10-24 | `data/_scratch/merge_a9_preview_v2.txt` | bug(a)(b) 修复合一验收：6 族 join 审计全 OK、净变化 0、A9 区间 6/6 写入（R7 分件依赖就位）。注意：正确现场档是 `ALIS_glove_20261005T205325.blend`（Hina 源 71 件+SRCM 在场）；`ALIS_glove_20261005T205420.blend` 没有 Hina 源 |
| R2 | ✅ 完成 | 2026-10-24 | `data/_scratch/strain_sigma_vs_norm.md` | 新增 `kot_sigmaexam`（σ₁/σ₂+cond+scaled Jacobian+flip）。实锤旧口径漏报：蝴蝶结旧 p99=0.00% 却 6 处翻面；鞋 565/袜 269/夹克 143 翻面。合格线=flip0+cond_p99≤5。基线 6.81%=登记缩放，扣零点读 |
| R3 | ✅ 完成 | 2026-10-24 | `data/_scratch/profiles_regression.txt` | `_apply_profile` 增加 DST_RIG/DST_ROOT_OBJ 回填；:1901/:2258 两处字面量改读全局。回归：两档 status 与 10-13 现场一致（hina 待移植 0/kei 1）、覆盖/切回路径 OK。换素体=PROFILES 加一行 |
| R4 | 🔶 首轮完成 | 2026-10-24 | `r4_conform_log.txt`、`kot_refit_chain.json`、`renders_after/`×4 | 用户放行后全链执行：快照×3（refit/s2undo/s3transfer）→ kot_undo 13 件 → probe xform=1.06807 → transfer 13 件（verify 0 不合格）→ gapsig 基线 + bodyproxy 重烘 → 13 件链 wrapfit/flare/conform 全落键 → σ 验收：**手套/项圈/猫耳/猫尾 PASS（flip=0, cond=1.0）**；袜 17/内裤 1/外套 1 轻翻，裙 38/腰 45/链 15/夹克 126/鞋 492/蝴蝶结 6 重翻 → 二轮修（腰/鞋 σ 异常指向 wrapfit 烘变换与键叠加冲突，需查） |
| R5 | 🔶 工具就绪 | 2026-10-24 | `data/_scratch/migratesig_test.txt` | 新增 `kot_migratesig`（gap 签名跨拓扑迁移：重心坐标+k 近邻；NaN 不编造）。合成测试：恒等路径 OK；666→1332 点解析场回验 p50=0.07mm p99=0.45mm（真实细分场景误差更低——新点恰落粗网格面上）。`kot_refine` 三步法已在库 |
| R6 | 🔶 可用性实测 | 2026-10-24 | `data/_scratch/executor_ledger.md` | 7 修改器全实例化成功（LAPLACIANDEFORM/MESH_DEFORM/SHRINKWRAP/CORRECTIVE_SMOOTH/SURFACE_DEFORM/ARMATURE/SUBSURF）。修正历史结论：SHRINKWRAP 距离剔除属性是改名 `max_distance→project_limit`（原生可用，免 vgroup hack）。LAPLACIANDEFORM 两个 stiffness 属性 5.3 已改（绑前查 bl_rna）。数据实测待 R4 |
| R7 | 🔶 前置就绪 | 2026-10-24 | `data/_scratch/matsplit_ledger.txt`、`matsplit_preview.txt` | 新增 `kot_matsplit`（区间分件五闸 A–E，`_clone_part` 携形态键）。6 族预演+PMX 台账 71 行全过；apply 路径（闸 D/E 实切+重join 审计）待 R4 完成后在场内跑 |
| R8 | 未开始 | — | — | 残差 morph 藏层 |
| R9 | 未开始 | — | — | 前置 R2；依赖安装放行 |

## 5. 未知清单（执行中逐条消灭）

1. `kot_undo` 是否连带删 `Hina_鞋_内衬`（R4 预检解决）。
2. 外套族 065_黄 材质边界干净度（R7 实测）。
3. 袜子外推 7mm 对鞋内壁的互穿代价（R4 后 `kot_clash` 重跑）。
4. `mesh_data_transfer` 跨拓扑精度（R6 可选验证）。
5. cloth-fit/libigl 本机可装性（R9）。
6. 层间账：袜/手套外层穿模被外层盖住的比例（`kot_cover` 层间台账）。
7. 摆姿势后全部 mm 数会变——动画验收前重烘 `kot_bodyproxy`。
