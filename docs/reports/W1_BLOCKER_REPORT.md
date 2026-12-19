# W1 状态报告（Round 1 结束）

## 已查明
1. **FULL 档 Aris 体骨架（Armature.022，411 骨）被 cleanup_rig 误删**——
   当时白名单写了 "Aris_Armature"，但该名在 FULL 档根本不存在；
   Aris 体的真骨架是 Armature.022，被当作"非白名单"删了
2. p3 档里也没有 022（liquefy 流程 body 一直 vertex_groups-only 无骨架）
3. 裙 01S_Skirt_Hi.001 不在 FULL 档（P5 烘过但被 B45_w3 覆盖）
4. 九件中 7 件在场，内裤（_P3前备份名）在场

## 摆姿势测试无法执行的原因

body 无骨架 → 姿势变化不引起任何形变 → 三姿势数字完全相同（实测已证，
P1/P2/P3 三组穿模/空鼓数字逐位一致）。

## 修复步骤（已明确，全为找回/重指，无删除）

1. 从 `aris.blend` append `Armature.022`（411 骨，左腕/腕.L/左足/左ひざ 全名齐）
2. `body.ARMATURE` 修改器 object 重指 022
3. 软料五件挂 022
4. 裙从 `liquefy_final` append 回场
5. 然后摆姿势三姿势测试才能真实运行

## 六次尝试失败原因

- append API 的 directory 参数格式不稳（含 Collection 子目录）
- `libraries.load` 的 dst.objects 会原地变异传入 list（字符串→Object 引用）
- p3 档里没有 022（此前 archive/recovery 被清是二级损失源——022 的副本曾在其中）
