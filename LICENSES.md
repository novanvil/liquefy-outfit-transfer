# LICENSES.md — 模型与代码授权

## 本仓库代码

液化场解算器（`src/kot_liquefy.py`、`src/kot_simfit.py`）与流水线脚本
（`scripts/`）以 **MIT** 许可发布，见 `LICENSE`。

方法引用见 `docs/PAPERS.md`：

- Sumner et al., *Deformation Transfer for Triangle Meshes*, SGP 2006（变形传递）
- Alexa et al., *Differential Geometry of Deformation Maps*, TOG 2000
- Knupp, *Algebraic Mesh Quality Metrics*, SIGGRAPH 1997（σ / scaled Jacobian）
- Provot, *Deformation of Cloth Simulated Surfaces*, SIGGRAPH 1995（边长应变预算）
- Sorkine & Alexa, *Mesh Segmentation by Hierarchical Flat Surface Decomposition* 等

## 模型资产（本仓库**不含**模型文件）

`.blend` / `.pmx` / 贴图一律不进 git。下面是本工程开发时涉及的模型及其规约，
**使用前请自行取得模型并遵守原作者条款**。

### Hina_Uniform_1.0（服装源模型）

- 作者 / © Tarara Tarako 2022
- 允许：修改、二创、商用、转格式
- 禁止：原样再分发
- 必须标注：© Tarara Tarako 2022
- 遵守 Yostar（蔚蓝档案）二次创作指引

### Aris（目标素体）

- 来源：作者配布
- 用途：换装目标素体（内测）
- 再分发前需核对原作者规约

### Kei 制服 / Elaina-Sanson 套件

- 各作者配布
- 用途：跨体型迁移的另外两组 A 体型服装

## 第三方参考实现

### cloth-fit（未内置）

- *Intersection-free Garment Retargeting*, SIGGRAPH 2025
- 上游：https://github.com/Huangzizhou/cloth-fit
- 以**上游仓库的 LICENSE 为准**；本仓库仅作研究参考引用，未复制其源码。

### Blender / mmd_tools / mesh_data_transfer

- Blender: GNU GPL v3（作为外部运行时使用，未随本仓库分发）
- mmd_tools / mesh_data_transfer: 各自作者许可，作为外部插件使用
