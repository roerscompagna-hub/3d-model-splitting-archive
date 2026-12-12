#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 扩展：非共面（弯曲）闭环割线 + 曲面切割体构造。

目标：补上平面布尔链路的最大缺口——割线不共面时，能否仍切出两件封闭实体。

做法：
1) 定义高度场曲面 g(x,y,z) = z - [z0 + k*(x/W)^2]（抛物面，明显非共面）；
   在 90k LOD 网格上按边求交，取最长闭环。
2) 由闭环点构造一张覆盖整个模型 XY 范围的「高度场膜」：
   环内保持割线真实高度，环外回落到拟合平面，中心取环高均值；
   沿径向多圈三角化（圆盘拓扑）。
3) 把膜挤出成封闭实体「膜上方半空间」：底面=膜、顶面=统一高平面、
   侧面=最外环柱壁。先验 cutter 自身水密/流形，再交给 Blender 做布尔。

所有输出独立文件，绝不覆盖 L19 已成功的平面切割产物。
"""
import json
import os
import struct
from collections import defaultdict

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
z = np.load(os.path.join(HERE, "new_model_lod.npz"), allow_pickle=True)
V, F = z["verts"], z["faces"]
NF = len(F)

Z0 = 64.0
K = 7.0          # 抛物面起伏幅度 mm（刻意让共面 RMS 远超 0.5 mm）
W = 31.0         # X 半宽，用于归一化


def surf_z(x, y):
    return Z0 + K * (x / W) ** 2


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
chains = [walk(s) for s in starts]
P, fids = max(chains, key=lambda x: len(x[1]))
loop = np.array([(P[i] + P[i + 1]) / 2 for i in range(len(fids))], dtype=np.float64)
print("LOOP", len(loop), "slice faces", len(segs), flush=True)

# 共面性判据：PCA 拟合平面的 RMS（流水线阈值 0.5 mm）
cent = loop.mean(0)
_, _, vh = np.linalg.svd(loop - cent, full_matrices=False)
n = vh[-1]
if n[2] < 0:
    n = -n
resid = (loop - cent) @ n
rms = float(np.sqrt((resid ** 2).mean()))
plane_z = lambda x, y: cent[2] - (n[0] * (x - cent[0]) + n[1] * (y - cent[1])) / n[2]
print("COPLANAR RMS", round(rms, 4), "mm  (流水线阈值 0.5)", flush=True)

# 环序：直接用 walk 沿网格边走出的原始闭环顺序（它天然是简单环）。
# 不按极角重排——重排会打乱邻接，且本环存在重复极角，径向层会折叠自交。
q = loop[:, :2]
qc = q.mean(0)
R = q.copy()
RZ = loop[:, 2].copy()
if np.linalg.norm(R[0] - R[-1]) < 1e-6:      # 去掉闭合处的重复端点
    R, RZ = R[:-1], RZ[:-1]
N = len(R)
closed_loop = bool(np.linalg.norm(loop[0] - loop[-1]) < 3.0)
# 星形性检查：相邻点极角差应基本同号
_ang = np.unwrap(np.arctan2(R[:, 1] - qc[1], R[:, 0] - qc[0]))
_da = np.diff(_ang)
star_shape = bool(np.all(_da > -1e-6) or np.all(_da < 1e-6))
print("SORTED RING", N, "closed", closed_loop,
      "star_shape", star_shape, "angle_sign_flips",
      int(np.sum(np.diff(np.sign(_da)) != 0)), flush=True)

# 径向多圈：外扩(平面高度) -> 割线环(真实高度) -> 内收 -> 中心
w_center = float(RZ.mean())
layers = []
for s, mode in ((12.0, "plane"), (4.0, "plane"), (1.6, "plane"),
                (1.0, "seam"), (0.72, "lerp"), (0.42, "lerp"), (0.16, "lerp")):
    xy = qc + s * (R - qc)
    if mode == "plane":
        wz = np.array([plane_z(x, y) for x, y in xy])
    elif mode == "seam":
        wz = RZ.copy()
    else:
        wz = w_center + (RZ - w_center) * (s / 1.0)
    layers.append(np.column_stack([xy, wz]))
center_pt = np.array([[qc[0], qc[1], w_center]])

verts = np.vstack(layers + [center_pt])
ring_off = [i * N for i in range(len(layers))]
center_i = len(verts) - 1
faces = []
for k in range(len(layers) - 1):
    a, b = ring_off[k], ring_off[k + 1]
    for i in range(N):
        j = (i + 1) % N
        faces.append((a + i, a + j, b + j))
        faces.append((a + i, b + j, b + i))
last = ring_off[-1]
for i in range(N):
    faces.append((last + i, last + (i + 1) % N, center_i))
faces = np.asarray(faces, dtype=np.int64)
print("MEMBRANE verts", len(verts), "faces", len(faces), flush=True)

# 挤出成「膜上方」封闭实体：底面=膜，顶面=z=TOP，侧面=最外环柱壁
TOP = float(verts[:, 2].max()) + 260.0
top_xy = verts[ring_off[0]:ring_off[0] + N, :2]
top_ring = np.column_stack([top_xy, np.full(N, TOP)])
top_center = np.array([[qc[0], qc[1], TOP]])
allv = np.vstack([verts, top_ring, top_center])
top_off = len(verts)
top_c_i = len(allv) - 1
outer = ring_off[0]
f2 = []
for i in range(N):
    j = (i + 1) % N
    # 侧壁：底(外环) -> 顶(外环)
    f2.append((outer + i, outer + j, top_off + j))
    f2.append((outer + i, top_off + j, top_off + i))
    # 顶盖：顶环 -> 顶中心
    f2.append((top_off + i, top_c_i, top_off + j))
allf = np.vstack([faces, np.asarray(f2, dtype=np.int64)])

cutter = trimesh.Trimesh(vertices=allv, faces=allf, process=True)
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
print("CUTTER", json.dumps(info, ensure_ascii=False), flush=True)


def write_stl(path, m, name):
    v = np.asarray(m.vertices, dtype=np.float64)
    f = np.asarray(m.faces, dtype=np.int64)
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
    assert len(hdr) == 80
    return os.path.getsize(path)


cutter_path = os.path.join(HERE, "L19_curved_cutter.stl")
csize = write_stl(cutter_path, cutter, "curved_cutter")

seam_payload = dict(
    schema="seam_draw/v2", mode="curved_surface_loop",
    mesh="15-新模型画线分割链路/new_model_lod.npz",
    nf=int(NF), closed=closed_loop,
    surface="z = z0 + k*(x/W)^2（抛物面，非共面）",
    z0=Z0, k=K, w=W,
    coplanar_rms_mm=rms,
    plane_fit=dict(n=[float(x) for x in n], c=[float(x) for x in cent],
                   rms_mm=rms, tilt_deg=float(np.degrees(np.arccos(float(n[2]))))),
    loop_faces=[int(x) for x in fids],
    loop_points=loop.tolist(),
    stats=dict(n_slice_faces=len(segs), n_contour_faces=len(fids),
               n_ring_points=N, n_chains=len(chains)))
json.dump(seam_payload, open(os.path.join(HERE, "demo_seam_curved.json"), "w",
                             encoding="utf-8"), ensure_ascii=False)

rep = dict(surface=seam_payload["surface"], coplanar_rms_mm=rms,
           pipeline_would_reject=bool(rms >= 0.5),
           loop=dict(slice_faces=len(segs), contour_faces=len(fids),
                     ring_points=N, closed=closed_loop),
           membrane=dict(layers=len(layers), verts=int(len(verts)), faces=int(len(faces)),
                         top_z=TOP, center_z=w_center),
           cutter=dict(stl=cutter_path, bytes=csize, **info),
           note="cutter 水密且流形才允许进入 Blender 布尔；否则记为失败，不伪造。")
json.dump(rep, open(os.path.join(HERE, "l19_curved_seam_report.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print("DONE", json.dumps(rep, ensure_ascii=False)[:1200], flush=True)
