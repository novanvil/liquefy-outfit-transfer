# 贴图修复 — 从两个原包 textures\ 重建 _archive_site_ascii\textures\ 目录
# blend 引用是相对路径 //textures\xxx —— 只要把同名文件放进 blend 旁的 textures\ 即全修
import bpy, os, glob, json, shutil

BASE = os.environ.get('LBT_DATA', '')
SRC_DIRS = [
    os.environ.get('LBT_SITE', '') + '\\_原包解压\\Aris_Set1_Hi\\Aris_Set1_Hi_1.0\\textures',
    os.environ.get('LBT_SITE', '') + '\\_原包解压\\Hina_SetHi\\Hina_SetHi_1.02\\textures',
]
# 建贴图池索引
pool = {}
for d in SRC_DIRS:
    for f in glob.glob(os.path.join(d, '*')):
        if os.path.isfile(f):
            pool.setdefault(os.path.basename(f), f)
print('[池] %d 张可用贴图' % len(pool))

# 收集 blend 需求（相对路径文件名）
bpy.ops.wm.open_mainfile(filepath=sorted(glob.glob(BASE + r'\w3_armed_v2_*.blend'))[-1])
need = {}
for img in bpy.data.images:
    if img.name in ('Render Result', 'Viewer Node') or not img.filepath:
        continue
    if img.packed_file:
        continue
    rel = img.filepath.replace('\\', '/')
    bn = os.path.basename(rel)
    if bn:
        need[bn] = rel
print('[需求] %d 张唯一文件名' % len(need))

# 建 textures 目录并拷贝
tdir = os.path.join(BASE, 'textures')
os.makedirs(tdir, exist_ok=True)
fixed, still = 0, []
for bn, rel in need.items():
    if bn in pool:
        shutil.copy2(pool[bn], os.path.join(tdir, bn))
        fixed += 1
    else:
        still.append(bn)
print('[修复] %d / 仍缺 %d' % (fixed, len(still)))
for s in still[:20]:
    print('  仍缺:', s)
json.dump(dict(fixed=fixed, still=still), open(BASE + r'\tex_fix_report.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# 复核：重新审计 image 存在性
ok = sum(1 for img in bpy.data.images
         if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)))
print('[复核] image 可解析: %d / %d' % (ok, len(bpy.data.images)))
sys.stdout.flush()
