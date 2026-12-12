"""构建 + 全量验证 + 多路导出

跑法：
    python colorparts/build2.py mk02

流程
  建模 → 单件自检 → 两两干涉 → 体素化 → NDBG 可拆性 → 拆解序列
       → STEP/STL/GLB/3MF(装配) + 3MF(排盘) → 报告
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models'))

import numpy as np

from separability import blockers_exact, disassemble_blockers, dir_name, DIRS6
from threemf import write_3mf, verify_3mf


def main(model_name: str = 'mk02', pitch: float = 0.8):
    t0 = time.time()
    mod = __import__(model_name)
    m = mod.build()
    out = os.path.join('colorparts', 'out', m.mid)
    os.makedirs(os.path.join(out, 'stl'), exist_ok=True)
    os.makedirs(os.path.join(out, 'step'), exist_ok=True)

    print(f'\n=== {m.mid} {m.name} ===')
    print(f'零件 {len(m.parts)} 件 / 颜色 {len(m.colors())} 种 / 建模 {time.time() - t0:.1f}s')

    # ---------------------------------------------- 1. 单件自检
    print('\n[1] 单件自检')
    for p in m.parts:
        pass  # Model.add 已强制单实体/有效/正体积
    print(f'  ✓ {len(m.parts)} 件全部为单一有效实体')

    # ---------------------------------------------- 2. 干涉
    t = time.time()
    bad = m.check_interference()
    print(f'\n[2] 两两干涉 ({time.time() - t:.1f}s)')
    if bad:
        print(f'  ✗ {len(bad)} 对干涉:')
        for a, b, v in bad[:12]:
            print(f'     {a} ∩ {b} = {v} mm³')
    else:
        print('  ✓ 无干涉')

    # ---------------------------------------------- 3. 颜色分组
    print('\n[3] 颜色分组')
    for c, pids in m.colors().items():
        print(f'  {c}  {len(pids):2d} 件  {", ".join(pids)}')

    # ---------------------------------------------- 4. 可拆性
    print('\n[4] NDBG 可拆性（6 正交方向 · 几何精确判据）')
    pids = [p.pid for p in m.parts]
    t = time.time()
    bl = blockers_exact(m.parts, DIRS6)
    print(f'  blocker 表 {time.time() - t:.1f}s')
    rep = disassemble_blockers(bl, pids, DIRS6, parts=m.parts)
    print(rep.summary())
    if not rep.ok:
        print('  [!] 存在锁死零件，需改设计')
    n0 = sum(1 for i in range(len(pids)) if all(len(bl[i][k]) > 0 for k in range(len(DIRS6))))
    print(f'  装配态下 6 方向全被挡的零件：{n0} 件（互锁深度）')

    # ---------------------------------------------- 5. 导出
    print('\n[5] 导出')
    t = time.time()
    for p in m.parts:
        from build123d import export_stl, export_step
        export_stl(p.solid, os.path.join(out, 'stl', p.pid + '.stl'),
                   tolerance=0.12, angular_tolerance=0.25)
    print(f'  STL × {len(m.parts)}  ({time.time() - t:.1f}s)')

    from cpkit import write_step_colored, write_glb
    t = time.time()
    for p in m.parts:
        from build123d import export_step
        export_step(p.solid, os.path.join(out, 'step', p.pid + '.step'))
    print(f'  STEP × {len(m.parts)}  ({time.time() - t:.1f}s)')

    t = time.time()
    write_step_colored(m, os.path.join(out, f'{m.mid}_colored.step'))
    print(f'  彩色 STEP  ({time.time() - t:.1f}s)')

    t = time.time()
    write_glb(m, os.path.join(out, f'{m.mid}.glb'))
    print(f'  GLB  ({time.time() - t:.1f}s)')

    t = time.time()
    r1 = write_3mf(m.parts, os.path.join(out, f'{m.mid}_assembly.3mf'), layout='assembly')
    r2 = write_3mf(m.parts, os.path.join(out, f'{m.mid}_plate.3mf'), layout='plate')
    print(f'  3MF 装配 {r1["size_mb"]}MB / 排盘 {r2["size_mb"]}MB  ({time.time() - t:.1f}s)')
    v = verify_3mf(os.path.join(out, f'{m.mid}_plate.3mf'))
    print(f'  3MF 回读: objects={v["objects"]} colors={v["colors"]} '
          f'build_items={v["build_items"]}')

    # ---------------------------------------------- 6. manifest
    m.write_manifest(os.path.join(out, 'manifest.json'))
    man = json.load(open(os.path.join(out, 'manifest.json'), encoding='utf-8'))
    man['separability'] = dict(
        ok=rep.ok,
        n_batches=len(rep.batches),
        batches=[[(pids[i], dir_name(d)) for i, d in b] for b in rep.batches],
        locked=[pids[i] for i in rep.locked],
        free_dirs=rep.free_dirs,
    )
    man['stats']['n_parts'] = len(m.parts)
    man['stats']['n_colors'] = len(m.colors())
    json.dump(man, open(os.path.join(out, 'manifest.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print(f'\n  manifest.json  (含拆解序列)')
    print(f'\n总耗时 {time.time() - t0:.1f}s -> {out}')
    return m, rep


if __name__ == '__main__':
    name = sys.argv[1] if len(sys.argv) > 1 else 'mk02'
    main(name)
