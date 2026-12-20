# lessons.md — 事故教训全记录（含执行细节）

> 原则：每个教训 = 事故经过（含失败次数与真实报错）→ 根因 → 防再发规则。
> 执行细节不省略——新会话少踩一遍坑。

## L1 验收口径错位：量错目标素体（W3 对账）

**经过**：B0 九件验收 σ 全绿（flip=0/med=1.0），结论"纯平移搬运，完美"。
用户 GUI 目视：腰带畸变严重、外套肩部畸变、夹克/内裤根本没贴合。
复测发现全部量测对的是 `006_Body_ArmedAris_Mark2`（36611v 武装版），
而用户目标素体是 `006_Body_Aris_Mark2`（36307v 裸素体）。

**根因**：`006_Body_*` 命名族有 6 个变体（BaseBody/Armed/Bunny/SportsBra/
RaceSwimsuit/Uniform），代码里只按前缀匹配 `'Aris' in name` 没锁定集合归属。
用户的"素体"是集合概念（Aris_BaseBody_Mark2 集合），不是名字概念。

**防再发**：
- DST_BODY 必须写**全名**+验收前打印 `[目标体] name (顶点数)` 让用户肉眼核
- 目标体由用户裁定集合归属（Aris_BaseBody_Mark2 集合=裸素体），
  代码不得自作主张用名字猜测

**连带损失**：B0"鞋回滚后完美"结论失真（鞋 1834 翻面是在错目标上量的）；
archive/recovery 3.4GB 回退链被清后，022 骨架副本丢失（二级损失）。

## L2 cleanup_rig 误删唯一骨架（W1 阻塞事故）

**经过**：按用户指令"删 71 台账以外的骨骼/刚体/控制器"写白名单
`KEEP_ARMS = {'Aris_Armature'}`——但该名在 FULL 档**根本不存在**
（是主场景时代的记忆）。Aris 体唯一骨架 `Armature.022`（411 骨）被当
"非白名单"删除。三姿势测试数字逐位相同（姿势没生效）才暴露。

**根因**：白名单用了记忆中的名字，未在当前档 `bpy.data.objects` 里核实存在性。

**防再发**：
- 任何白名单/删除名单，先跑"存在性核查"打印每一项在场与否
- 删除骨架前必须量 `body.ARMATURE 修改器.object` 的真实指向
- findbase 类操作先列集合树再下结论（BaseBody 集合里 39 件全是 34v 骨骼占位件，
  真素体网格在 Body_Mark2 集合）

## L3 libraries.load 原地变异（三轮踩坑）

**经过**：`with bpy.data.libraries.load(...) as (src,dst): dst.objects = my_list`
之后 `my_list` 里的字符串被 Blender 改写成 Object 引用——后续
`bpy.data.objects.get(n)` 抛 `KeyError: key must be a string`。六次 append 失败。

**根因**：Blender 的 load 上下文退出时把赋值进去的 list 原地改写（不拷贝）。

**防再发**（标准写法）：
```python
with bpy.data.libraries.load(path, link=False) as (src, dst):
    dst.objects = my_names          # 赋值
    snapshot = list(my_names)       # ★赋值后立即拍字符串快照
# with 块外只用 snapshot
```

## L4 单位灾难（w3_rigid 刚体搜索）

**经过**：位移搜索盒写 `np.arange(-20, 21, 8)` 想用"毫米"，
但 Blender 世界单位是米——实际搜出 4km 位移，九件全飞出场景。

**根因**：混用 mm（报告口径）与 m（Blender 内部口径）。

**防再发**：
- Blender 顶点/位移一律米；只在打印/报告层 ×1000 转 mm
- 变量名带单位：`shift_m` / `shift_mm`，禁止裸 `shift`

## L5 开放壳带号假号（裙"穿模 48.5%"）

**经过**：裙的带号距 d50=-0.2mm、穿模 48.5%——判定"裙半嵌身体"。
直方图复查：**无符号距 p5=1.5mm，零顶点穿体**——裙整体悬浮 1.5-37mm
（放量设计净距）。Y 射线奇偶在裙面（与 Y 轴近平行的开放壳）上翻转假号。

**根因**：AGENTS §3.2 明文警告"开放壳上奇偶也不可信"——测裙时忘了。

**防再发**：
- 贴合量测两口径并行：带号（闭合壳）+ 无符号直方图（开放壳必看）
- 贴身件判穿模、放量件判悬浮带——口径先按件分型（Jacket=放量/裙=放量/
  内裤=贴身/手套=贴身）

## L6 mmd_tools load_post handler 崩溃污染

**经过**：无头模式 append/开档时 `KeyError: 'Color'`（mmd_tools 的材质迁移
handler 在 SekaiBlender 5.3 的 nodes socket 名变化后必炸），且污染后续
python-expr 的执行序列（六次 append 失败的共犯）。

**防再发**：
```python
for h in list(bpy.app.handlers.load_post):
    try: bpy.app.handlers.load_post.remove(h)
    except Exception: pass
```
在 open_mainfile/append 前清空 handler。

## L7 PowerShell Set-Content UTF8 加 BOM

**经过**：python-expr 执行 Set-Content 写出的脚本报
`SyntaxError: invalid non-printable character U+FEFF`。

**防再发**：`[IO.File]::WriteAllText($f, $code, (New-Object System.Text.UTF8Encoding($false)))`

## L8 已判负执行器清单（不得回头）

- 裸 Shrinkwrap / Data Transfer 单向投影（fitpass v3：σ 全崩 7008 翻）
- 无钳位 bmesh 拉普拉斯（同上）
- 离轴径向标量 / 拉普拉斯逐点标量 / HoTools 双 cage RBF（畸变 5-9 倍）
- 全局 float_max 收紧 / Surface Deform 用于薄小件

**定律**：刚性错位逐点修会把偏移抹进形状里——先刚体对中，后逐点。

## L9 Windows 目录句柄锁（rename Access Denied）

**经过**：site_ascii→_archive_site_ascii 改名三次被拒（关 GUI/杀残留/换 cwd 都
无效），目录句柄被 宿主进程自身 cwd 占住（不可杀）。

**解法**：`robocopy /E /MOVE` 等效改名——拷贝+删源绕过目录句柄（1.87GB 三秒）。
robocopy 对句柄锁定的源目录照样能搬（文件级句柄检查，非目录级）。

**防再发**：Windows 上目录改名失败别恋战 rename，直接 robocopy /MOVE；
MOVE 后空源目录若删不掉就留给系统（无副作用）。

## L10 重绑后大片顶点没有有效权重（tailor，2026-12-19）

**经过**：tailor 连跑十轮，`rebind` 每轮都报告 orphan 组数，但没人看逐件的
`verts_without_live_weight`。最后一轮摆姿势对照时才发现：大衣 6 件 + 猫尾 + 尾巴蝴蝶结
共 1904 顶点在姿势下位移 0（身体动了 57mm），整件冻在 rest 位置。

**根因**：这些件的权重只挂在 Hina 的物理骨（コート\* / コート袖\* / しっぽ\*）上，
Aris 骨架没有这些骨。S3 三断言里的 `vertices_without_weight==0` 没有作为硬闸。

**防再发**：
- 重绑后打印并断言「无有效权重顶点 = 0」（`run_blender` 已加）。
- 缺的骨按对应场补进目标骨架（`blender_io.graft_bones`），不改权重。
- 验收加一步摆姿势：同一姿势分别加在源档和结果上，比各件位移（应 ≈ 骨长比）。

## L11 补骨按组名判断会补进整套无关骨

**经过**：第一版按「顶点组名在源骨架有、目标骨架没有」补骨，补了 109 根，
连 Hina 的头发、翅膀骨都进了 Aris 骨架。

**根因**：MMD 导入给每件都带整套骨的顶点组，多数是空组（纽扣件有 78 个这样的组）。

**防再发**：只看真正带权重（> 1e-6）的组；剩下的 orphan 组断言为空组。本例补骨 25 根。

## L12 渲染切了场景不切回：结果档和验证都受影响

**经过**：结果档打开时停在 `TAILOR_render` 临时场景。拿同一份档做姿势验证时，
在临时场景里身体正常变形，在原始 `Scene` 里身体完全不动（原始 `aris.blend` 也这样，
pip 的 bpy 5.3 环境）。两个场景里得出的结论正好相反。

**根因**：`render_views` 把 `window.scene` 换成临时场景后没有恢复，存档前也没删临时场景。

**防再发**：换窗口场景一律 `try/finally` 恢复；存档前只按名字删掉自己建的临时场景/相机；
姿势验证在只含身体 + 骨架 + 服装的独立场景里做，并在报告里写明用的是哪个场景。
