# W3-T1 贴图缺失排查 — w3_armed_v2 基准档的材质 image 引用审计
import bpy, glob, os, json

fin = sorted(glob.glob(os.environ.get('LBT_DATA', '') + '\\w3_armed_v2_*.blend'))[-1]
bpy.ops.wm.open_mainfile(filepath=fin)
print('[载入]', os.path.basename(fin))

# 1) 全部 image 状态
print('== images %d ==' % len(bpy.data.images))
missing = []
ok = []
for img in bpy.data.images:
    if img.name in ('Render Result', 'Viewer Node'):
        continue
    if img.packed_file:
        ok.append((img.name, 'PACKED'))
    elif img.filepath:
        p = bpy.path.abspath(img.filepath)
        if os.path.exists(p):
            ok.append((img.name, p[:70]))
        else:
            missing.append((img.name, img.filepath[:70], p[:70]))
    else:
        missing.append((img.name, 'NO_PATH', '-'))
print('OK: %d  MISSING: %d' % (len(ok), len(missing)))
for nm, fp, ap in missing[:20]:
    print('  [缺] %-28s rel=%s' % (nm, fp))
    print('       abs=%s' % ap)

# 2) 九件的材质树（槽位→节点树→image 节点）
G9 = ['01B_Jacket.007', '013_Button.006', '01S_Skirt_Hi.001', '01N_Panty_Hi.001',
      '00Z_Belt.004', '01F_NeckBelt_Low.003', '022_Coat', '01R_Shose_Hina_Hi',
      '00K_Glove_Hi']
print('== 九件材质审计 ==')
gmat_missing = {}
for n in G9:
    o = bpy.data.objects.get(n)
    if o is None:
        print('%-22s MISSING' % n); continue
    miss = []
    for slot in o.material_slots:
        m = slot.material
        if m is None:
            miss.append('(空槽)'); continue
        if m.use_nodes:
            for nd in m.node_tree.nodes:
                if nd.type == 'TEX_IMAGE' and nd.image:
                    im = nd.image
                    if not im.packed_file and im.filepath:
                        p = bpy.path.abspath(im.filepath)
                        if not os.path.exists(p):
                            miss.append('%s→%s' % (m.name, os.path.basename(im.filepath)))
                    elif not im.filepath and not im.packed_file:
                        miss.append('%s→%s(无路径)' % (m.name, im.name))
    gmat_missing[n] = miss
    print('%-22s 材质%d 缺图%d %s' % (n, len(o.material_slots), len(miss),
          miss[:4] if miss else ''))

json.dump(dict(
    images_total=len(bpy.data.images),
    missing=[(n, f, a) for n, f, a in missing],
    garment_missing=gmat_missing),
    open(os.environ.get('LBT_DATA', '') + '\\w3_tex_audit.json',
         'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('-> w3_tex_audit.json')
sys.stdout.flush()
