"""L13 正负双向单骨扫描 -> 每根骨每轴的非对称安全旋转限制。

为什么双向：左右骨局部轴在世界空间同向，镜像动作靠角度取反；同号角度会让
一侧撞进躯干、另一侧拉开。因此一个 ±limit 的对称约束会误伤安全方向。

判据：穿模采样点增量 > 5% rest 基线即越限。new_pairs（新增接触对）只记录
不作硬判据——rest 本身已有 18 对互穿，微小旋转产生 1~2 对新接触不代表装配
逻辑崩坏，且该计数对近共面抖动过于敏感。
"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pose_stress as ps  # noqa: E402

ANGLES = {'X': [5, 10, 15, 20, 30, 45, 60],
          'Z': [5, 10, 15, 20, 30, 45, 60],
          'Y': [10, 30, 60]}
AXES = {'X': ps.AX_X, 'Y': (0, 1, 0), 'Z': ps.AX_Z}

r0, rest_ctr, rest_pairs = ps.measure('rest', 0)
base = r0['total_inside']
thr = max(40, int(base * 0.05))
print('REST', base, 'threshold', thr, 'existing_clash_pairs', len(rest_pairs), flush=True)

bones = [b.name for b in __import__('bpy').data.objects['PartRig'].data.bones]
out = {}
t0 = time.time()
for bn in bones:
    out[bn] = {}
    for axname, ax in AXES.items():
        dirs = {}
        for sign, key in [(1, 'pos'), (-1, 'neg')]:
            seq = []
            for d in ANGLES[axname]:
                r, ctr, pairset = ps.measure('single', d, spec=[(bn, ax, sign * d)])
                seq.append(dict(deg=d, delta=r['total_inside'] - base,
                                n_new=len(pairset - rest_pairs)))
            safe = 0
            for q in seq:
                if q['delta'] > thr:
                    break
                safe = q['deg']
            dirs[key] = dict(safe_deg=safe, seq=seq)
        out[bn][axname] = dirs
        print(f"BONE {bn:<20} {axname} safe +{dirs['pos']['safe_deg']:>2} / "
              f"-{dirs['neg']['safe_deg']:>2}  "
              f"pos={[q['delta'] for q in dirs['pos']['seq']]} "
              f"neg={[q['delta'] for q in dirs['neg']['seq']]}", flush=True)

json.dump(dict(rest_baseline=base, threshold=thr, criterion='delta_inside > 5% of rest',
               angles=ANGLES, axes_note=dict(X='前后摆动', Y='自转', Z='左右外展'),
               bones=out),
          open(os.path.join(HERE, 'pose_limits.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
locked = [(bn, ax) for bn, bv in out.items() for ax, av in bv.items()
          if av['pos']['safe_deg'] == 0 and av['neg']['safe_deg'] == 0]
print('FULLY_LOCKED', len(locked), locked, flush=True)
print('TOTAL_SEC', round(time.time() - t0, 1), flush=True)
