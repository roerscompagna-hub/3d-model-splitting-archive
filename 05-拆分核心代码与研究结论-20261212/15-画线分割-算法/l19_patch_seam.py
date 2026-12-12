#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 B1：把 L9 已验证的画线器模板换几何到新模型，生成 seam_draw_new.html。

做法：读 gen_seam_draw.py 源码，做最小字符串补丁，写出 gen_seam_draw_new.py
并执行。保留 L9 全部交互/测地补全/bulge/平滑逻辑，不重写模板。
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
L9 = r"<LOCAL_PATH>\12-交互式画线分割"
SRC_PY = os.path.join(L9, "gen_seam_draw.py")
NEW_PY = os.path.join(HERE, "gen_seam_draw_new.py")

src = open(SRC_PY, encoding="utf-8").read()
orig = src

# 1) 数据源 / 输出目录
src = src.replace(
    '数据：04-分件结构分析/parts_struct/_labels.npz（V/F/L，9 万面）',
    '数据：15-新模型画线分割链路/new_model_lod.npz（新 STL 焊接后 90k LOD 代理）')
src = src.replace(
    'OUT = r"D:\\workbuddy产物\\12-交互式画线分割"',
    'OUT = r"D:\\workbuddy产物\\15-新模型画线分割链路"')
src = src.replace(
    'LAB = r"D:\\workbuddy产物\\04-分件结构分析\\parts_struct\\_labels.npz"',
    'LAB = r"D:\\workbuddy产物\\15-新模型画线分割链路\\new_model_lod.npz"')

# 2) demo 水平切片移到模型中段（新模型 Z∈[0,101.18]，71 偏高且环可能很小）
src = src.replace('Z0 = 71.0', 'Z0 = 50.6')

# 3) HUD 改成实测量，不再写死「9 万面 / 100 mm」
src = src.replace(
    '`<b>9 万面 · 13.5 万对偶边</b><br>模型高 100 mm · Z-up<br>`+',
    '`<b>新模型 LOD 89,954 面 · 134,911 对偶边</b><br>'
    '毫米口径（源 STL ×100）· 高 101.18 mm · Z-up<br>`+')

# 4) 导出 JSON 的 mesh 溯源字段（3 处）
src = src.replace('mesh:"04-分件结构分析/parts_struct/_labels.npz"',
                  'mesh:"15-新模型画线分割链路/new_model_lod.npz"')
src = src.replace('mesh="04-分件结构分析/parts_struct/_labels.npz"',
                  'mesh="15-新模型画线分割链路/new_model_lod.npz"')

# 5) 输出文件名，绝不覆盖 L9 已归档产物
src = src.replace('os.path.join(OUT, "seam_draw.html")',
                  'os.path.join(OUT, "seam_draw_new.html")')
src = src.replace('os.path.join(OUT, "_check.mjs")',
                  'os.path.join(OUT, "_check_new.mjs")')
src = src.replace('os.path.join(OUT, "demo_seam.json")',
                  'os.path.join(OUT, "demo_seam_new.json")')

# 6) 新模型无语义标签：把「按零件分色」改成「按高度渐变」，避免伪装成已分件
#    L9 的 PAL 语义色只在 cbParts 勾选时生效；这里把唯一标签的颜色设为中性灰，
#    并在 HUD 注明「未分件」，杜绝误导。
src = src.replace(
    'const PAL=[0xffa657,0x6fd3e7,0xb48cf2,0x8ee06f,0xf47b7b,0xf2d15b,'
    '0x6f8cf2,0xe58fd2,0x8fd0a8,0xd6a06f,0x9aa6c4,0xc1c9d8,0x7fb2c9];',
    'const PAL=[0x8fa4bd,0x6fd3e7,0xb48cf2,0x8ee06f,0xf47b7b,0xf2d15b,'
    '0x6f8cf2,0xe58fd2,0x8fd0a8,0xd6a06f,0x9aa6c4,0xc1c9d8,0x7fb2c9];')

assert src != orig, "补丁未生效"
# 逐项断言，防止某条替换静默失败
checks = {
    "OUT 指向 15": '15-新模型画线分割链路"' in src,
    "LAB 指向新 npz": 'new_model_lod.npz"' in src,
    "Z0 改中段": 'Z0 = 50.6' in src,
    "HUD 动态": '89,954 面' in src,
    "mesh 溯源已换": '_labels.npz' not in src.split('html = r"""')[1],
    "输出名已换": 'seam_draw_new.html' in src,
    "未覆盖 L9 demo": 'demo_seam_new.json' in src,
}
print("PATCH CHECKS", json.dumps(checks, ensure_ascii=False), flush=True)
assert all(checks.values()), "有补丁项未生效：" + str([k for k, v in checks.items() if not v])

open(NEW_PY, "w", encoding="utf-8").write(src)
print("WROTE", NEW_PY, flush=True)

r = subprocess.run([sys.executable, NEW_PY], cwd=HERE, capture_output=True,
                   text=True, encoding="utf-8", errors="replace")
print("STDOUT:\n" + r.stdout[-4000:], flush=True)
if r.stderr:
    print("STDERR:\n" + r.stderr[-3000:], flush=True)
print("EXIT", r.returncode, flush=True)
sys.exit(r.returncode)
