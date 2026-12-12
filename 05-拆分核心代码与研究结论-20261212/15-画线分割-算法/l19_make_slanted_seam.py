#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 B2-前置：在新模型 LOD 网格上生成一条「斜向闭环割线」，
导出与 seam_draw/v2 同格式的 JSON，供后台切割脚本消费。

刻意不用水平切割：平面法向带 X/Y 分量，倾斜约 10°。
平面拟合结果写进 plane_fit，后台用它构造半空间布尔切割体。
"""
import json
import os
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
z = np.load(os.path.join(HERE, "new_model_lod.npz"), allow_pickle=True)
V, F = z["verts"], z["faces"]
NF = len(F)

# 颈部高度附近，法向带 X/Y 倾斜（非水平切割）
C = np.array([0.0, 0.0, 64.0], dtype=np.float64)
N = np.array([0.15, 0.08, 1.0], dtype=np.float64)
N = N / np.linalg.norm(N)
TILT_DEG = float(np.degrees(np.arccos(N[2])))

tri = V[F]
sd = (tri - C) @ N                      # (NF,3) 每个顶点到平面的有符号距离
segs = []
for fi in range(NF):
    s = sd[fi]
    pts = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        if s[a] * s[b] < 0:
            w = s[a] / (s[a] - s[b])
            pts.append(tri[fi, a] + w * (tri[fi, b] - tri[fi, a]))
        elif abs(s[a]) < 1e-7:
            pts.append(tri[fi, a])
    if len(pts) == 2:
        segs.append((fi, pts[0], pts[1]))

# 交点邻接成链（与 gen_seam_draw.py 的 walk 同口径）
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
    return pts, fids


starts = [s for s in adj if len(adj[s]) == 1] or list(adj.keys())[:30]
chains = [walk(s) for s in starts]
pts_chain, fids_chain = max(chains, key=lambda x: len(x[1]))
loop_mid = np.array([(np.asarray(pts_chain[i], float) +
                      np.asarray(pts_chain[i + 1], float)) / 2
                     for i in range(len(fids_chain))], dtype=np.float64)

# 用闭环点重新拟合平面（PCA 最小二乘），后台用这个拟合值，不用我预设的常数
cent = loop_mid.mean(0)
u, sv, vh = np.linalg.svd(loop_mid - cent, full_matrices=False)
n_fit = vh[-1]
if n_fit[2] < 0:
    n_fit = -n_fit
resid = (loop_mid - cent) @ n_fit

payload = dict(
    schema="seam_draw/v2", mode="polyline_segment",
    mesh="15-新模型画线分割链路/new_model_lod.npz",
    nf=int(NF), band_width=1, close_mode=2,
    closed=bool(np.linalg.norm(pts_chain[0] - np.asarray(pts_chain[-1])) < 3.0),
    plane_fit=dict(n=[float(x) for x in n_fit], c=[float(x) for x in cent],
                   rms_mm=float(np.sqrt((resid ** 2).mean())),
                   max_dev_mm=float(np.abs(resid).max()),
                   tilt_deg=float(np.degrees(np.arccos(float(n_fit[2]))))),
    loop_faces=[int(x) for x in fids_chain],
    loop_points=[[float(x) for x in p] for p in loop_mid],
    strokes=[dict(faces=[int(x) for x in fids_chain],
                  pts=[[float(x) for x in p] for p in loop_mid])],
    stats=dict(n_slice_faces=len(segs), n_contour_faces=len(fids_chain),
               n_chains=len(chains)),
    _note=("L19 示例割线：斜向闭环（非水平切割），由平面与 LOD 网格真实求交得到；"
           "后台用 plane_fit 构造半空间布尔切割体。"))
json.dump(payload, open(os.path.join(HERE, "demo_seam_slanted.json"), "w",
                        encoding="utf-8"), ensure_ascii=False)

rep = dict(
    preset_plane=dict(n=N.round(6).tolist(), c=C.tolist(), tilt_deg=TILT_DEG),
    fitted_plane=payload["plane_fit"],
    slice_faces=len(segs), contour_faces=len(fids_chain),
    chains=len(chains), chain_lengths=sorted([len(c[1]) for c in chains], reverse=True)[:8],
    closed=payload["closed"],
    note="拟合平面由闭环点 PCA 得到，后台切割只依赖该拟合值，不依赖预设常数")
json.dump(rep, open(os.path.join(HERE, "l19_seam_report.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(rep, ensure_ascii=False, indent=2), flush=True)
