import bpy, os, json
import numpy as np
BASE = os.environ.get('LBT_DATA', '')
LOG = os.environ.get('LBT_REPO', '') + '\\manifests\\diag_bunny_full.txt'
out = []
def W(*a): out.append(" ".join(str(x) for x in a))

# ========== A) hi1.blend（Hina 源）里所有 bunny 相关对象 ==========
bpy.ops.wm.open_mainfile(filepath=BASE + r"\hi1.blend")
W("========== A) hi1.blend (Hina 源) bunny 相关 ==========")
rows = []
for o in bpy.data.objects:
    if o.type != "MESH": continue
    nm = o.name
    if not any(k in nm for k in ("Bunny","RevBunny","バニー","NeckRibbon","Heart")): continue
    v = len(o.data.vertices)
    # 判定刚体代理：顶点数极小 or 在 rigidbodies 相关集合
    cols = [c.name for c in o.users_collection]
    is_rb = ("rigid" in " ".join(cols).lower()) or ("Rigid" in " ".join(cols)) or v <= 40
    rows.append((nm, v, is_rb, cols))
rows.sort()
for nm, v, is_rb, cols in rows:
    W("  %-32s v=%-6d %s  colls=%s" % (nm, v, "RB" if is_rb else "GARMENT", cols[:2]))
W("  ---- 合计 %d（服装 %d / 刚体 %d）" % (len(rows), sum(1 for r in rows if not r[2]), sum(1 for r in rows if r[2])))

# 分类汇总：按族名
fam = {}
for nm, v, is_rb, cols in rows:
    key = nm.split(".")[0]
    fam.setdefault(key, []).append((nm, v, is_rb))
W("  ---- 族清单 ----")
for k in sorted(fam):
    vs = [x[1] for x in fam[k]]
    rb = all(x[2] for x in fam[k])
    W("    %-28s 实例=%d v=%s %s" % (k, len(fam[k]), vs[:4], "RB" if rb else ""))

# ========== B) 当前产物档里 bunny 相关 ==========
bpy.ops.wm.open_mainfile(filepath=BASE + r"\g4_bunny_liquefy_fixed.blend")
W("")
W("========== B) g4_bunny_liquefy_fixed.blend 现状 ==========")
hina_c = bpy.data.collections.get("Hina_Bunny_迁移")
W("  Hina_Bunny_迁移: %d 件" % len(hina_c.objects))
for o in sorted(hina_c.objects, key=lambda x: x.name):
    if o.type != "MESH": continue
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    W("    %-32s v=%-6d z=[%.3f,%.3f] hide=%s" % (o.name, len(V), V[:,2].min(), V[:,2].max(), o.hide_viewport))
# 全场景 bunny 相关（含 Aris 侧）
W("  ---- 全场景 bunny 相关（不在 Hina_Bunny_迁移 的）----")
for o in bpy.data.objects:
    if o.type != "MESH": continue
    nm = o.name
    if not any(k in nm for k in ("Bunny","RevBunny","バニー","NeckRibbon")): continue
    if nm in hina_c.objects: continue
    V = np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co", V); V = V.reshape(-1,3)
    W("    %-32s v=%-6d z=[%.3f,%.3f] colls=%s" % (nm, len(V), V[:,2].min(), V[:,2].max(), [c.name for c in o.users_collection][:2]))

open(LOG, "w", encoding="utf-8").write("\n".join(out))
print("-> ", LOG)
print("\n".join(out[:60]))