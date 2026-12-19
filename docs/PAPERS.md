# PAPERS.md — 液化场换装·论文引用库（v1.0）

> LIQUEFY.md 的 §2 配套扩展：给执行模型的可查引用库。
> 每条含：核心公式/结论（可直接引用的 LaTeX）、在线全文链接、对工程的落点。
> 检索与获取：arxiv.org（HTML 版 `/html/<id>` 可直读全文）、diglib.eg.org（Eurographics 开放库）、
> openaccess.thecvf.com（CVPR/ICCV/WACV 全免费）、papers.nips.cc（NeurIPS 全免费）、
> dl.acm.org（SIGGRAPH/TOG 需订阅——用作者主页/arxiv 镜像替代）。
> 维护规则：新增条目按主题分组编号；引用时写 `PAPERS.md#<id>` + 结论页码/式号。

---

## A. 核心迁移数学（液化场的骨架）

**[P-A1] Deformation Transfer for Triangle Meshes** — Sumner & Popović, SIGGRAPH 2004
- 全文：`http://www.cs.cmu.edu/~sumner/research/...`（镜像多）；讲解手记：
  [ETH seminar handout](https://cgl.ethz.ch/teaching/former/seminar/handouts/Oeschger_DeformationTransfer.pdf)
- 核心：变形用逐三角仿射 $\mathbf{Q}_i = \mathbf{T}_2\mathbf{T}_1^{-1}$ 刻画；
  迁移解 $\min \sum_i \|\mathbf{Q}'_i\mathbf{V} - \hat{\mathbf{V}}\|_F^2$（M2 原式）
- 落点：Φ 初始对应的逐骨变换 = 本式的骨粒度版本；最小二乘装配器同构

**[P-A2] Face2Face §7** — Thies et al., CVPR 2016, [arXiv:2007.14808](https://arxiv.org/html/2007.14808)
- DT 的最小二乘线性化 $E(\delta)=\|\mathbf{A}\delta-\mathbf{b}\|_2^2$ 与实现细节
- 落点：M2 的工程形（预计算伪逆的思路可用于骨变换装配）

**[P-A3] Laplacian Mesh Processing（STAR）** — Sorkine et al., CGF 2005
- 全文：[igl.ethz.ch STAR](https://igl.ethz.ch/projects/Laplacian-mesh-processing/STAR/CGF-Laplacian-mesh-processing.pdf)
- 核心：$\delta_i = v_i - \sum_j w_{ij}v_j$（余切权）；对应场平滑的原器（M3）
- 落点：Φ 平滑 = 对应位移场的图拉普拉斯；二面角/尖锐度度量同源工具箱

## B. 人体模型与蒙皮（场基与权重）

**[P-B1] SMPL: Skinned Multi-Person Linear Model** — Loper et al., SIGGRAPH Asia 2015
- 全文：[smpl.is.tue.mpg.de](https://smpl.is.tue.mpg.de/)（注册免费）；式(2)-(3) 蒙皮：
  $$T(\beta,\theta) = \bar T + B_s(\beta) + B_p(\theta),\quad
  M(\beta,\theta)=W(T(\beta,\theta),J(\beta),\theta,\mathcal{W})$$
- 落点：B1 模板两侧的范式来源；我们的骨架对应=无 SMPL 条件下的同构

**[P-B2] State of the Art in Skinning Techniques（STAR）** — Ríos et al., CGF 2022
- 全文：[Brunel dspace](https://dspace.brunel.ac.uk/bitstream/2438/21244/1/FullText.pdf)
- 核心：LBS 缺陷（糖果纸/体积丢失）全景 + DQS/隐式皮肤替代
- 落点：为什么液化场不能直接 LBS 套新骨架（骨长变+权重错位=畸变源）——B2 边界的文献根据

**[P-B3] ISP: Multi-Layered Garment Draping** — Li, Guillard, Fua, NeurIPS 2023
- 全文：[arXiv:2305.14100](https://arxiv.org/html/2305.14100v2) / [代码](https://github.com/liren2515/ISP)
- 核心式(7)：扩散权重 $w(v)\in\mathbb{R}^{N_B}$ 把表面蒙皮场化到任意 3D 点：
  $$v_{init} = W(v + w(v)B_s + w(v)B_p,\ \mathbf{B},\mathbf{\Theta}, w(v)\mathcal{W})$$
- 落点：**w(v) 是 W3 权重方案的直接出处**；两段式（粗对齐+精修）结构同构

**[P-B4] CAPE** — Ma et al., CVPR 2020，[ETH PDF](https://www.research-collection.ethz.ch/bitstream/handle/20.500.11850/466890/CAPE_paper.pdf)
- $T(\beta,\theta)=\bar T+B_S(\beta)+B_P(\theta)$ 的服装版（把人体模板换成穿着人体）
- 落点：体形差表的因子化视角（M4 语义的模板版）

## C. 服装-身体几何关系（法向方位的原式）

**[P-C1] CloTH-VTON+** — Minar et al., ACCV 2020 / TPAMI 扩展
- 全文：[IEEE 9354778](https://ieeexplore.ieee.org/document/9354778)（补充材料免费：
  [ACCV 页](https://openaccess.thecvf.com/content/ACCV2020/supplemental/Minar_CloTH-VTON_Clothing_Three-dimensional_ACCV_2020_supplemental.PDF)）
- 核心句："服装顶点相对人体顶点的位移在对应人体顶点的局部标架（n,t₁,t₂）表达"（M1 原式）
- 落点：部位+法向偏距分解的文献命名；τ 切向分量的出处

**[P-C2] Neural Garment Dynamic Super-Resolution** — Zhang & Li, SIGGRAPH Asia 2024
- 全文：[arXiv:2412.06285](https://arxiv.org/html/2412.06285v1) / [代码](https://github.com/MengZephyr/Neural-Garment-Dynamic-Super-resolution/)
- 式(3)：$\mathbf{p}^i_t := \mathrm{ReLU}[\sigma_b - (\mathbf{c}^i_t-\mathbf{b}_t)\cdot\mathbf{n}^b_t]\,\mathbf{n}^b_t$
- 落点：交互向量=法向偏距的单边形式；多层边特征（σ_ℓ 邻接）与 8.2 界面带同思路

**[P-C3] DRAPE: Learning a Model of Clothing Drapes** — Guan et al., ECCV 2012
- 全文：[MPI 项目页](https://is.mpg.de/ps/projects/clothing-models)（论文+数据）
- 核心：$\mathbf{G}=\bar{\mathbf{G}}+S_g\boldsymbol\beta+P_g\boldsymbol\theta+\epsilon$ 因子化
- 落点：h·s(q′) 偏距迁移=逐顶点版 DRAPE；作者松量=ε 个性残差

## D. 无穿插与求解器（精修段的理论根据）

**[P-D1] Intersection-free Garment Retargeting (cloth-fit)** — Huang et al., SIGGRAPH 2025
- 全文：[项目页 PDF](https://huangzizhou.github.io/assets/img/research/cloth/paper.pdf) /
  [代码（已 clone 本地 `_vendor/`）](https://github.com/Huangzizhou/cloth-fit)
- 核心：骨架收缩→AL 吹胀初始化；IPC 势垒 dhat=0.002；SimilarityForm 跨边一致性
- 落点：v2 框架主项与初始化的直接来源（本地有全源码可查：`工地_解算器/_vendor/cloth-fit/src/`）

**[P-D2] IPC: Incremental Potential Contact** — Li et al., SIGGRAPH 2020, [ipc-sim.github.io](https://ipc-sim.github.io/)
- 势垒 $B(d)=-\kappa(d-\hat d)^2\ln(d/\hat d)$ 的原始定义
- 落点：kot_simfit 势垒项（M5 前的 §3.4）的出处

**[P-D3] Geometric Contact Potential** — Huang et al., SIGGRAPH 2025
- [项目页](https://huangzizhou.github.io/research/smooth-contact.html)——IPC 的光滑替代
- 落点：若 D2 势垒在 CG 里病态，此为升级路径

**[P-D4] NeuralClothSim** — Kairanda et al., NeurIPS 2024
- [论文](https://papers.nips.cc/paper_files/paper/2024/file/c7649eeb93d2fad0ced9a3b974260710-Paper-Conference.pdf)
- Kirchhoff-Love 薄壳可微仿真；R9 远期的物理参照

## E. 网格质量与畸变度量（B4 判据的出处）

**[P-E1] Algebraic Mesh Quality Metrics** — Knupp, SIAM J. Sci. Comput. 2001
- [PDF](https://dcc.uchile.cl/~cgallegu/cc60q/quality_meshes.pdf)
- scaled Jacobian/条件数的形式定义——σ 口径（kot_sigmaexam）的理论根据

**[P-E2] Deformation of Inextensible Cloth（Provot 1995）** / Bender et al. 2008
- [Provot](https://graphics.stanford.edu/courses/cs468-02-winter/Papers/Rigidcloth.pdf)：
  边长伸缩 ≤1-5% 的布料硬限——B4 边长应变阈值出处

**[P-E3] ARAP: As-Rigid-As-Possible** — Sorkine & Alexa 2007；IGL 教程 [libigl](https://libigl.github.io/tutorial/)
- 局部-全局解耦的求解器结构（kot_simfit v0.3 CG 的理论亲缘）

## F. 学习派（远期参照，R9）

**[P-F1] LUIVITON** — TOG 2025, [ACM](https://dl.acm.org/doi/abs/10.1145/3811307) / [arXiv:2509.05030](https://browse-export.arxiv.org/abs/2509.05030)
- 学习跨身体/服装的通用试穿
**[P-F2] DIG: Draping Implicit Garment** — [Scholar 条目](https://scholar.google.fi/citations?view_op=view_citation&hl=fi&user=yz2P_aUAAAAJ&citation_for_view=yz2P_aUAAAAJ:Se3iqnhoufwC)
**[P-F3] Garment Recovery with Shape and Deformation Priors** — CVPR 2024, [openaccess](https://openaccess.thecvf.com/content/CVPR2024/papers/Li_Garment_Recovery_with_Shape_and_Deformation_CVPR_2024_paper.pdf)

## G. 工业/专利（需求验证）

**[P-G1] CN116524161B 多层服装迁移（保持设计语义）** — [Patsnap](https://eureka.patsnap.com/patent/CN116524161B)
**[P-G2] US20220368882A1 skinned garment offsets** — Google Patents
- 服装顶点位移=人体骨函数的专利式表述（M1 的工业镜像）

---

## 引用规范（给执行模型）

1. 写代码注释/报告引用时：`# 依据 P-B3 式(7)：扩散权重...`（id+式号）
2. 需要全文时按链接直取；订阅墙（ACM/IEEE）走 arXiv 镜像或作者主页替代
3. 本地已 clone 全源码：cloth-fit（`工地_解算器/_vendor/cloth-fit/src/`）——
   GarmentForm.cpp(SimilarityForm)/FitForm.cpp(d₀ 偏置)/main.cpp(吹胀) 优先查本地
4. 新论文入库：归组编号 + 一行核心式 + 落点（工程哪里用），保持每条可追溯到 LIQUEFY.md 章节
