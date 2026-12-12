"""快速穿模筛选：近共面 / 互相插入的表面点统计。

纯 numpy + cKDTree，避免 ray-casting 的 BVH 构建开销。
输出 clash_quick.json，供后续精确验证锁定目标。
"""
import itertools
import json
import os

import numpy as np
import trimesh
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
N = 5000
SEED = 20261108
np.random.seed(SEED)

ms = [trimesh.load(os.path.join(HERE, "parts", f"part_{i:02d}.stl"), process=False)
      for i in range(23)]
surf = [trimesh.sample.sample_surface(m, N)[0] for m in ms]
trees, vnorms, verts = [], [], []
for m in ms:
    v = np.asarray(m.vertices)
    verts.append(v)
    vn = np.asarray(m.vertex_normals)
    vnorms.append(vn)
    trees.append(cKDTree(v))
bounds = [np.asarray(m.bounds) for m in ms]
print("prep done", flush=True)

rows = []
for i, j in itertools.combinations(range(23), 2):
    lo = np.maximum(bounds[i][0], bounds[j][0])
    hi = np.minimum(bounds[i][1], bounds[j][1])
    if not np.all(hi > lo):
        continue
    # i 的表面点落在 j 的 AABB 内
    p = surf[i]
    mask = np.all((p >= lo) & (p <= hi), axis=1)
    p = p[mask]
    if len(p) == 0:
        continue
    d, idx = trees[j].query(p, k=1)
    v = verts[j][idx]
    n = vnorms[j][idx]
    signed = np.einsum("ij,ij->i", p - v, n)   # <0 表示该点在 j 表面的内侧
    near = d < 0.006
    inside = near & (signed < -1e-4)
    rows.append(dict(
        i=i, j=j, box_pts=int(mask.sum()),
        near_pts=int(near.sum()), inside_pts=int(inside.sum()),
        inside_frac=float(inside.sum() / max(1, near.sum())),
        min_signed=float(signed[near].min()) if near.any() else None,
        med_signed=float(np.median(signed[near])) if near.any() else None,
        min_d=float(d.min()), med_d=float(np.median(d[near])) if near.any() else None,
    ))

rows.sort(key=lambda r: -r["inside_pts"])
print("\n=== TOP 20 by inside-ish surface points ===")
for r in rows[:20]:
    print(f"  {r['i']:02d}-{r['j']:02d} inside={r['inside_pts']:>5} near={r['near_pts']:>5} "
          f"frac={r['inside_frac']:.3f} med_signed={r['med_signed']} min_d={r['min_d']:.6f}")

json.dump(rows, open(os.path.join(HERE, "clash_quick.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("\nWROTE clash_quick.json pairs", len(rows), flush=True)
