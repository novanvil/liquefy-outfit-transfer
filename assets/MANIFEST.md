# assets/MANIFEST.md — blend 资产索引（本体不进 git，靠本表定位）

所有 `.blend` / `.pmx` / 贴图体积大且受各模型作者二次创作规约约束，一律不进
git。本表是唯一索引。

| 档 | 位置（相对 `LBT_DATA`） | 大小 | MD5(前8) | 用途 |
|---|---|---|---|---|
| `hi1.blend` | `hi1.blend` | 123.4MB | D4A93B3A | Hina 作者源工程（源服装九件 + 素体 `00A_Body_Hina_Hi.006` + 骨架 `Armature.081`）|
| `aris.blend` | `aris.blend` | 240.1MB | 0C197EC3 | Aris 作者源工程（六套换装方案集合；裸素体 = `006_Body_Aris_Mark2` 36307v + 骨架 `Armature.022` 411 骨）|
| `hina_on_aris_FULL_20261025T081625.blend` | 同目录 | 157.4MB | 018CA080 | GAP70 全量迁移终档（574 族落位态；含 cleanup 后整理）|
| `w3_armed_v2_20261025T173708.blend` | 同目录 | 186.9MB | 27DAEEFF | **W3 有效基准档**（九件对裸素体场重跑；σ 7 件全完美）|
| `w3_final_20261025T180100.blend` | 同目录 | 186.9MB | — | ❌ 判负弃用档（fitpass 投影 σ 全崩），仅作教训证据 |
| `w3_rigid_20261025T180401.blend` | 同目录 | — | — | ❌ 判负弃用档（单位灾难 4km 位移）|
| `liquefy_p3/p4/p4b/final/B1/B1b/B3_w1/w2/B45_w1/w2` | 已清理 | — | — | 过程档（链路记录见 `docs/reports/lessons.md`）|

## 约定

- 所有 `.blend` 一律不进 git（见 `.gitignore`），本表是唯一索引
- 脚本经 `LBT_DATA` 环境变量解析数据目录，仓库内不写死绝对路径
- 新档入库名义：`<阶段>_<功能>_<时间戳>.blend`，同时更新本表
- 外部模型包（Hina / Kei / Aris / Elaina）经 `LBT_MODELS` 环境变量定位
