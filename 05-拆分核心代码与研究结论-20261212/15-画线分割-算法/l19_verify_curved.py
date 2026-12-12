#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 曲面切割独立复验：封闭性 + 体积守恒 + 切面是否真的弯曲。"""
import json
import os

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = (r"<LOCAL_PATH>\微信\xwechat_files\<WXID>"
       r"\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl")
Z0, K, W = 64.0, 7.0, 31.0
surf_z = lambda x, y: Z0 + K * (x / W) ** 2


def load(p):
    m = trimesh.load(p, file_type="stl", process=True)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(
            [g for g in m.geometry.values() if isinstance(g, trimesh.Trimesh)])
    return m


def stats(m):
    e = m.edges_unique
    cnt = np.bincount(m.edges_unique_inverse, minlength=len(e))
    return dict(faces=int(len(m.faces)), vertices=int(len(m.vertices)),
                watertight=bool(m.is_watertight), winding=bool(m.is_winding_consistent),
                boundary_edges=int((cnt == 1).sum()),
                nonmanifold_edges=int((cnt > 2).sum()),
                components=len(m.split(only_watertight=False)),
                volume=float(m.volume), area=float(m.area),
                bounds_min=m.bounds[0].round(5).tolist(),
                bounds_max=m.bounds[1].round(5).tolist())


orig = load(SRC)
orig.apply_scale(100.0)
A = load(os.path.join(HERE, "L19_curved_part_A.stl"))
B = load(os.path.join(HERE, "L19_curved_part_B.stl"))
so, sa, sb = stats(orig), stats(A), stats(B)
vsum = sa["volume"] + sb["volume"]
verr = abs(vsum - so["volume"]) / so["volume"]
lo = np.minimum(np.array(sa["bounds_min"]), np.array(sb["bounds_min"]))
hi = np.maximum(np.array(sa["bounds_max"]), np.array(sb["bounds_max"]))
bbox_dev = float(max(np.abs(lo - orig.bounds[0]).max(), np.abs(hi - orig.bounds[1]).max()))

rng = np.random.default_rng(23)
PA = trimesh.sample.sample_surface(A, 3000)[0]
PB = trimesh.sample.sample_surface(B, 3000)[0]
inB = np.concatenate([np.asarray(B.contains(PA[k:k + 200]), bool)
                      for k in range(0, len(PA), 200)]).mean()
inA = np.concatenate([np.asarray(A.contains(PB[k:k + 200]), bool)
                      for k in range(0, len(PB), 200)]).mean()

# 关键证据：落在切割曲面 g=z-surf_z(x,y)≈0 上的顶点，其 z 是否随 x 变化
caps = {}
for tag, m in (("A", A), ("B", B)):
    v = np.asarray(m.vertices)
    g = v[:, 2] - surf_z(v[:, 0], v[:, 1])
    cap = v[np.abs(g) < 0.05]
    xz = cap[:, (0, 2)]
    # 分箱统计：不同 x 区间的切面平均高度
    bins = np.linspace(-31, 31, 9)
    prof = []
    for i in range(len(bins) - 1):
        s = (xz[:, 0] >= bins[i]) & (xz[:, 0] < bins[i + 1])
        if s.sum() > 3:
            prof.append(dict(x_mid=round(float((bins[i] + bins[i + 1]) / 2), 1),
                             n=int(s.sum()),
                             z_mean=round(float(xz[s, 1].mean()), 3)))
    caps[tag] = dict(cap_vertices=int(len(cap)),
                     z_min=round(float(cap[:, 2].min()), 3) if len(cap) else None,
                     z_max=round(float(cap[:, 2].max()), 3) if len(cap) else None,
                     z_span=round(float(cap[:, 2].max() - cap[:, 2].min()), 3)
                     if len(cap) else None,
                     abs_g_median=round(float(np.median(np.abs(g[np.abs(g) < 0.05]))), 5)
                     if len(cap) else None,
                     profile=prof)

checks = {
    "源壳单一水密": so["watertight"] and so["components"] == 1,
    "A 水密零边界": sa["watertight"] and sa["boundary_edges"] == 0,
    "B 水密零边界": sb["watertight"] and sb["boundary_edges"] == 0,
    "A/B 各单一连通块": sa["components"] == 1 and sb["components"] == 1,
    "A/B 无非流形": sa["nonmanifold_edges"] == 0 and sb["nonmanifold_edges"] == 0,
    "体积守恒 < 0.1%": bool(verr < 0.001),
    "bbox 还原 < 0.01mm": bool(bbox_dev < 0.01),
    "互不嵌入 < 1%": bool(inB < 0.01 and inA < 0.01),
    "切面顶点贴合抛物面": bool(caps["A"]["cap_vertices"] > 100 and
                        caps["B"]["cap_vertices"] > 100),
    "切面确实弯曲（z 跨度 > 3mm）": bool((caps["A"]["z_span"] or 0) > 3 and
                              (caps["B"]["z_span"] or 0) > 3),
}

rep = dict(source=so, part_A=sa, part_B=sb,
           volume_sum=vsum, volume_relative_error=verr,
           bbox_union_dev_mm=bbox_dev,
           interpenetration=dict(A_in_B=float(inB), B_in_A=float(inA)),
           curved_cap=caps, checks=checks, all_ok=all(checks.values()),
           note="曲面切割若成功，切面 z 应随 x 呈二次变化；平面切割的切面共面。")
json.dump(rep, open(os.path.join(HERE, "l19_verify_curved.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(dict(volume_sum=vsum, volume_relative_error=verr,
                      bbox_dev=bbox_dev, interpenetration=dict(A_in_B=inB, B_in_A=inA),
                      A_cap=caps["A"], B_cap=caps["B"],
                      checks=checks, all_ok=rep["all_ok"]),
                 ensure_ascii=False, indent=2)[:5000], flush=True)
