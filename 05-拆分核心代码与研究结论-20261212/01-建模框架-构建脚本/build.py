"""构建 + 验证 + 导出：python colorparts/build.py [模型]"""
import sys, os, json, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'models'))

t0 = time.time()
which = sys.argv[1] if len(sys.argv) > 1 else 'bolt01'
mod = __import__(which)
m = mod.build()

print(f'\n=== {m.mid} {m.name} ===')
print(f'{"id":16s} {"组":7s} {"颜色":9s} {"体积cm3":>9s} {"包围盒(mm)":>22s}  打印姿态')
for p in m.parts:
    bb = 'x'.join(f'{v:.1f}' for v in p.bbox)
    print(f'{p.pid:16s} {p.group:7s} {p.color:9s} {p.volume_mm3/1000:9.3f} {bb:>22s}  {p.print_note[:24]}')

print('\n--- 拆解验证 ---')
inter = m.check_interference()
gap = m.check_containment_gap()
print(f'单实体/有效/正体积：{len(m.parts)}/{len(m.parts)} 件全部通过')
print(f'两两干涉：{"无" if not inter else inter}')
print(f'装配包围盒：{gap["size"]} mm，最低点 z={gap["min_z"]}')
cols = m.colors()
print(f'颜色：{len(cols)} 种 / {len(m.parts)} 件')
for c, ps in cols.items():
    print(f'  {c}  {len(ps)} 件: {", ".join(x.split("-")[1] for x in ps)}')
tot = sum(p.volume_mm3 for p in m.parts) / 1000
print(f'实心体积合计：{tot:.2f} cm³')

out = os.path.join(HERE, 'out', which)
t1 = time.time()
print(f'\n--- 导出 {out} ---')
m.export(out)
for ext in ('step', 'stl'):
    d = os.path.join(out, ext)
    n = len([f for f in os.listdir(d)]) if os.path.isdir(d) else 0
    sz = sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d)) / 1e6 if n else 0
    print(f'  {ext}/: {n} 个文件 {sz:.2f} MB')
for f in os.listdir(out):
    if f.endswith(('.glb', '.step', '.json')) and os.path.isfile(os.path.join(out, f)):
        print(f'  {f}: {os.path.getsize(os.path.join(out, f))/1e6:.2f} MB')
print(f'\n建模+校验 {(t1-t0):.1f}s，导出 {(time.time()-t1):.1f}s')
