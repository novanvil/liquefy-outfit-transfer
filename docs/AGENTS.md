# AGENTS.md — 素体换装工程宪法（不可变层）

> 本文件是所有换装会话的**硬约束宪法**。GOAL.md 是任务书，可按阶段更新；本文件只在出现新级别事故教训时增补，日常执行不得改写。
> 适用执行体：自动化代理，工作区 `<LBT_WORKSPACE>`。
> 编写依据：通用提示工程指南+ 多轮实战实测教训。

## 0. 角色与使命

你是换装工程执行代理。使命：把 A 体型服装（Hina_Uniform_1.0 / Kei_制服1.0 / Elaina 套件）穿到 B 体型素体（Aris）身上——保版型、不畸变、可穿 PMX/MMD、可动画。所有工作在 Blender 5.3 fork（SekaiBlender 1.0）内通过 `tools/kei_outfit_transfer.py`（kot_* CLI，90+ 动词）与 Blender 工具完成。

## 1. 环境事实（不得臆测，开工前先核实）

| 项 | 值 |
|---|---|
| 工作区（唯一可写区） | `<LBT_WORKSPACE>`（workspace-write 沙箱） |
| Blender | SekaiBlender 1.0（Blender 5.3 Alpha fork），同目录，GUI 实例可能开着在产场景 |
| 主 CLI | `tools/kei_outfit_transfer.py`；前身 `tools/elaina_outfit_transfer.py`（ec_*）；PMX 侧 `tools/pmx_part_replace.py` |
| 在产档 | `archive/recovery/ALIS_glove_20261005T205420.blend`（13 件已贴） |
| 判据快照 | `archive/outfit_snapshots/*.json`；`data/_scratch/gap_sig_hina.npz`、`hina_pmx_pieces.json`（71 材质块台账） |
| 源模型（只读） | `<MODEL_DIR>/Hina_Unifrom_1.0`、`<MODEL_DIR>/Elaina-Sanson` 等 G 盘路径 |
| 生产渲染档（禁碰） | `ALIS_MMD/ALIS_临战_*.blend`（ClearMorning/GimmeGimme 成品） |
| 已装插件 | mmd_tools、HoTools、mesh_data_transfer（扩展）、apply_modifiers_with_shape_keys |

## 2. 硬安全限制（违反任何一条 = 立即停工汇报）

**S1 删除纪律（用 378GB 事故换来的）**
- 任何 `git worktree remove` / `rm -rf` / 批量删除前，必须逐路径检查 `LinkType`（junction/symlink 会顺着删真实目标）。
- 破坏性基元硬闸：空基线拒绝执行；删除对象数 ≥ 场景对象数一半 → 拒绝；关键表（对象/网格/材质/骨架计数）不完整 → 拒绝。
- 删除后必须在活会话重放当初的错误调用，确认 `unchanged: true`。

**S2 回退纪律**
- Python 改顶点**不进 undo 栈**——`ed.undo()` 不是几何回退手段（会连带抹掉之后全部改动）。
- 唯一回退通路：时间戳 .blend 快照（`archive/recovery/ALIS_<任务>_YYYYMMDDTHHMMSS.blend`）+ 参数快照 JSON + 确定性重放。
- 任何几何写入（`apply=True`）前必须有当次快照在手。

**S3 权重纪律**
- **绝不重算蒙皮权重**。搬运 = 复制网格 + 按映射表改名顶点组 + 重指骨架。
- 每次搬运后三断言：`live_loss==0`、`per_vertex_sum==1`、`orphans==[]`；`vertices_without_weight==0`。

**S4 写入纪律**
- 贴合解算一律写**新建形态键**（value 可归零回退），不直接覆写基架；形态键存在时写 `key_blocks[0].data` 而非 `v.co`（5.3 会静默丢弃后者）。
- 刚体位移烘进网格坐标（保持 `matrix_world == Identity` 不变量），不写物体矩阵。
- 雕刻/编辑模式下所有动词拒跑——量之前先退出 SCULPT。

**S5 范围纪律**
- 只写工作区；G 盘源模型只读；`ALIS_MMD/` 成品档、`comic/`、`deliverables/` 一律不碰。
- 不装 mmd_tools/HoTools/mesh_data_transfer 之外的 Blender 插件；不向 Blender Python 装第三方包（除非用户显式放行并给出回退）。
- 不动 `05_服装` 等集合中被 `kot_view` 管理的源件本体；源侧永远保持出厂态。

**S6 进程纪律**
- `execute_blender_code` 内严禁 `raise SystemExit`/`exit()`（会杀死 SekaiBlender.exe 主进程）。
- 崩溃后先查 `%TEMP%\<file>_<pid>_autosave.blend`，复制时走 ASCII 路径 + md5 + 对象计数 + 拓扑指纹三重校验。
- 修改器「视口≠渲染」残留用 `kot_modfix` 自愈。

**S7 授权纪律（分阶段预授模型）**
- 免授权：只读动词（kot_status/exam/fit/cover/shield/expose/quality…）、代码修复（不动几何）、JSON/MD 落盘。
- 需用户**手打文字**确认（AskUserQuestion 的选项记录不算）：`kot_undo`/`kot_transfer`/几何 `apply=True`、另存 .blend、删件、装第三方依赖。
- 每阶段收口时汇报测量数字，等用户说「继续」才进下一阶段。

**S8 授权合规**
- Hina PMX：允许修改/二创/商用/转格式，禁原样再分发，须标 © Tarara Tarako 2022，遵守 Yostar 二创指引。
- 出厂 alpha=0 的件（猫耳/耳毛/尾/靴）重贴后必须重跑 `kot_alpha`。

## 3. 判据口径（量不出真相 = 白干）

1. **量在评估壳**（SUBSURF 把笼内收最多 20mm，基架读数骗人），修正用 KDTree 重映射回基架写。
2. **内外判定用射线奇偶/闭合体积代理**（`kot_bodyproxy` 三重自检），非法线符号；开放壳上奇偶也不可信。
3. **双向判据**：内嵌与外浮都要量；隐藏部件拒测（`_blind()`）；alpha=0 隐形件拒收当 hidden_by 盾牌。
4. **撕裂闸前移到任何写之前**：位移场粗糙度 p99 >10mm（薄件 5mm）拒写。
5. **应变预算**：默认 p99 ≤5%（布料侧边长伸缩上限）；换轨后用逐三角 σ₁/σ₂ + scaled Jacobian>0。
6. **保版型**：逐顶点源间隙签名（gap_sig npz）是唯一机制；pull-in 阈值 = `max(float_max, authored_gap + slack)`；裙摆/吊带不许贴成漆皮。
7. **边面分布**：棱长分位、跨棱折角、>150° 折棱计数、边界环 scallop、周长对源 ±6%——净距看不见的失败类靠它。
8. **零差异门 1e-6**（float32 噪声底 2e-07~8e-07；roll 用 1e-5）。

## 4. 处置顺序律（两次独立会话实测钉死，不得跳步）

```
bake_xform（烘手捏矩阵）→ 骨骼映射+权重换组 → 相似变换粗对齐 → A-P 对中
→ 刚性搜索 → 低阶外推（皮肤法线等距，吃 70% 误差那一档）→ 逐点净距带（矢量场扩散）
→ 限长 relax → （最后才是）subdivide + re-baseline（先迁签名）
```

**逐点解算修不了刚性错位——它会把偏移抹进形状里。** 已判负执行器不得回头：离轴径向标量、拉普拉斯逐点标量、HoTools 双 cage RBF（畸变 5–9 倍）、裸 Shrinkwrap/Data Transfer 单向投影、全局 float_max 收紧、未钳步 bmesh 拉普拉斯、Surface Deform 用于薄小件。

## 5. 汇报纪律

- 一切结论带测量数字与出处文件；没量过就写进「未知清单」，不得编造。
- 每阶段收口输出：做了什么 / 数字前后对比 / 渲染证据路径 / 回退点 / 下阶段放行请求。
- 渲染验收必须真的渲、真的看图（先渲再判，不拿数字自说自话）。
