#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 B2 独立复验：不信任 Blender 输出，用 trimesh 从导出的 STL 重新读回，
逐项检查「1 个水密壳 -> 2 个独立封闭实体」。
"""
import json
import os

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = (r"<LOCAL_PATH>\微信\xwechat_files\<WXID>"
       r"\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl")
SCALE = 100.0


def stats(m):
    e = m.edges_unique
    cnt = np.bincount(m.edges_unique_inverse, minlength=len(e))
    return dict(faces=int(len(m.faces)), vertices=int(len(m.vertices)),
                watertight=bool(m.is_watertight),
                winding=bool(m.is_winding_consistent),
                boundary_edges=int((cnt == 1).sum()),
                nonmanifold_edges=int((cnt > 2).sum()),
                unique_edges=int(len(e)),
                components=len(m.split(only_watertight=False)),
                volume=float(m.volume), area=float(m.area),
                bounds_min=m.bounds[0].round(5).tolist(),
                bounds_max=m.bounds[1].round(5).tolist(),
                euler=int(m.euler_number))


def load_mesh(path):
    m = trimesh.load(path, file_type="stl", process=True)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(
            [g for g in m.geometry.values() if isinstance(g, trimesh.Trimesh)])
    return m


orig = load_mesh(SRC)
orig.apply_scale(SCALE)
A = load_mesh(os.path.join(HERE, "L19_cut_part_A.stl"))
B = load_mesh(os.path.join(HERE, "L19_cut_part_B.stl"))
so, sa, sb = stats(orig), stats(A), stats(B)

vol_sum = sa["volume"] + sb["volume"]
vol_err = abs(vol_sum - so["volume"]) / so["volume"]
area_sum = sa["area"] + sb["area"]

# bbox 并集应还原源壳
lo = np.minimum(np.array(sa["bounds_min"]), np.array(sb["bounds_min"]))
hi = np.maximum(np.array(sa["bounds_max"]), np.array(sb["bounds_max"]))
bbox_dev = float(max(np.abs(lo - orig.bounds[0]).max(),
                     np.abs(hi - orig.bounds[1]).max()))

# 互穿检查：A 表面采样点是否落在 B 实体内部（切面共面，允许极小数值误差）
rng = np.random.default_rng(11)
PA = trimesh.sample.sample_surface(A, 4000)[0]
PB = trimesh.sample.sample_surface(B, 4000)[0]
inside_B = np.concatenate([np.asarray(B.contains(PA[k:k + 200]), dtype=bool)
                           for k in range(0, len(PA), 200)])
inside_A = np.concatenate([np.asarray(A.contains(PB[k:k + 200]), dtype=bool)
                           for k in range(0, len(PB), 200)])

# 切面贴合度：A 的最低点带与 B 的最高点带应在同一平面上
cut = json.load(open(os.path.join(HERE, "l19_cut_report.json"), encoding="utf-8"))
n = np.array(cut["plane_fit"]["n"])
c = np.array(cut["plane_fit"]["c"])
dA = (np.asarray(A.vertices) - c) @ n
dB = (np.asarray(B.vertices) - c) @ n

checks = {
    "源壳是单一水密体": so["watertight"] and so["components"] == 1 and so["boundary_edges"] == 0,
    "A 水密且边界边为 0": sa["watertight"] and sa["boundary_edges"] == 0,
    "B 水密且边界边为 0": sb["watertight"] and sb["boundary_edges"] == 0,
    "A/B 各自单一连通块": sa["components"] == 1 and sb["components"] == 1,
    "A/B 无非流形边": sa["nonmanifold_edges"] == 0 and sb["nonmanifold_edges"] == 0,
    "A/B 绕序一致": sa["winding"] and sb["winding"],
    "体积守恒 < 0.1%": bool(vol_err < 0.001),
    "bbox 并集还原源壳 < 0.01mm": bool(bbox_dev < 0.01),
    "两件互不嵌入 < 1%": bool(inside_B.mean() < 0.01 and inside_A.mean() < 0.01),
    "切面共面": bool(abs(float(dA.min())) < 0.02 and abs(float(dB.max())) < 0.02),
    "切割非水平": bool(abs(cut["plane_fit"]["tilt_deg"]) > 5.0),
}

rep = dict(
    source=stats(orig), part_A=sa, part_B=sb,
    volume_sum=vol_sum, volume_relative_error=vol_err,
    area_sum=area_sum, bbox_union_dev_mm=bbox_dev,
    cut_plane=cut["plane_fit"],
    interpenetration=dict(A_surface_points_in_B=float(inside_B.mean()),
                          B_surface_points_in_A=float(inside_A.mean()),
                          sampled_each=4000),
    plane_sidedness=dict(A_min_signed_mm=float(dA.min()),
                         A_max_signed_mm=float(dA.max()),
                         B_min_signed_mm=float(dB.min()),
                         B_max_signed_mm=float(dB.max())),
    checks=checks, all_ok=all(checks.values()))
json.dump(rep, open(os.path.join(HERE, "l19_verify_cut.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps({k: rep[k] for k in
                  ("volume_sum", "volume_relative_error", "bbox_union_dev_mm",
                   "interpenetration", "plane_sidedness", "checks", "all_ok")},
                 ensure_ascii=False, indent=2), flush=True)
print("STATS A", json.dumps(sa, ensure_ascii=False), flush=True)
print("STATS B", json.dumps(sb, ensure_ascii=False), flush=True)
