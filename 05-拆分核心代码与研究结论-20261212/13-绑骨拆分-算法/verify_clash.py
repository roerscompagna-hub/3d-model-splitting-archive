"""对穿模最严重的零件对做精确验证：有符号距离（闭合网格上 sd<0 即在实体内部）。

避开 ray-casting 的大数组内存峰值，分批计算。
"""
import json
import os

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
N = 3000
BATCH = 200
np.random.seed(20261108)
res = {}

for a, b in [(2, 13), (5, 10), (2, 7), (13, 2)]:
    ma = trimesh.load(os.path.join(HERE, "parts", f"part_{a:02d}.stl"), process=False)
    mb = trimesh.load(os.path.join(HERE, "parts", f"part_{b:02d}.stl"), process=False)
    pa = trimesh.sample.sample_surface(ma, N)[0]
    bb = np.asarray(mb.bounds)
    sel = pa[np.all((pa >= bb[0]) & (pa <= bb[1]), axis=1)]
    if len(sel) > 1200:
        sel = sel[np.random.choice(len(sel), 1200, replace=False)]
    print(f"pair {a:02d}-{b:02d}: candidates {len(sel)}", flush=True)
    if len(sel) == 0:
        continue
    sds = []
    for k in range(0, len(sel), BATCH):
        sds.append(np.asarray(trimesh.proximity.signed_distance(mb, sel[k:k + BATCH])))
    sd = np.concatenate(sds)
    inside = sd < -1e-6
    near = np.abs(sd) < 1e-4
    rec = dict(
        pair=[a, b], candidates=int(len(sel)),
        inside_count=int(inside.sum()), inside_frac=float(inside.mean()),
        min_signed=float(sd.min()), median_signed=float(np.median(sd)),
        p05_signed=float(np.percentile(sd, 5)),
        near_coplanar_count=int(near.sum()), near_coplanar_frac=float(near.mean()),
        max_penetration=float(-sd.min()) if sd.min() < 0 else 0.0,
        sd_hist={
            "lt_-1e-4": int((sd < -1e-4).sum()),
            "-1e-4..0": int(((sd >= -1e-4) & (sd < 0)).sum()),
            "0..1e-4": int(((sd >= 0) & (sd < 1e-4)).sum()),
            "1e-4..1e-3": int(((sd >= 1e-4) & (sd < 1e-3)).sum()),
            "ge_1e-3": int((sd >= 1e-3).sum()),
        },
    )
    res[f"{a:02d}_{b:02d}"] = rec
    print("  ", json.dumps(rec), flush=True)

json.dump(res, open(os.path.join(HERE, "clash_verify.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("WROTE clash_verify.json", flush=True)
