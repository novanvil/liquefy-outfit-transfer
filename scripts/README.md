# scripts/ — 流水线脚本

所有脚本通过环境变量定位路径（`LBT_DATA` / `LBT_REPO` / `LBT_MODELS` …），
不硬编码本机目录，见根 `README.md` 的环境变量表。

| 子目录 | 内容 |
|---|---|
| `pipeline/` | 阶段主线：P1-P5（场构建→精修→终验）、B1-B45（批次迁移）、W1 姿势、W3 四害精修、集合管理 |
| `verify/` | 判据验收：gap 对账 / 量尺 / 骨映射检查 / 贴图审计 / 渲染 |
| `maint/` | 维护：视图清理 / 骨架恢复 / 贴图修复 |

入口脚本速查（液化场收尾）：

- `pipeline/w3_v6_refine.py` — 四害精修链（净距带 → 扩散 → 限长 → 验收）
- `pipeline/w3_v6_one.py --g <件全名>` — 单件精修
- `pipeline/w3_v7_refine.py` — 反向 wrap + 绑定三元组精修（迭代收敛版）
- `pipeline/w3_collections.py` — 集合结构管理
- `verify/w3_tex_audit.py` — 贴图完整性审计
- `verify/gap_audit.py` — 间隙签名对账

## 约定

- 每个脚本头部写「用途 / 运行方式 / 参数来源」三行内说明
- 阈值、带宽、路径一律进 `manifests/*.json` 或环境变量，脚本内不硬编码
- 几何写入脚本必须带「写后读回断言」，静默失败视为脚本缺陷
