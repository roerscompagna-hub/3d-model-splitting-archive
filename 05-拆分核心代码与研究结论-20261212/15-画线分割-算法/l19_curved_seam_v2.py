#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 扩展 v2：非共面割线 -> Delaunay 高度场膜 -> 封闭曲面切割体。

v1 用径向环，因闭环非星形（8 次极角回折）产生自交，cutter 非流形，已留失败证据。
v2 改用 2D Delaunay 三角化，不假设星形：
  点集 = 割线环点(投影 XY) + 大圆外框点；
  z = 环点取割线真实高度，外框点取拟合平面高度；
  膜 = Delaunay 三角形；凸包边界(外框) -> 侧壁 + 顶盖，挤出成封闭实体。
"""
import json
import os
import struct
from collections import defaultdict

import numpy as np
import trimesh
from scipy.spatial import Delaunay

HERE = os.path.dirname(os.path.abspath(__file__))
z = np.load(os.path.join(HERE, "new_model_lod.npz"), allow_pickle=True)
V, F = z["verts"], z["faces"]
NF = len(F)
Z0, K, W = 64.0, 7.0, 31.0

surf_z = lambda x, y: Z0 + K * (x / W) ** 2
tri = V[F]
G = tri[:, :, 2] - surf_z(tri[:, :, 0], tri[:, :, 1])
segs = []
for fi in range(NF):
    g = G[fi]
    pts = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        if g[a] * g[b] < 0:
            w = g[a] / (g[a] - g[b])
            pts.append(tri[fi, a] + w * (tri[fi, b] - tri[fi, a]))
        elif abs(g[a]) < 1e-7:
            pts.append(tri[fi, a])
    if len(pts) == 2:
        segs.append((fi, pts[0], pts[1]))

adj = defaultdict(list)
for i, (fi, p, q) in enumerate(segs):
    a, b = tuple(np.round(p, 2)), tuple(np.round(q, 2))
    adj[a].append((i, b))
    adj[b].append((i, a))


def walk(start):
    pts, fids, used, cur = [start], [], set(), start
    while True:
        cand = [(i, b) for i, b in adj.get(cur, []) if i not in used]
        if not cand or len(fids) > len(segs) + 2:
            break
        i, b = cand[0]
        used.add(i)
        fids.append(segs[i][0])
        pts.append(b)
        cur = b
    return np.asarray(pts, float), fids


starts = [s for s in adj if len(adj[s]) == 1] or list(adj.keys())[:30]
P, fids = max((walk(s) for s in starts), key=lambda x: len(x[1]))
loop = np.array([(P[i] + P[i + 1]) / 2 for i in range(len(fids))], dtype=np.float64)

cent = loop.mean(0)
_, _, vh = np.linalg.svd(loop - cent, full_matrices=False)
n = vh[-1]
if n[2] < 0:
    n = -n
rms = float(np.sqrt((((loop - cent) @ n) ** 2).mean()))
plane_z = lambda x, y: cent[2] - (n[0] * (x - cent[0]) + n[1] * (y - cent[1])) / n[2]
print("LOOP", len(loop), "RMS", round(rms, 4), "mm", flush=True)

# 去掉闭合重复端点，保留 walk 原始环序
q = loop[:, :2]
qc = q.mean(0)
R, RZ = q.copy(), loop[:, 2].copy()
if np.linalg.norm(R[0] - R[-1]) < 1e-6:
    R, RZ = R[:-1], RZ[:-1]
NR = len(R)

# 大圆外框：半径 300 mm，52 点，z 取拟合平面（外框本身共面，凸包确定）
M = 52
th = np.linspace(0, 2 * np.pi, M, endpoint=False)
OUT = np.column_stack([qc[0] + 300 * np.cos(th), qc[1] + 300 * np.sin(th)])
OUTZ = np.array([plane_z(x, y) for x, y in OUT])

pts2 = np.vstack([R, OUT])
pts_z = np.concatenate([RZ, OUTZ])
DT = Delaunay(pts2)
mem = DT.simplices.astype(np.int64)          # 2D Delaunay，无自交
verts = np.column_stack([pts2, pts_z])
print("DELAUNAY verts", len(verts), "triangles", len(mem), flush=True)

# 外框顶点索引 = NR..NR+M-1，按 th 顺序即凸包环序
TOP = float(max(verts[:, 2].max(), 101.2)) + 260.0
top_ring = np.column_stack([OUT, np.full(M, TOP)])
top_center = np.array([[qc[0], qc[1], TOP]])
allv = np.vstack([verts, top_ring, top_center])
toff, tci = len(verts), len(allv) - 1

side, lid = [], []
for i in range(M):
    j = (i + 1) % M
    a, b = NR + i, NR + j
    side.append((a, b, toff + j))
    side.append((a, toff + j, toff + i))
    lid.append((toff + i, tci, toff + j))
allf = np.vstack([mem, np.asarray(side + lid, dtype=np.int64)])

cutter = trimesh.Trimesh(vertices=allv, faces=allf, process=True)
cutter.fix_normals()      # 统一朝外，避免绕序不一致导致布尔失败
e = cutter.edges_unique
cnt = np.bincount(cutter.edges_unique_inverse, minlength=len(e))
info = dict(vertices=int(len(cutter.vertices)), faces=int(len(cutter.faces)),
            watertight=bool(cutter.is_watertight),
            winding=bool(cutter.is_winding_consistent),
            boundary_edges=int((cnt == 1).sum()),
            nonmanifold_edges=int((cnt > 2).sum()),
            volume=float(cutter.volume),
            components=len(cutter.split(only_watertight=False)),
            bounds=cutter.bounds.round(3).tolist())
print("CUTTER_V2", json.dumps(info, ensure_ascii=False), flush=True)


def write_stl(path, m, name):
    v = np.asarray(m.vertices, np.float64)
    f = np.asarray(m.faces, np.int64)
    t = v[f].astype(np.float32)
    nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    ln = np.linalg.norm(nr, axis=1)
    ln[ln == 0] = 1.0
    nr /= ln[:, None]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec = np.zeros(len(f), dtype=dt)
    rec["n"], rec["v"] = nr, t
    hdr = (name.encode("ascii", "replace") + b" " * 80)[:80]
    with open(path, "wb") as fh:
        fh.write(hdr)
        fh.write(struct.pack("<I", len(f)))
        fh.write(rec.tobytes())
    return os.path.getsize(path)


cp = os.path.join(HERE, "L19_curved_cutter_v2.stl")
cs = write_stl(cp, cutter, "curved_cutter_v2")

rep = dict(method="2D Delaunay 高度场膜 + 凸包侧壁/顶盖挤出（不假设星形）",
           v1_failure="径向环法因闭环非星形产生 5 条非流形边 / 5 个连通块，见 l19_curved_seam_report.json",
           coplanar_rms_mm=rms, pipeline_would_reject=bool(rms >= 0.5),
           loop=dict(slice_faces=len(segs), contour_faces=len(fids), ring_points=NR,
                     closed=bool(np.linalg.norm(P[0] - P[-1]) < 3.0)),
           membrane=dict(delaunay_points=len(verts), triangles=len(mem),
                         outer_ring_points=M, outer_radius_mm=300, top_z=TOP),
           cutter=dict(stl=cp, bytes=cs, **info),
           usable=bool(info["watertight"] and info["winding"]
                       and info["nonmanifold_edges"] == 0 and info["components"] == 1))
json.dump(rep, open(os.path.join(HERE, "l19_curved_v2_report.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print("USABLE", rep["usable"], flush=True)
