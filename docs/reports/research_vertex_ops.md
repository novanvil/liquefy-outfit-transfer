# 仓库内"移动顶点 / 形变网格"能力盘点（只读调研）

调研对象：`tools/kei_outfit_transfer.py`（`kot_*`，7640 行，本档唯一官方 CLI）、
`tools/elaina_outfit_transfer.py`（`ec_*`，3765 行）、已装 HoTools 插件源码
（`%APPDATA%\SekaiBlender\5.3\scripts\addons\HoTools\`）、`tools/zcode_*.py` 里的一次性脚本（非官方 CLI，但算子已验证过）。

本次未修改任何文件、未动 Blender 场景。所有行号是 `def` 所在行。

**读表须知（本仓库的统一口径）**

- 处置顺序在代码里是硬编码的：`kot_classify`（4789）给每件打档并输出"允许 / 禁止"的算子清单；
  `kot_wrapfit` 的损失函数把"内埋"罚权设成带项的 `pen_w=25` 倍，注释明写"解算器宁可放大也不会把壳往里压"（2396-2401），
  即 **平移 → 等比放大 → 才非均匀/逐点** 这条 doctrine 在算子层就被强制执行。
- "畸变"与"形变"在 `_key_strain`（2610）里有明确词义区分：先摘掉边长比的中位（等比缩放那一份＝形变，中性），
  剩下的非均匀部分才计畸变。`kot_exam`（2652）同时报 逐点净距 / 逐面露肉 / 评估态边长畸变 三张数。
- 所有写基架的算子共享同一套"闸门"（`kot_contact` 5337 里定义，`kot_loft`/`kot_limbfollow`/`kot_wrap` 复用）：
  位移场逐边跳变 `jump_mm`、有效边相对拉伸 `edge_p99=0.12~0.15`、单边最大 `edge_max=0.30~0.35`、
  短边改绝对判据 `edge_abs_max=3~4mm`（`edge_min=3mm` 以下的边算退化边，不参与相对判据）。**超限＝整件不写**，不是逐点截断。
- 空间口径：`rest=True`（临时关掉衣服与皮肤的骨架修改器）是本仓库反复踩坑后的默认。
  注释自陈：写位姿空间的基架会被骨骼再旋一道（"Kei 靴下就是这么被拧坏的"，5345 / 1165 / 4642）。
  唯一例外是刚体类（`kot_wrapfit`/`kot_rigid`/`kot_shellfit`）——它们写**物体矩阵**，
  注释解释：`result_world = M_obj @ deform(local)`，所以改 M_obj 是精确解，写 rest 形态键反而被蒙皮再旋一道（2468-2470）。

---

## 1. 能力表

### 1.1 kot_*：刚体 / 低阶（doctrine 第 1、2 档）

| 动词 | 参数化 | 目标函数与权重 | 平滑 / 应变约束 · 拒写闸门 | 写到哪里 | 适用档位 | 位置 | 注释自陈的坑 |
|---|---|---|---|---|---|---|---|
| `kot_wrapfit` | **全局刚体 + 等比**：(tx,ty,tz, ωx,ωy,ωz, s)；`aniso=True` 时把 s 换成三轴各向异性 (kx,ky,kz) | 逐面**带号间隙 sd** 的一阶线性模型 `sd' ≈ sd + n̂·t + (s−1)·n̂·(c−c0) + n̂·(ω×R)`；面积加权；带外偏差平方 + **内埋硬罚 `pen_w=25×`**（只罚 `sd < −pen_tol(2mm)` 的连续判据，不用不连续的双侧射线，"坐标下降会抖"） | 无局部形变 ⇒ 边长畸变恒 0（注释："刚体不改变任何边长——保版型代价恒为 0，所以它必须排在任何逐点算子之前试"）。落位闸门三条：**解撞在搜索框边界 / 内埋变差 >0.5pp / 贴合度不涨 >0.5pp ⇒ 拒落** | `d.matrix_world = M @ matrix_world`（物体矩阵），旧矩阵存 `d['kot_place_prev']`，`kot_unplace`(2591) 回退 | 全档通用；转动自由度专给"套在倾斜脖子上的环"（项圈） | 2302 / 2591 | ① `smax=0.12`、`shift=0.06`、`rmax=0.35` 是搜索框，撞界只说明"还要更多"不是最优；② 带默认取 sig 中位 ±(2.5/4)mm，用 sig 的 p25/p75 会把"只是贴得近"也判失败（13 件横比全糊在个位数）；③ 挂饰薄片 med 封顶 25mm；④ `pen_tol` 给 0.5mm 会把一半贴肉面算缺陷、白放大 5.3%（实测踩过）；⑤ 等比/各向异性解不出项圈（Z 撞界 +12%、贴合度 67→17），必须开转动 |
| `kot_rigid` | **仅整体平移** (dx,dy,dz) | 咬合体积近似 `Σ max(0, −净距)` + `0.25×` 悬空罚；逐轴坐标下降 3 轮（343 格全组合要跑分钟级，且"刚体平移目标函数基本单峰"） | 零拉伸；无应变闸（结构上不可能应变）。只信浅层：`dd < −20mm` 的负号剔除，否则开壳/背面把"咬合"顶成 200mm 假号 | `d.location += t` | 任意档的第一步；注释明说它是"这里唯一零拉伸的算子" | 5570 | "逐点和整环呼吸都被损伤闸拦了……不是解算器不行，而是这类 MMD 网格三角太稀（裙子 508 点、内裤 938 点、边长 5~15mm），任何局部改净距都等于把边拉长 30%+"；**单对贪心是错的**（只对一对下降会把夹克顶进胸口，露肉 62→94）→ 这正是 `kot_shellfit` 多目标版的由来 |
| `kot_shellfit` | **仅整体平移**（硬壳件专用） | **射线可见性多目标加权和**：皮肤挡在外层前 ×`w_skin=3`（露肉最显眼）+ 内层件挡在前 ×`w_inner=1`（用户规矩：外层不许露内层）+ 打空 ×`w_float=0.02`（防它靠"挪开"刷分）；步长 6→3→1.5mm 粗到细 | 零拉伸；rim 面（开边邻接面）不参与取样；`also=[伴件]` 让挂骨不挂主件的小件吃同位移 | `d.location`（预演时试完回退） | 硬壳跟随（夹克/外套）；装饰薄片 | 6436 | 判据必须用 kot_shield 同源射线："裙子是双层壳壁厚 4mm，顶点进没进对面网格回答不了谁挡在谁前面"；`w_float` 太大会让件飘走 |
| `kot_footfit` + `kot_footsolve` + `_foot_affine` | **脚带仿射**：Y 收趾长 `sy`、Z 压剖面 `a·z+b`，权重=踝→趾 smoothstep × Z 闸（`z0=0.06,z1=0.12`） | 硬扫 `a∈[0.86,1.08]、b∈[−40,40]mm`，cost = 陷入脚里的面积比 ×8 + `|a−1|×0.6` + `|b|×8`（"硬壳件判据是不穿模+改动最小，不追某个间隙值：鞋头本来就该比脚圆"）。只在壳比脚长时收趾，绝不反向拉长 | 跳变 p99 >10mm ⇒ 不写；整壳连续仿射 ⇒ 畸变看邻居跳变而非边长（"同比改尺寸边长本来就该变"） | 基架 + Basis 键缓冲（`d.data.vertices[i].co += dl`，`rest=True`） | 贴身软料（袜）与硬壳（鞋：`a=1.0` 不压剖面）分别给参 | 7146 / 6996 / 7123 / `kot_footmeas` 5505 | ① `kot_contact` 的最近点会从脚侧面逃逸（量出 0% 穿模却仍露脚底），竖直列投影会拉出尖角鳍片，只有整体改剖面是平滑的；② 拿两具身体的差推 sy/a/b 会被静息位污染（Aris rest 脚底低 25mm 是绷脚不是脚型）→ 才有 `footsolve` 按"壳对脚"地标直接解；③ 只拿脚背上限比会把合法鞋底点全报成穿模（Kei_袜子 被误报 49%）→ 上下双包络；④ 每档位必须自己量数（Kei 的 .81/.79/−.026 沿用会做坏鞋）；⑤ 只按 Y 开窗会把 0.7m 高的袜口拽下来 175mm ⇒ Z 闸 |
| `kot_take` / `kot_reskin` | **不换参数，换网格**：`take`=整件改用另一档定稿件的全部数据（网格/键/组/材质/变换）；`reskin`=壳直接用目标身体的件（如 `Aris_袜子_L/R`），UV 按最近三角面元重心插值搬 | 无（拓扑借用）。reskin 报 `z~v` 相关性同号自检 | 逐键/逐件点数一致才建；顶点组必须跟着换（权重存的是**组下标**，只换 mesh 不换 object 的组＝绑到别的骨） | 新建物体（带 MARK，可 `kot_undo`）；原件一个点不碰 | 贴身件（袜/手套）的最优解之一 | 6291 / 6107 | reskin 的动机写在注释里："逐点把一件袜子贴到另一件袜子的面上，实测要 **12~30% 布料应变**……而 `Aris_袜子` 对皮肤处处 +1.5mm、0% 穿模，还自带体_大腿/腿/臀作者键——**借壳比修皮又快又不损形**"。UV 按最近**角点**取会跨岛跳色（大腿白斑）；逐顶点各挑面元会把整片腿 UV 拉成钟形拖尖刺 ⇒ 必须按**三角面元**整体配 |
| `kot_restore` | 回灌：基架逐点抄回源件基架（过 `_xform()` 折等比缩放） | — | 拓扑不一致拒灌 | 基架 | 撤一切基架改动 | 7209 | "照抄原始源坐标等于把这件衣服偷偷缩小 6.8%"（hina 档 1.06807）；撤不掉形态键类算子与物体矩阵 |

### 1.2 kot_*：作者键 / 场 / 逐站（doctrine 第 3 档：低阶非均匀）

| 动词 | 参数化 | 目标函数与权重 | 平滑 / 应变约束 · 拒写闸门 | 写到哪里 | 适用档位 | 位置 | 注释自陈的坑 |
|---|---|---|---|---|---|---|---|
| `kot_keyfit` | **作者体型键的线性组合**：未知量是每枚键的 value∈[0,`cap=1`]；基底＝逐键 value=1 实测出的位移场（不读缓冲） | 目标＝复现这件衣服在**它自己作者身体**上的固有间隙场 sig（`gap_sig_<档位>.npz`）；法向投影最小二乘，坐标下降 80 轮；权重＝命中点全体等权，`ring_mm` 时只让锚环进解 | 事前闸：位移场**逐边跳变 p99 > `jump_mm=10mm` ⇒ 整件不写**；`lock_z=0.15` 以下加 40 倍巨权钉住（键不许动脚）；同旋钮 `大_/小_` 只留相关更强的一个（两头拉满会叠出作者没画过的形状）；sig 行长 ≠ 顶点数 ⇒ 拒用 | 只写 `key_block.value`（**归 0 完全复原，非破坏**） | 有作者键的一切件；注释要求"作者键必须比逐点解算先跑完" | 4636 | 全程必须 rest 空间（"拿位姿空间位移写基架会被骨骼再旋一道，Kei 的靴下就是这么拧坏的"）；`GRADE_KEY=('大_','小_','補正','食い込み','ずらし','寄せ','凹','凸')`，设计/表情类开关键排除；袜子曾"键把整条腿连脚掌往后拽 74mm，间隙 RMS 只好转 0.1mm，脚型整个走形"→ 才有 lock_z |
| `kot_stationfit`（路线 C） | **每个 z 站一个标量 `a_s`**，点沿"到肢体轴的**径向**"移动 `a_s·e_v`；不是每点、不是沿网格法向 | `min Σ(d_v + a_s·c_v − sig_v)² + λ‖Δ²a‖²`（`c_v = n_v·e_v`，`|c|<0.15` 的点剔除：径向改不动净距的点不参与）；正规方程直解（站数才十几个，不用 CG） | `trim=0.05` 按残差砍最差一批（专治开口 rim 与翻转法线）；`mu` 给 |c| 小的站加岭回归（否则最小二乘用 20mm 径向位移去换 4mm 净距）；`zmin` 以下硬钉 0（足底非轴对称，径向收缩会把点甩离身体：lam=10 全站跑有 50 点新净距 >200mm）；穿透兜底 `lo/hi` 双侧钳 + `room=30mm` 上限 | 形态键 `kot_station`（value=1，预演即删，基架不动） | 肢体型贴身件（leg/arm/torso 家族），脚部交回 footfit | 1153（`_axis_fit` 1058，`_bucket`/`_fam_of`/`_side_of` 1030-1052） | ① 判负的 A/B 两路线的教训写在 docstring 里："体型差沿轴本来就低阶（大腿 +19.8%/膝 +1.0%/踝 −17.3%），而每点净距含大量采样噪声（邻接跳变 p99 11.3mm），**逐点解要么不动要么拉爆边**"；② "点只沿径向动、不沿法向动也不动切向 ⇒ 圆周方向零剪切，这是比 RBF/标量场稳的根"；③ 轴必须从身体点按 z 分堆取质心 PCA 拟（几何盒会把躯干/另一条腿卷进来）；④ `_fam_of` 判定顺序错就把胸/肩算进手臂站扇（"第一版就是这么抬出 166mm 的"）；⑤ `_gaps` 会给米级离群读数（双层壳内壁/射线奇偶翻面），p99 被顶爆到 1.5e7mm ⇒ 只统计 200mm 内 |
| `kot_fieldfit`（路线 B） | **每点一个标量 `a_v`，沿网格法向**；未知量 = 顶点数 | `min Σ w_v(d_v + a_v − sig_v)² + λ‖∇a‖²`，W+λL 对称正定，**预条件共轭梯度**（`_mv` 874 / `_cg` 883，本场景只有 numpy 没有 scipy）；sig 里 NaN 的点权重 0（不动） | 平滑项直接约束应变（注释："形状永远是沿法向的一层光滑起伏，不会像 3D 位移向量那样顺手切出切向剪切"）；**穿透钳制只做逐点**（"不等于层间防穿模，那要合成 SDF 的硬约束，留给下一步"）；**无跳变/边长拒写闸**（只有钳制） | 形态键 `kot_field`；旧键先拆再量"前" | 曾作为路线 B 试；**已判负**（"参数化不对"，见文件头 50 行） | 910 | 判负原因：边长畸变 p99 虽低于 RBF，但每点标量仍去复现逐点噪声 sig；旧写法在 `a≡0` 的负例里仍会拽出上百个点（钳制界改成 `min(原净距, −clamp_pen)` 才修好） |
| `kot_rbfprobe`（路线 A，走 HoTools 算子） | **RBF/landmark**：双 cage 之差 D 当位移场，衣服每点取 K 近邻 cage 点做 **Wendland C2 紧支集**加权 | 无目标函数（纯插值传递）；cage 对＝「源身体（折 `_xform()`）→ 目标身体」的体型差 | **无任何应变/平滑闸**；唯一自检＝shrinkwrap 后点序变了就"拒传递" | 新形态键 `ho_RBF_<件名>`（value=0 复原） | 对照组；**已判负（畸变 5-9 倍）** | 649 | 三条自陈坑：① `dotrans` 取**评估态**顶点却写进对象空间形态键 ⇒ 必须 rest 空间跑，否则默认位姿偏差被烘进键；② 别拿"同一具身体的粗 cage→细 cage"当一对（传的是 Decimate 抽掉的肉：ratio 0.4 的腿 cage 离腿 p50 就 15mm，整圈压 11mm 会把衣服压进肉里）；③ 不能用 `endswith('_cage')` 认 cage（同名会变 `.001`，静默漏掉拿上一轮旧 cage 继续跑，"实测把遮罩扫档整批数据做废"）；cage 是 copy() 会继承骨架修改器，留着就当场错位 |
| `kot_cagefit` | **自研 RBF**：衣服自身 DECIMATE 抽稀出 cage A（小件自动抬 ratio 保底 120 点），cage B = A 逐点吸附外皮 + `gap*hug`；衣服点取 knn=24 的 Wendland C2 加权 cage 位移，半径取 K 近邻中最远两个的均值（随 cage 密度自适应） | 无目标函数（插值）；`hug` 是唯一"保形"旋钮（硬壳件 0.3） | **无应变闸**，只报 `disp_p50/p99/max`；DECIMATE 不能用于带键网格 ⇒ 临时件先把键全删 | 新形态键 `kot_fit`（可 value=0 复原、可手雕），重跑替换同名键 | 全档试探；贴身/硬壳靠 hug 区分 | 7484 | 全程 rest 空间（关两边骨架修改器）；皮肤树法线已翻绕序朝外才敢当吸附方向；咬入区内的 cage 点同样被拉出到 +gap；`kot_facewrap`(7310) 写同名 `kot_fit` 键 → **两个算子的产物互相覆盖**，且 `kot_facewrap` 默认 `apply=True` |
| `kot_keymask` | **对已有键做高度衰减**（不是新位移）：`z≤z_below` 全遮、`+ramp` 内 smoothstep 到 1 | 无；纯 mask | 只改键里的坐标，基架一个点不碰，value 照旧 0↔1 复原 | 目标形态键的 `k.data[i].co` | 场算子的收尾（cage 没覆盖的脚部交回 footfit） | 1091 | 动机："cage 只覆盖到腿，脚部没有约束点，RBF 的 Wendland 权重在脚底/脚趾那圈是**纯外推**——实测袜子畸变 p99 12.20%→29.63% 的增量、截图里脚底起皱全来自这里" |
| `kot_loft` | **整环径向呼吸**：按 z 切 1cm 一环，每环只允许沿**水平径向**整体涨/缩一个数（环内共享 ⇒ 环内零剪切）；跨环 `diff=2` 轮邻环平均防纵向突变 | 目标净距＝该环净距中位（按档封顶 `cap=0.008`、下限 `floor=0.001`）；只动"smed≤cap 或该环咬合 >bite"的环 | `step` 逐点钳 ±4mm；**三边闸同 kot_contact**：`jump_mm=10 / edge_p99=0.12 / edge_max=0.40`，超 ⇒ "超闸不写"；共享网格 / 首键非绝对基架 / 基架与键缓冲分叉 ⇒ 拒改 | **基架**（`v.co += dl` 且同步 Basis 键缓冲）；rest 空间 | 半贴身/硬壳跟随（垂坠廓形不碰） | 5802 | 动机与 `kot_rigid` 同源："逐点解算在这类 MMD 网格上撞墙：508 点、边长 15mm 起，5mm 修正就是 30% 局部拉伸，闸门只能拦下来（**拦下来＝没改善**）"；"环的半径剖面被拉成素体半径剖面 + 一个常数偏移" |
| `kot_wrap` | **分档包裹**：不自己给参数化，而是把目标设成"局部等距偏移 o"（净距场沿网格图扩散 `diff=3` 轮），再逐点调 `kot_contact` 复现 o（封顶 `tight_max=3mm`/`loose_cap=8mm`） | 目标不是"净距=常数"而是**让服装面成为素体面的平行面**＝跟随度 | 档位决定允许动哪里：贴身整件；半贴身只让 `o≤loose_cap` 或咬进身体的点进解；其它档"几何不动"。薄片/细带件跳变闸收紧到 `strap_jump_mm=5`（`开边占比≥0.40`）；事后 `kot_qdiff` 复测，逐边 >50% 报警需回退 | 基架（经 `kot_contact`，`rest=True`） | 贴身/半贴身 | 6873 | "用统一 gap 去贴大摆裙＝把设计松量当误差抹掉——Kei 那次裙子被抹掉 21.1mm 就是这个口径造成的"；`ride_on` 让腰带/项圈以内层服装而非皮肤当参照面 |
| `kot_limbfollow` | **逐站 × 逐扇径向**：肢体自拟合轴（SVD，迭代收紧，不靠骨名），袖子按轴向分 `bins=14` 站、每站按绕轴极角分 `sectors=16` 扇；袖面点的极径 < "该站该扇皮肤半径分位 p90 + clearance" 就沿**自己的径向**推出去。末端不收口 | 目标＝皮肤半径上界 + clearance（不是 sig、不是常数 gap）；`prox=0.20`+`ramp` 权重在髋端淡出 | 位移场沿网格图扩散 `smooth=8` 轮；**三边闸同 kot_contact**（`p99>0.12 / max>0.35 / 绝对 >3mm` ⇒ "拦下，本件不写"）；扇间取邻域上界（单扇采样稀会低估）、空扇**只回落本站中位半径** | **基架** + Basis 键（rest 空间） | 袖/手套这类管状件（"硬壳跟随第二档"） | 6655 | 四条自陈翻车：① 靠骨名拟轴 → `左肩 非 D 是位移骨，头点不在肩上`，量出 3m 臂长；② 跨站抄半径把 0.09m 的大腿半径抄进小腿空扇，袜子脚背点被推 60mm；③ 几何盒选皮肤点把躯干/另一条腿卷进来（"第一版就是这么抬出 166mm"）；④ 腿轴朝下时 prox 只护髋端，**脚带必须显式 `zmin`**（"脚背点离轴 2cm 被推 85mm——脚带留给 kot_footsolve"）；只抬该家族支配组的点（躯干片/肩盖不许跟着胀） |
| `kot_facewrap` | **逐面 → 顶点**：每面记（面心/面法线/最近皮肤点/皮肤法线/带号净距/目标位＝皮肤点+皮肤法线×gap/归属素体块/面积）；净距 < bite 的面推到 +gap，浮位面不动；顶点位移＝邻接面位移面积加权 + 图扩散 `smooth=16` 轮 | 目标＝统一 gap（`gap=0.8mm`）；无 sig 复现（注释："浮位面不动，裙摆/袜口廓形保留"） | **没有边长/跳变拒写闸**（只有 smooth 扩散）；符号一律以**奇偶**为准、不信树绕序 | 形态键 `kot_fit`（重跑替换；与 `kot_cagefit` 同名冲突） | 贴身件（袜/手套）的"先把每个面相对皮肤算清再包"路线 | 7310 | "素体自带的袜子/内裤（Aris_袜子_L/R）会与搬运件抢空间，使用前先隐藏"；"径向翻转对偏轴腿管会翻反内侧法线，导致『皮肤+gap』目标点落到皮肤内侧，**贴服每跑一次重新制造咬入**" |
| `kot_contact` | **逐顶点**：把带号净距压到 `gap±band`（`delta = 皮肤最近点 + 皮肤法线×gp − 当前点`），悬空 > `pull=60mm` 视为设计廓形不强贴 | 目标＝常数 gap 或逐点 `target={顶点:目标净距}`（后者给 `kot_wrap` 复现源间隙场用）；`mask` 限定参与顶点（半贴身只让锚环进） | **闸门最完整的一个**（其余算子复用它）：`jump_mm` 落笔前拦截位移场逐边跳变；`edge_p99/edge_max/edge_abs_max/edge_min` 用**累计位移**而非本轮增量（"多轮迭代每轮都过闸，累计照样把细网格手套指节（0.7mm 边）拽出 300% 畸变——上一版就是这么放行 487% 折痕"）；**边界边必须算进来**（折痕全长在掩码边界）；短边只按绝对判据（SIMPLE 细分造 0.4mm 退化边，4mm 修正在它上面是 900%＝度量假号不是畸变）；共享 datablock / 首键相对 / 基架与键分叉 ⇒ 拒改 | **基架**（有形态键时同时写 Basis 键缓冲 + `v.co`，"只写 v.co 等于没写"） | 贴身件的最后一档；`bodies=` 可换参照（领带贴衬衫不贴皮肤） | 5337 | "预演行的最大单点位移是拉到 gap 的位移量，**不是穿模深度**；要穿模深度看 kot_fit"；`rest=True` 专治绑在偏离 rest 辅助骨（Aris 左ひざ補助 38°）上的件 |

### 1.3 kot_*：只读判据（写之前的"眼睛"，全部不动几何）

| 动词 | 量什么 | 口径 | 位置 | 注释自陈的漏项 |
|---|---|---|---|---|
| `kot_fit` / `_gaps` / `_skin_tree` | 逐顶点到皮肤的**带号净距**分位、穿模%、悬空% | 皮肤 BVH 把法线朝内的面翻绕序（"双腿实测 34.6% 面法线朝内，PMX 单面导入，直接用会出假号"）；符号以奇偶为准 | 5294 / 5237 / 5203 | "只看衣服**顶点**：衣服网格比皮肤稀时会漏掉『肉从两顶点中间顶出去』"（裙子 508 点 vs 身体 3275 点） |
| `kot_shield` | **真正看得见的穿模**（露肉）：逐面从外侧沿法线打射线，第一个命中的不是自己＝被顶穿 | `stand=80mm`（站太高先撞不相干几何：A 字架手臂在腰侧 140mm，200mm 站高量出"超出=站高"全是假号）；rim 面剔除；`refs=` 换成内层服装＝"外层不许露内层" | 6341 | "裙子净距报 0% 穿模、用户却看见一大片露肉，就是这个漏项"；裙子是双层壳壁厚 4mm，"顶点进没进对面网格"根本不是判据 |
| `kot_wall` | 壁厚普查：外层/内层/挂空/壁厚分位 → 定"有厚度只许内层穿模，单面壳一律不许" | 沿 `-b`（指向肉那侧）找同物体另一面，不信网格自己记的法线 | 1465 / `_face_layer` 1416 | "沿 -n 找迎面会一无所获（双层壳两面法线本来就反平行）；只按距离找又会把空腔对面当壁厚——cap=20mm 时 0 厚度的袜管被判成 20mm 厚，踩过" |
| `kot_vol` | 面积加权**外层穿模 mm² / 最大穿深 / 需外推体积 mm³** | 双侧射线检验（两侧退距内第一个命中都是皮肤 ⇒ 外层被顶穿）；参照块按 `_dom_fam` 筛 | 1527 | 袜子袜口 29mm 假穿模来自"自建树把身体/双腿在 z≈0.70 的收口缝当肉"→ 改成场景射线 + 按家族选参照块；"数字只用于件间排序，不是绝对体积" |
| `kot_buried` | **整片埋入的下钻**：可见面积、内埋 mm²/%、深度分位、按高度带 × 方位拆分，并跟 `kot_vol` 双侧判据对账 | `proxy=True` 用水密代理精确 inside；`hard=−0.5mm` 定"埋"；`cov` 剔除被别的衣服盖住的面 | 2053 | "一个 9.1% 回答不了埋在哪一圈、埋多深、观众看不看得见"；被盖住的吃进是**允许**的，拿它当缺陷会逼解算器白放大 |
| `_face_sd` | 逐面带号间隙 sd + 层级 cov + 最近皮肤点/法线/块名（`kot_wrapfit`、`kot_buried` 共用） | 无代理时符号由可见性射线猜 | 1932 | **"沿自己法线打出去必然在退距处撞见自己（恒真证据），所以肉厚 30~40mm 的真埋面会被记成正间隙——kot_buried 对账里袜子那 73% 就是它"**（这条正是"旧判据把整片埋入报成外露"的根因，与 memory 里 Eyes-Before-Metric 一条一致） |
| `kot_cover` | 层间覆盖台账：外露/被盖(记被谁)/露肉/悬空，面积加权 | 双侧退距 30mm 第一个命中是谁 | 2507 | "shield/vol 的语义是『参照物顶到前面＝违规』，可层间关系里上层在这面前头恰恰是好事"；开壳 rim 会跑到站高上限报整值假号 |
| `kot_exam` | 统一考题：净距分位 + 露肉% + **评估态边长畸变 p99** + 键畸变/键形变%，before/after 才可比 | 先 `kot_modfix(apply=True)` 还原修改器一致；隐藏 `KOTRBF_*` 临时代理（会挡射线） | 2652 | "旧 kot_qdiff 比的是基架边长，形态键上的形变它完全看不见，会报『畸变 0.00%』的假数"（`_edgelens_eval` 852 是补丁） |
| `kot_quality` / `_mesh_metrics` / `kot_qdiff` / `_key_strain` | 平滑度指纹（边长均匀度、折角 >60/>150、开边、镶齿 mm）与逐边长差 | cage（基架）与 shell（评估面）两张都要 | 4979 / 4914 / 5027 / 2610 | "渲染和导 PMX 看的是 shell，**粗网格 cage 干净而 shell 起皱是常事**"；"净距能同时好看而腰角被拽长 68mm，所以两个都得量"；⚠ docstring 说"下一轮 `kot_conform` 的闸门就拿改动后的指纹逐项比，任一项劣化就拒写"——**`kot_conform` 在本仓库不存在**，指纹目前没有任何写方算子在读（见 §3 缺口） |
| `kot_gapsig` | 每件源衣服在**它自己作者身体**上的逐顶点固有间隙 sig → `gap_sig_<档位>.npz`（`__order__` 名册指纹） | 按基架下标对齐；NaN＝该点没量到 | 4475 | "这是防畸变的核心前提：贴合的目标是复现这个间隙分布，不是把净距压到某个常数 gap" |
| `kot_devspec` | 把偏差场按**可修层级**拆开：raw / 去环平移 / 再去环二阶谐波 / 去图扩散（逐点解算的表达上限） | 静止空间；`bin_h=1cm` 环 | 5985 | "**逐点追平短波＝揉皱布料**（闸门本来就该拦），所以只有去谐波后仍然大的那部分才值得动几何，而且该用整环解而不是逐点"——这张表就是"该用哪一档算子"的直接答案 |
| `kot_classify` | 打档 + **输出该档允许/禁止的算子清单** | sig 分位 + 沿 Z 三段结构 + 开边占比 + 作者键数；`CLASS_FIX` 人工覆盖 | 4789 | "包臀裙被 sig 判成半贴身（实际贴身）、夹克被判成半贴身（实际硬壳跟随）"；"档只决定允许用什么算子，不决定目标：目标永远是复现 sig" |
| `kot_bodyproxy` | 6 块评估态开壳逐块补洞成闭壳（`bmesh.ops.holes_fill` 只封边界环），给"这个点在不在肉里"一个不抖的答案 | 三重自检：边界边=0 / 体积合理 / 面心两侧 8·16mm 符号相反；`apply=True` 才留在 `99_判据代理`（隐藏+fake_user），位姿变了要重烘 | 1755 | "不走合并再 remesh：六块壳互相套叠，重叠区命中数是偶数会被判体外（实测体积只有 21.9L、从表面 42mm 就翻调）；**也不走体素/shrinkwrap：那会给判据本身引入 4mm 量化误差**" |
| `kot_morphscan` | 逐枚作者键 value 0→1 实测位移场，报作用解剖带与幅度 mm（R2 的配方表） | 5.3 非基架键 points 读出来是同一份缓冲，只能实测 | 4544 | "能靠吹作者键补上的差就不该去逐点解算——键是作者画的形状，线性叠加不产生新曲率" |
| `kot_clash` / `kot_limbsurface` / `kot_follow` / `kot_probe` / `kot_gate` | 互穿台账 / "皮肤跑到衣服外"逐站 / 跟随度＝偏移场等距度 / 场景与档位探测 / 拓扑漂移闸 | 见各 docstring | 3967 / 6547 / 5923 / 3282 / 2913 | clash：开放壳（头发/光环）背面也给负号，"尾巴咬进猫耳 −979mm" ⇒ 只认 `|d|≤cap` 的负值；limbsurface：不用 shield 判袖子的原因是"腋窝那圈袖面法线朝内上，射线第一个命中躯干，超出值一律顶在站高上限"；gate：**"用户会在两步之间自己动模型，不重扫就拿不到真相"** |
| `kot_refine` | **加密**（不是位移，但它是"让逐点算子能过闸"的前置）：SIMPLE 细分 1 级，把"5mm 修正摊到 15mm 边上"变成"摊到 4mm 边上" | 三步保作者键：逐键 value=1 取细分后评估面 → 无键副本 apply 细分拿拓扑与 Blender 自己插值的权重 → 换数据后按量到的坐标重建每个键，**逐键复测残差 < tol 才算合格** | 5666 | "`modifier_apply` 在有形态键的网格上直接拒绝"；"量『前』必须和副本用同一套修改器（关掉骨架），否则差值正好是静息位偏差（袜子 1.1e-02≈左ひざ補助那 38°，权重骨不偏的手套 2.1e-07 通过）"；权重必须由 Blender 插，"我按位置猜会在接缝处错" |

### 1.4 ec_*（elaina 那套，`tools/elaina_outfit_transfer.py`）

| 动词 | 参数化 | 目标函数 / 权重 | 平滑 · 应变约束 / 拒写闸门 | 写到哪里 | 位置 | 注释自陈的坑 |
|---|---|---|---|---|---|---|
| `ec_fit` | **等比缩放 + 单轴 z 平移**（共享脊柱关节解） | 骨长比 ⇒ s；z 偏移 | 无（非均匀"扩腰"被明确划出去） | `o.data.transform(Translation(off) @ Scale(s,4))`（**直接改基架**），打 `ec_fitted` 标记 | 964 | docstring：**"Non-uniform waist widening is a separate step (shrinkwrap/LATTICE) because a matrix squeeze drags cuffs along with the waist"**；`about='頭'` 让刚性件锚在它自己 author 的骨上 |
| `ec_seat` | **纯刚体平移**（3 轴网格搜索，坐标下降） | 逐顶点**双侧带**损失：`(lo−d)²₊ + (d−hi)²₊`；lo/hi 来自 sig（源文件净距 ±band，+slack）；**没量到皮肤的点也要罚**（`miss` 项），否则搜索靠"把面板推离身体"刷分 | 无应变（刚体） | `o.data.transform(Translation(cur))`（写基架） | 1049 | "**Per-vertex solvers cannot fix a rigid misplacement — they smear the offset into the garment's shape**，那就是内裤前 4mm 清、后 60mm 悬空的成因"；矩阵非 identity 直接 raise（它烘进 mesh 坐标） |
| `ec_nudge` | 刚体平移 ≤5cm | — | `NUDGE_MAX=0.05` 超了 raise "that is a fit error, not a reseat"；预演真写再量再回滚，`after` 是实测 | 基架（保持 matrix identity） | 2694 | "Moving the rest vertices rather than the object keeps matrix_world identity, so every other ec_ measurement stays valid" |
| `ec_rigid_lift` | 整体沿 +z 反复抬，直到 `pct_inside ≤ CLIP_PCT_MAX(0.5%)` | 每轮 `lift = −worst + CLIP_OFFSET(4mm)` | 只许单骨件（顶点组≠1 个就 raise） | 基架 | 2973 | "A single-bone part cannot be shrinkwrapped without tearing its shape"；`parts` 必须带头部否则帽子沉进颅骨 |
| `ec_widen` | **逐顶点沿皮肤法线的水平分量外推，位移＝实测亏量 `gap − s`**（pattern grading，不是投影）；`blur` 轮把亏量按邻接平均 | 目标＝统一 gap（`gap=2mm`，`tol=0.5mm` 内不动） | 位移是标量场、按邻接 blur ⇒ 边界不折；**但没有跳变/边长拒写闸**，只报 `field_roughness_p99` | 基架 | 1609 | **"Moving along the normal keeps each vertex's tangential position, so the authored wrinkles and the skirt's hang survive — a Shrinkwrap here would iron them flat"**；"pushing each vertex by its own number creases the cloth along the boundary between touching and floating panels"；必须先 `ec_fit`、矩阵须 identity，否则 raise |
| `ec_contact` | **逐顶点双侧**：> `float_max` 的往里收到 gap、< gap 的往外推到 gap。方向默认只走水平（`keep_z`），`zwin`/`groups` 限定播种带 | 目标带可逐点＝**sig + slack**（`fm[i]`）——"全局一个 float_max 正是腰头前面贴身后面翘 50mm 的原因：放量是逐顶点的，阈值也得逐顶点" | **矢量场**扩散 blur 轮后再落笔（"只平滑幅值会保住各自的法线，领口处最近皮肤点从颈翻到胸，一头 50mm 一头 0 ⇒ 领子被撕成 flap"）；`max_step=12mm` 上限；**`rough_max=10mm` 逐点位移邻居跳变 ⇒ raise 拒写**；`flat=半径` 对皮肤做低通（凹陷处布料是"跨过去"不是"陷进去"）；`eval_measure=True` 在**评估壳**上量、回交给最近 cage 顶点（KDTree，>6cm 无归属的丢弃） | 基架 | 1697 | "ec_widen 的镜像"；`_correct` 里用 **真实皮肤距离 sr** 兜底（低通代理在每个凸处都在体内，按它拉会把布埋进去，"the real-skin floor is what stops the two branches from trading places every iteration"）；符号/方向改由**射线奇偶**定，"Aris 壳有背面片，埋 8mm 的点会报成 8mm clear ⇒ 13% 在内却打印 pct_pen 1.4%"；`zwin` 的必要性："波浪腰头的顶点本来就在带内，任何阈值都碰不到，只能在这一段把 float_max 压到 gap 硬拉平——全局压＝整件 shrinkwrap，会抹掉放量"；`ec_drape` 曾把 879 点的胸衣撕坏 |
| `ec_clip_fix` | 逐顶点：仍在壳内的点搬到"最近皮肤点 + clearance 沿出方向" | 目标 clearance=3mm | `max_step=50mm`；`pct_inside ≤ 0.5%` 就停；**只用位置不用法线** | 基架 | 3007 | "A single vertical axis cannot route cloth around the legs, so the hem keeps a shallow band inside；position-only, **no normals, for the same backface reason**" |
| `ec_relax` | **拉普拉斯 + 边长上限两段**（不是贴合算子，是平滑度修复） | 每点向邻域均值走 `factor=0.5`，步长钳 `max_step=2mm`；再 12 轮把超过 `2.5×中位长` 的棱两端**对半收**（各走 ≤4mm） | 边界顶点默认钉住（`border_free=False`）；`keep_z` 只水平；`zwin` 只在该高度段做两段 | 基架 | 2056 | "缝合处重叠点在净距求解器下会各奔一侧裂开（净距仍合格）——**spacing sees it, clearance cannot**"；"**max_step clamps the Laplacian because bmesh's unclamped version threw this 430-vert cage 570mm in three rounds**"；"跑完必须再 ec_contact 补回净距" |
| `ec_patch_from_source` | **局部相似变换（similarity fit）回源**：只用伤口环形邻域（`r_in`~`r_out`）拟合 S·R+t，把源件坐标搬回来，权重 smoothstep 羽化 | 环形邻域最小二乘；报 p50/max 残差 | 要求拓扑逐下标一致；残差与 `_dist_stats`（折角/turn/边长）前后对比 | 基架 | 2160 | "**A similarity fit over the whole piece would put the patch back where Elaina's body was**"；"Feathered, not cut: a hard boundary is a new fold ring"；用于"flap 被卷成环、顶点在带内、任何阈值的净距求解器再也碰不到它" |
| `ec_strap_lift` | **逐 `\|x\|` 分站的竖向平移场**（纯垂直、渐变收口，不改比例） | 每站亏量＝`肩峰 crest + gap − 衣服顶 top`（钳 `lift_max=80mm`），站间线性插值成场；中心线与 `z_from` 以下淡出 | smoothstep 权重 ⇒ 无硬边界 | 基架 | 2236 | "`x_min=0.05` 是为了把下颌从 crest 里排掉——里面 |x|<0.05 时身体最高 z 是下巴不是肩，"that invented an 8cm deficit over the collarbone"" |
| `ec_ap_shift` | **逐 z 站的前后（y）平移场**，按参照件实测偏置搬过来 | 目标＝参照（伊蕾娜穿好的那件）每带的前后偏置 `gc−bc`，经 `_fit()` 的 s/offz 映射到 Aris 尺度；`max_shift=30mm` 钳；`z_hold` 以上淡出 | 分带线性插值 ⇒ 连续 | 基架 | 2626 | "ec_fit 只解高度 ⇒ 裙子保留了伊蕾娜的 A-P 位置：在她深骨盆上布略偏前，在 Aris 浅骨盆上同一批顶点落到中心后 2-3.7cm——那正是侧视图里后片悬空、腹部真空吸附的成因"；"不自己发明 drape，而是复现它在自己模型上怎么垂" |
| `ec_strap_conform` | **收缩包裹语义**：掩码区（z 权重 ramp）每点投影到最近皮肤点再沿皮肤法线站开 `offset=8mm`，`max_step=70mm` 钳 | 无（纯投影） | 走 BVH 而不是挂 SHRINKWRAP 修改器，"让步长上限和权重 ramp 在报告里可见而不是藏在算子内部" | 基架 | 2728 | "**A real strap follows the shoulder it hangs on**：ec_widen 只能沿法线水平分量推，永远翻不过肩；ec_strap_lift 的纯垂直场把环剪成了 fins" |
| `ec_strap_rehang` | **逐轴线性映射搬运作者布局**：用未动的锚带（`anchor=(1.00,1.12)`，≥200 点）拟合 3 条 `y=sx+t`，把参照件坐标映射过来；再按 z ramp smoothstep 混入；`hug` 才做离皮 | 报每条映射的 scale/offset 与 p50/p90/max 残差（"残差是必须报的，它界定了这次移植能有多忠实"） | 要求拓扑逐下标一致（polygons 不等就 raise）；写前把原坐标 npz 存盘，`ec_strap_rehang_undo` 一键退 | 基架（+npz 快照） | 2857 | "conform 把两条缎带搬到 |x| 0.135 抵在三角肌上揉皱。**这条带不是肩环**——参照上是两片平躺在上胸的缎带，所以最近点投影和肩高垂降场都描述不了它，两者都试过了" |
| `ec_sleeve_align` | **绕肩关节的刚体旋转**（每侧一个旋转），按该侧手臂顶点组权重线性混合 | 让袖口中心落到 肩→腕 连线上；`max_angle=0.45rad` | **位移场邻居跳变 p99 > `rough_max=6mm` ⇒ raise，"nothing was written"**；预演真写→量 `_clip_stats`→回滚 | 基架 | 2352 | "袖子的误差是**角度的**：伊蕾娜手臂垂 33°、Aris 50°，刚体 ec_fit 修不了，袖口离手臂线 142mm、手臂把袖壁顶穿"；"rotation preserves every distance ⇒ 不缩布、肩缝活下来"；角超阈值 raise 定性为"that is a fit failure, not a sleeve pose" |
| `ec_drape` | **两层绑定代理**：源皮肤在衣服下方的局部面做成 cage 物体 → 衣服挂 SURFACE_DEFORM 绑到 cage → cage 挂 SHRINKWRAP(NEAREST_SURFACEPOINT, offset 0) 吸到 Aris 参照体（`ec_morph` 顶点组 1/0 做 `max_dist` 剔除） | 无自身目标函数；**继承源的间隙场**（"waist/hip/chest 各自拿到自己的局部修正，而作者画的褶皱和裙摆垂法被整份搬过来，因为我们从不拿 Aris 直接反投影衣服"） | `_gate()` 拓扑漂移拒绝；`is_bound` 为假直接 raise；预演跑完把修改器摘掉 | `apply=True` 时 `modifier_apply(SURFACE_DEFORM)` **烘进基架** | 3570 | "5.3 的 SHRINKWRAP 砍掉了 max_distance，所以用 1/0 influence 组剔除——否则 binder 上没有 Aris 表面的点会瞬移到无关壳上"；"5.3 不会在惰性求值时 bind，is_bound 一直 False ⇒ 之后每个 morph 被静默丢掉，必须先显式 surfacedeform_bind"；必须先 `ec_fit`（否则 morph 把全局高差也带上，max_dist 开始误剔真命中）；`_cage_object` 用**邻近度**而不是骨名判定哪些面是皮肤（源体用 衣服开关组而非形变骨做蒙皮） |
| `ec_gap_signature` / `ec_clip` / `ec_mesh_quality` / `ec_body_diff` / `ec_profile` / `ec_cover` | 逐顶点离皮距离签名 npz / 穿模统计 / 边·面·折角分布 / 两具身体逐层截面 / 逐带前后覆盖（"clr_front<0＝面板埋进身体"）/ 皮肤沿法线向外打射线查遮盖 | — | 见各 | 998 / 1421 / 2039 / 3326 / 2492 / 2534 | `_crossings` 奇偶定号；`ec_profile` 的动机："白裙配白身体，截图分不清『面板垂在腹前』和『面板埋进身体』，这些数能分清" |

### 1.5 HoTools 插件（`%APPDATA%\SekaiBlender\5.3\scripts\addons\HoTools\`，只读参考）

| 算子 | 参数化 | 写到哪里 | 闸门 | 位置 | 已知坑（含本仓库实测） |
|---|---|---|---|---|---|
| `ho.rbftransfer_generatecage` + `dotrans` | 双同点序 cage 之差当位移场；衣服点 K 近邻（4~64，scene.ho_rbf_knn）Wendland C2 `(1−t)⁴(4t+1)` 加权；半径＝K 近邻最远两个均值 | **新形态键** `RBF_Result`（`write_to_shape_key`，`get_evaluated_world_verts` 取评估态） | **无应变/平滑闸**；K 越大越平滑（面板文案："增加会更加平滑但速度更慢"） | `Rbf/transfer.py:39,93,163-310` | 官方 README 自陈："结果都存入一个新的形态键……如果效果不好，使用雕刻功能局部调整 cage 的位置，**或者直接调整结果的形态键，正常来说只有少量瑕疵**；过于贴合导致穿模时，可以缩裹修改器调 offset 或手拉"——即**它自己把防穿模交给人工**；本仓库实测：**畸变 5-9 倍**、脚部纯外推把畸变 p99 从 12.2% 推到 29.6%（判负记录在 `kot_rbfprobe` 649 / `kot_keymask` 1091） |
| 形态键无损传输（世界坐标 / UV / **顶点索引**三种模式 + 黑白名单） | 键搬运，不产生新形变 | 目标网格的形态键 | 无（模式选错＝静默错搬） | `ShapekeyTools/transfer.py`（顶点索引模式自陈"适用于对网格进行了形变处理以后的无损传输"） | 同拓扑同点序是前提；`kot_take`/`kot_reskin` 是本仓库自己的等价实现 |
| `corrective_smooth`（局部 corrective / **delta-mush** 平滑，模态滚轮调参，可只作用于活动形态键） | 每点相对参考环的切向空间局部平滑，"Locally correct the deformation of the active shape key" | 形态键 | 自带退化提示（最大参考/当前偏差） | `MeshTools/corrective_smooth.py`（706 行） | 本仓库**没有被任何 kot_/ec_ 算子调用**（可作为"形变后修平滑度"的现成工具） |
| `singularity_smooth`（去尖刺/去塌陷） | 把 `|v − ring_centroid|` 钳到 `threshold × 局部环尺度`（自陈"scale free、可预测『高于 N 根局部边的尖刺被压回 N 根局部边』、幂等，收敛结果不随迭代次数漂移"）；再把过短棱的两端**沿切向推开** | 网格（编辑态模态） | 阈值相对局部边长 ⇒ 对退化边安全 | `MeshTools/singularity_smooth.py` | 同上，未被调用；正是"逐点算子写完后消除鳍片/折痕"的缺位工具 |
| `边缘约束变换`（bl_label 173：沿相邻拓扑边约束旋转或缩放，V 键限制在原边段内） | 交互式沿边操作 | 编辑态网格 | 人工 | `MeshTools/edge_constraint.py:172` | 交互式，不可批量、不可参数化复现 |

### 1.6 `tools/zcode_*.py` 里的一次性算子（非官方 CLI，但方案验证过）

| 脚本 | 顶点操作参数化 | 位置 | 结论/坑 |
|---|---|---|---|
| 颈环/腕口 **radial inflation / radial projection** | 逐顶点沿"轴→点"射线推到"体外表面 + 4mm"；环中心重新落到骨轴；纯刚体（旋转+平移）+ 低阶径向 | `zcode_collar_full.py`、`zcode_collar_v3/v4`（`zcode_collar_wrists_v3.py` 等）、`zcode_wrists_v5.py` | 注释："only side arcs poked out"（环半径 < 脖子截面 ⇒ 半个埋半个浮）；"ring centre 该在**颈轴**上，不是喉部皮肤上" |
| **evaluated-shell conform loop** | 在细分+骨架后的**评估壳**上量带号净距 → 目标 4mm → KDTree 回交最近 cage 顶点（平均）→ 阻尼 0.6~0.8，4 轮 | `zcode_collar_seat.py`、`zcode_wrists_v6.py`、`zcode_batch8c.py` | 根因："hug 把 **cage** 放到 6mm，但 clip 量的是 Subdivision 壳，薄带上壳会内陷 ⇒ 53% inside"；"SUBSURF 会把 430 点 cage 往里拉最多 20mm，只量 cage 会读数干净而壳在视口里脱开" |
| 纯逐点**薄带内侧 conform**（外环/蝴蝶结不动） | 每 4mm z 段取半径最小 40% 的顶点为 inner，只让它们离皮 +2mm，每轮 1 次轻拉普拉斯 | `zcode_collar_inner.py` | "outer verts never move; connecting faces stretch = collar flexing open" |
| 胸衣 **pure-vertex refit**（不改拓扑、不加 shrinkwrap/solidify） | 直接改 879 个 cage 顶点的 (x,y,z)：`k_edge 1.6 / k_inner 1.15` 侧向扩宽、fold 到三角肌带、杯沿向中线收、下围压平 | `zcode_bra_custom.py` / `2` / `3` | 安全网："若最终全局穿透 < −8mm，**restore 运行前的 cage 快照**"；v1/v2 把肩带做坏过，`zcode_bra_restore.py` 从快照回灌 |
| **thin band 不要平滑**的教训 | — | `zcode_batch8b.py` | "第一次 hug 把薄带的两面抹进皮肤（39.73% inside）……这次 6mm 站开 + **NO laplacian（thin band!）**" |

---

## 2. 哪些动词能把"整片埋在皮肤下"的壳往外推

前提修正（重要）：本仓库现有两套"埋"的口径，只有 **`_face_sd` 给 `ptree`（`kot_bodyproxy` 烘的水密代理）+ `kot_buried(proxy=True)`** 那条是可信的；
默认那条沿自己法线退距打射线"必然在退距处撞见自己"（恒真），会把肉厚 30~40mm 的真埋面记成**正间隙**（`_face_sd` 1939-1941 自陈，袜子只对上一半）。
所以候选算子的输入一律要求 proxy 口径，否则会"以为没埋"。

**能整片外推的候选（按 doctrine 顺序）**

1. **`kot_wrapfit`（2302）— 首选，唯一"零畸变代价"的整片外推。**
   它的损失里 `内埋` 项权重是带项的 25 倍，解空间是 平移+转动+等比（可选三轴），
   对"整件比身体细一圈"的袜子/手套/夹克正是对症的：一件均匀放 3~8% 就能把整片壳抬出皮肤，
   而版型（除全局尺度外）一丝不动。闸门会把"解撞界/内埋变差/贴合度不涨"直接拒落，
   `kot_unplace` 可回退。局限：一物体一个刚体解，袖子埋了而身子没埋 ⇒ 它会把整件一起放。
2. **`kot_shellfit`（6436）/ `kot_rigid`（5570）— 纯平移，零拉伸，专治"整件偏一边"。**
   `shellfit` 的多目标（露肉 ×3、露内层 ×1、打空 ×0.02）正是"外面有夹克、里面有裙子"这种层序问题；
   `rigid` 是单参照穿透量下降，注释自陈会把件顶进胸口——**层多时别用它当主力**。
   这两条走物体矩阵，`kot_wrapfit` 落完再落它们不冲突。
3. **`kot_loft`（5802）— 整环径向呼吸，"低阶、环内零剪切"的第一档非均匀外推。**
   对袜（腿管）、手套（指/掌管）这类"每圈半径差 2~5mm"的埋入最对症：每 1cm 环一个径向标量，
   把服装剖面拉成皮肤剖面 + 常数偏移；三边闸复用 kot_contact 那套（累计位移、含边界边、短边走绝对判据），
   超闸整件不写。局限：环是水平 z 环，**斜轴肢体（手臂 50°）会把环切歪**。
4. **`kot_stationfit`（1153）— 逐 z 站径向标量 + λ 二阶差分平滑 + 岭回归 + zmin 钉住。**
   与 loft 的区别是它**以 sig 为目标**（复现固有间隙）、且轴是**拟合出来的肢体轴**（不是世界 z），
   所以对斜放的腿/臂也成立；写形态键（非破坏）。它同时带穿透兜底钳（只保证"别因为拟合更深"，不硬拽本来穿模的点）。
   适用袜（fam=leg）、手套（fam=arm）；躯干（fam=torso，`_bucket` 把 左肩/右肩 并进中轴 C）可用于夹克。
5. **`kot_limbfollow`（6655）— 逐站×逐扇"皮肤半径 + clearance"径向抬升。**
   这是仓库里唯一把目标写成"至少到皮肤外面 clearance=2mm"的算子，对**局部扇区埋入**（袖子内侧、手套虎口）最锐利，
   且截面上纯径向（零切向剪切），末端不收口，事后 `kot_qdiff` 复测 >50% 边报警。
   必须给 `zmin` 把脚带让给 footsolve，否则会推 85mm。
6. **`kot_keyfit`（4637）— 作者体型键线性组合。** 仓库把它排在任何逐点解算**之前**："落在作者画过的形状里，线性叠加不产生新曲率，value 归 0 完全复原"。
   袜/手套这类有 `体_大腿/腿/臀` 键的件，先把它跑满再谈逐点。
7. **`kot_refine`（5666）— 不是外推，是解锁外推。** 注释的因果链很清楚：
   埋 2~5mm ÷ 边长 15mm = 30% 拉伸 ⇒ 闸门必然拦 ⇒ "拦下来＝没改善"。
   先 SIMPLE 细分一级（保住作者键与权重，逐键复测残差），5mm 修正摊到 4mm 边上，逐点/整环才有可能过闸。
   **对袜子 34.6% 这种"大面积小深度"的埋入，这条很可能是必要条件。**
8. **逐点最后一档：`kot_contact`（5337）/ `kot_wrap`(6873)→contact / `kot_facewrap`(7310)。**
   `contact` 的 `delta = 皮肤最近点 + 皮肤法线×gap − 当前点` 是最强的"站出来"能力（等价 shrinkwrap+offset，但带闸门与掩码/逐点目标）；
   `kot_wrap` 是它的正确用法（目标是 sig 复现的局部等距偏移场而非常数 gap，并按档掩码）。
   `kot_facewrap` 逐面算清相对皮肤的位置再面积加权回顶点，是"整片埋"语义最贴近的实现，但**没有应变闸**，用它必须自己补闸（可复用 `_cg`/`_mv` 或 kot_contact 的判据）。
9. **换壳而非推壳：`kot_reskin`（6107）/ `kot_take`（6291）。**
   `kot_reskin` 的 docstring 就是针对袜子的结论："逐点把一件袜子贴到另一件袜子的面上要 12~30% 应变……
   借 `Aris_袜子`（对皮肤处处 +1.5mm、0% 穿模、自带作者体型键与权重）的壳比修皮又快又不损形"。
   如果袜 34.6% 内埋最终解不过，这是仓库里已经写好的退路。
10. **场类（`kot_fieldfit` 910 / `kot_cagefit` 7484 / `kot_rbfprobe` 649）**：参数化上"能"整片推出去，
    但三条都被判负或无闸：RBF 畸变 5-9 倍、标量场"参数化不对"、`cagefit`/`facewrap` 完全没有拒写闸。
    把它们当候选时必须配 `kot_keymask`（脚部遮罩）+ `_key_strain`/`kot_qdiff` 复测。
11. **`ec_*` 侧的等价能力**：`ec_widen`（沿法线水平分量按实测亏量外推，明确"不是 shrinkwrap，shrinkwrap 会把褶皱熨平"）、
    `ec_contact`（双侧带 + 矢量 blur + `rough_max=10mm` raise，是**唯一带"tear, not a fit"硬拒写的逐点算子**）、
    `ec_seat`/`ec_nudge`/`ec_rigid_lift`（刚体）、`ec_sleeve_align`（角度误差→刚体旋转，手套/袖子）、
    `ec_ap_shift`/`ec_strap_lift`（逐站平移场）、`ec_drape`（cage+binder，继承源的间隙场）、
    `ec_relax`（拉普拉斯+边长上限的事后修复）、`ec_patch_from_source`（局部相似变换回源）。
    ⚠ 两套 CLI 的**判据不同源**（ec_ 用 `_crossings` 单方向奇偶，且 `zcode_parity_test.py` 自陈那在开壳上会翻号），
    混用时要按 kot 的 proxy 口径重量，别拿 ec 的 `pct_pen` 当"埋没埋"。

---

## 3. 当前缺口

1. **没有"按到皮肤距离场做各向同性外推并保持边长"的算子（核心缺口）。**
   现有最接近的三个各管一段：`_face_sd`/`kot_wrapfit` 有**逐面带号距离 + 皮肤法线**但只在 7~10 个全局参数上优化；
   `kot_stationfit`/`kot_loft`/`kot_limbfollow` 有低阶径向场但**不约束真实边长应变**（只在事后用三边闸拦，拦下来＝整件白跑）；
   `ec_relax` 会拉普拉斯 + 收长棱，但**和距离场目标完全解耦**（"跑完必须再 ec_contact 补回净距"＝两步互相拉扯、不收敛保证）。
   缺的是一个把 `min ‖∇u‖ 应变能 + λ‖Δu‖²`（或 isometric-fit / shape-from-diffusion / Bloomhardt-Llopis 那类）**耦合**到
   "埋入深度 → 外推量"的求解器；`_cg`（883）和 `W+λL` 装配（`kot_fieldfit`）已经是现成的 CG + 图拉普拉斯基建，缺的是应变度量而不是重写。
2. **闸门只覆盖一半写方。** `kot_contact/loft/limbfollow/wrap/keyfit/footsolve` 有跳变+边长闸；
   `kot_facewrap`(7310)、`kot_cagefit`(7484)、`kot_rbfprobe`(649)、`ec_widen`(1609) **一个闸都没有**（后者只报数不拒写）。
   且 `kot_facewrap` 与 `kot_cagefit` 都写同名键 `kot_fit`，互相静默覆盖。
3. **`kot_quality`/`_mesh_metrics` 的平滑度指纹（边长均匀度、折角 >150、镶齿 mm）没有任何写方算子在消费。**
   docstring 里承诺的 `kot_conform`（"任一项劣化就拒写"）**在仓库里不存在**——grep 只在 4981 出现一次。
   也就是说"不许破坏平滑度"目前只有逐边拉伸这一个代理指标，缺 fold/scallop/uniformity 的事前闸。
4. **没有分部件（connected-component）刚体/低阶解。** 一个物体一解（`kot_wrapfit`/`kot_shellfit`）。
   夹克 10.4% 内埋若只发生在前襟或袖管，刚体解要么不足要么把已好的部分推坏；
   `kot_rigid` 的注释已经承认单对贪心是错的，但没给出"按连通块/按支配顶点组分块刚体"的版本。
5. **没有层间防穿模的硬约束。** 所有解算的参照都是皮肤（或 `ride_on`/`inner` 指定的另一件），
   `kot_fieldfit` 明写"这只是逐点钳制，**不等于层间防穿模（那要合成 SDF 的硬约束，留给下一步**"；
   `kot_clash` 只报互穿对数，无解算器把衣服之间的穿透当约束。把袜往外推 4mm 会不会顶进鞋、
   把手套往外推会不会顶进夹克袖口，现在只能事后看 `kot_clash`。
6. **没有体素/布尔/无穿插优化路线。** `kot_bodyproxy`(1755) 明确**拒绝**体素与 remesh（"给判据本身引入 4mm 量化误差"），
   仓库里不存在 intersection-free 的重定向求解（`外部方案调研` 里调研过 cloth-fit / Elastic-Clothing-Fit 的
   Hull Fit、Preserve Group、距离衰减等做法，但**没有落成任何 kot_/ec_ 算子**）。
7. **"埋深 → 外推量"的换算还没有被任何解算器直接使用。** `kot_vol` 已经产出 `需外推体积 mm³`、
   `kot_buried` 已产出"高度带 × 方位 × 深度分位"的账（正是分块外推需要的权重），但没有任何算子读这两个 json 当输入。
8. **弹性/可拉伸布料的"应变预算"概念缺失。** 现在只有硬阈值（p99 ≤12%、max ≤35%、单边 ≤3~4mm）与"超了就整件不写"，
   没有"这件允许吃多少应变（按料子/档位分配）→ 在预算内最大化脱离埋入"的带约束最优；
   结果是袜/手套这类细网格件反复被闸门全量拒绝（loft/rigid 的注释都在说这件事）。
9. **回退能力不对称。** 写形态键的可 value=0 复原；写物体矩阵的有 `kot_place_prev`/`kot_unplace`；
   但**写基架的（`kot_contact`/`kot_loft`/`kot_limbfollow`/`kot_wrap`/`kot_footfit`/全部 ec_）只能靠 `kot_restore` 整件回灌源坐标**，
   会一并抹掉之前合法的改动，没有逐步 undo（`kot_graft_undo` 的注释也把"回退洞"当成一类已知问题）。
10. **`_face_sd` 默认口径的恒真自撞漏项（1940）虽已被 `proxy=True` 补上，但 `kot_wrapfit`/`kot_buried` 的 `proxy` 默认 False，
    而 `kot_wall`/`kot_vol`/`kot_shield`/`kot_cover` 完全没有 proxy 开关**——同一件衣服在不同判据下的"埋/不埋"仍可能互相矛盾，
    任何"把埋的推出去"的算子若拿默认口径的读数当输入，会推空。

---

## 4. 给"袜子 34.6% / 手套 25.4% / 夹克 10.4% 整片埋入"的直接结论（不改文件、不动场景）

1. 先用 `kot_bodyproxy(apply=True)` 烘水密代理，再 `kot_buried([袜,手套,夹克], proxy=True)` 定埋入带与深度；
   `kot_vol` 的 `vol_out_mm3` 就是"需要外推的体积"，`kot_devspec` 的层级拆分告诉你这笔账有多少落在
   "去环平移/去谐波"能修的低阶层（低阶 ⇒ 可以走零/低畸变算子）。
2. 顺序严格按 doctrine：`kot_wrapfit(proxy=True, apply=[...])`（先平移+等比，撞界/内埋变差会自动拒落）
   → `kot_shellfit`（残余整体偏移，多目标，硬壳件如夹克是它的主场且 ban 掉逐点）
   → `kot_keyfit`（作者键跑满）→ 低阶径向（`kot_stationfit`/`kot_loft`/`kot_limbfollow`，袜给 `zmin`、脚带让给 `kot_footfit`）
   → 只有仍不达标才 `kot_wrap`/`kot_contact(rest=True, jump_mm=…)`，且**袜/手套这类 0.7mm 细网格先 `kot_refine` 加密再谈逐点**。
3. 判据必须成对出：`kot_exam`（净距/露肉/评估态畸变 p99/键畸变与形变%）+ `kot_qdiff`（逐边 >50% 必须为 0）
   + `kot_cover`/`kot_clash`（把袜推出去之后，夹克与鞋有没有新露内层）。
4. 仓库已经写好的两条退路：`kot_reskin`（借 Aris 自己的袜子壳）与 `kot_take`（改用另一档定稿件）——
   它们的 docstring 就是冲着"袜/手套逐点要 12~30% 应变"这个结论来的。
5. 真正的缺口是 §3.1：如果要的是"按埋深做各向同性外推、同时把边长应变作为**约束**而非事后闸门"的算子，
   本仓库**还没有**，需要新写（`_cg`/`_mv` 的 CG 与图拉普拉斯装配、`_face_sd` 的逐面距离场、
   `kot_contact` 的四道边长闸，是三块可以直接复用的地基）。
