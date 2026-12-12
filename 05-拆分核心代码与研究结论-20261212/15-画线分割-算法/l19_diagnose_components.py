#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 诊断：B 件的 2 个连通块到底是什么。是真几何还是布尔噪声？"""
import json
import os

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))


def load(p):
    m = trimesh.load(p, file_type="stl", process=True)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(
            [g for g in m.geometry.values() if isinstance(g, trimesh.Trimesh)])
    return m


out = {}
for tag in ("A", "B"):
    m = load(os.path.join(HERE, f"L19_cut_part_{tag}.stl"))
    comps = sorted(m.split(only_watertight=False), key=lambda c: len(c.faces), reverse=True)
    rows = []
    for i, c in enumerate(comps):
        rows.append(dict(rank=i, faces=int(len(c.faces)), vertices=int(len(c.vertices)),
                         volume=float(c.volume), area=float(c.area),
                         watertight=bool(c.is_watertight),
                         bounds_min=c.bounds[0].round(4).tolist(),
                         bounds_max=c.bounds[1].round(4).tolist(),
                         extents=c.extents.round(4).tolist(),
                         centroid=c.centroid.round(4).tolist(),
                         euler=int(c.euler_number)))
    out[tag] = dict(total_faces=int(len(m.faces)), total_volume=float(m.volume),
                    n_components=len(comps), components=rows)

# 与斜切平面关系：B 的小块中心在平面哪一侧
cut = json.load(open(os.path.join(HERE, "l19_cut_report.json"), encoding="utf-8"))
n = np.array(cut["plane_fit"]["n"])
c = np.array(cut["plane_fit"]["c"])
for row in out["B"]["components"]:
    row["signed_dist_to_cut_plane"] = round(float((np.array(row["centroid"]) - c) @ n), 4)
for row in out["A"]["components"]:
    row["signed_dist_to_cut_plane"] = round(float((np.array(row["centroid"]) - c) @ n), 4)

small = out["B"]["components"][1]
out["verdict"] = dict(
    small_face_share=small["faces"] / out["B"]["total_faces"],
    small_volume_share=small["volume"] / out["B"]["total_volume"],
    is_degenerate_noise=bool(small["faces"] < 100 or small["volume"] < 1.0),
    note=("小块体积/面数占比极小 -> 布尔残留碎片，可剔除"
          if (small["faces"] < 100 or small["volume"] < 1.0)
          else "小块是有体积的实体 -> 斜切真实切出 3 个物理块，判据应改为『每块水密』而非『每件 1 块』"))
json.dump(out, open(os.path.join(HERE, "l19_component_diagnosis.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=2), flush=True)
