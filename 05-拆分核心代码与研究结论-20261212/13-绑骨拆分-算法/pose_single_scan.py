"""L13 单骨双轴细扫描：把「摆姿势穿模」定位到具体骨骼与旋转轴。

复用 pose_stress 的 BVH 奇偶射线测量；固定顶点采样，保证跨角度可比。
输出每个 (骨, 轴) 的安全角，供 build_v3.py 生成 LIMIT_ROTATION 约束。
"""
import json
import os
import sys
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pose_stress as ps  # noqa: E402

ANGLES = [5, 10, 15, 20, 30, 45, 60]
AXES = {'X': ps.AX_X, 'Z': ps.AX_Z}

r0, rest_ctr, rest_pairs = ps.measure('rest', 0)
base = r0['total_inside']
thr = max(40, int(base * 0.05))
print('REST', base, 'threshold', thr, 'pairs', len(rest_pairs), flush=True)

bones = [b.name for b in bpy.data.objects['PartRig'].data.bones]
out = {}
t0 = time.time()
for bn in bones:
    out[bn] = {}
    for axname, ax in AXES.items():
        seq = []
        for d in ANGLES:
            r, ctr, pairset = ps.measure('single', d, spec=[(bn, ax, d)])
            seq.append(dict(
                deg=d,
                inside=r['total_inside'],
                delta=r['total_inside'] - base,
                n_new=len(pairset - rest_pairs),
                new=sorted(pairset - rest_pairs),
                disp=float(np.linalg.norm(ctr - rest_ctr, axis=1).max())))
        safe = 0
        for q in seq:
            if q['delta'] > thr or q['n_new'] >= 2:
                break
            safe = q['deg']
        out[bn][axname] = dict(safe_deg=safe, worst_delta=max(q['delta'] for q in seq),
                               worst_new=max(q['n_new'] for q in seq), seq=seq)
        print(f"BONE {bn:<20} {axname} safe={safe:>2} "
              f"delta={[q['delta'] for q in seq]} new={[q['n_new'] for q in seq]}",
              flush=True)

json.dump(dict(rest_baseline=base, threshold=thr, angles=ANGLES,
               axes_note=dict(X='前后摆动', Z='左右外展'), bones=out),
          open(os.path.join(HERE, 'pose_single_scan.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)

worst = sorted(((v['worst_delta'], bn, ax) for bn, bv in out.items()
                for ax, v in bv.items()), reverse=True)[:10]
print('TOP_RISK', worst, flush=True)
print('TOTAL_SEC', round(time.time() - t0, 1), flush=True)
