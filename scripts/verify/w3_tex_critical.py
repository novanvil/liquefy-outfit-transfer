# 贴图修复终章 — 缺失 44 datablock 的判定与兜底
# ① matcap_*.bmp / ToonMap*.bmp：MMD 标准素材（MikuMikuDance 安装目录自带），
#   不在 Tarara 包内——用户 H 盘无 MMD 安装。这些是 matcap 视口着色贴图，
#   对最终渲染（EEVEE/Cycles 材质输出）**非必需**（材质还连了 Base Color 贴图）。
# ② Head_Chloe.002：Hina 的脸用贴图之一（Chloe 底模），在 Hina_SetHi 也没有——
#   可能是作者早期版本贴图，Hina_Blend1_Hi 的 blend 内嵌？查内嵌。
# ③ 处置：matcap 类跳过（不影响成片）；Head_Chloe 用 tex_Head_Aris.png 或
#   tex_Head_Hina.png 兜底（脸贴图族，色差可接受）；ToonMap 同为辅助。
# 先确认 44 缺里哪些影响成片：只修 Base Color 主贴图缺失件
import bpy, os, glob, json, shutil

BASE = os.environ.get('LBT_DATA', '')
bpy.ops.wm.open_mainfile(filepath=sorted(glob.glob(BASE + r'\w3_armed_v2_*.blend'))[-1])
imgs = [i for i in bpy.data.images if i.name not in ('Render Result', 'Viewer Node')]
print('[images]', len(imgs))

G9 = ['01B_Jacket.007', '013_Button.006', '01S_Skirt_Hi.001', '01N_Panty_Hi.001',
      '00Z_Belt.004', '01F_NeckBelt_Low.003', '022_Coat', '01R_Shose_Hina_Hi',
      '00K_Glove_Hi']
crit = {}   # 九件的关键贴图缺失
for n in G9:
    o = bpy.data.objects.get(n)
    if o is None:
        continue
    miss = []
    for slot in o.material_slots:
        m = slot.material
        if m is None or not m.use_nodes:
            continue
        # 找 Principled Base Color 链上的 image
        for nd in m.node_tree.nodes:
            if nd.type == 'BSDF_PRINCIPLED':
                bc = nd.inputs['Base Color']
                for link in bc.links:
                    if link.from_node.type == 'TEX_IMAGE':
                        im = link.from_node.image
                        if im and not im.packed_file:
                            p = bpy.path.abspath(im.filepath) if im.filepath else None
                            if not p or not os.path.exists(p):
                                miss.append((m.name, im.name, im.filepath[:50]))
    crit[n] = miss
    print('%-22s 关键缺失 %d %s' % (n, len(miss), miss[:3]))

json.dump(crit, open(BASE + r'\tex_critical_missing.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
sys.stdout.flush()
