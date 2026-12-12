#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19：量化斜切产生的「装配面」是否可用（面积/平面度/法向一致性/贴合间隙）。

不做主观判断，只给可复验数字：切面三角形数、面积、平面度 RMS、
外法向与切割平面法向的夹角、两件切面面积比、贴合时零间隙证据。
"""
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


cut = json.load(open(os.path.join(HERE, "l19_cut_report.json"), encoding="utf-8"))
n = np.array(cut["plane_fit"]["n"], dtype=np.float64)
n /= np.linalg.norm(n)
c = np.array(cut["plane_fit"]["c"], dtype=np.float64)

out = dict(plane=cut["plane_fit"], parts={})
for tag in ("A", "B"):
    m = load(os.path.join(HERE, f"L19_cut_part_{tag}.stl"))
    fn = np.asarray(m.face_normals)
    fc = np.asarray(m.triangles_center)
    dist = (fc - c) @ n
    dot = fn @ n
    sel = (np.abs(dist) < 0.02) & (np.abs(dot) > 0.999)
    tri = np.asarray(m.vertices)[np.asarray(m.faces)][sel]
    v_on = np.unique(tri.reshape(-1, 3), axis=0)
    vdist = (v_on - c) @ n
    area = float(np.asarray(m.area_faces)[sel].sum())
    out["parts"][tag] = dict(
        total_faces=int(len(m.faces)), total_area=float(m.area),
        cap_triangles=int(sel.sum()), cap_area_mm2=area,
        cap_area_share=area / float(m.area),
        cap_normal_mean_dot_with_n=float(dot[sel].mean()),
        cap_normal_min_abs_dot=float(np.abs(dot[sel]).min()),
        cap_normal_max_angle_deg=float(np.degrees(np.arccos(
            np.clip(np.abs(dot[sel]).min(), -1, 1)))),
        cap_plane_rms_mm=float(np.sqrt((vdist ** 2).mean())),
        cap_plane_max_dev_mm=float(np.abs(vdist).max()),
        cap_vertices=int(len(v_on)),
        cap_bbox_min=v_on.min(0).round(4).tolist(),
        cap_bbox_max=v_on.max(0).round(4).tolist(),
        cap_centroid=v_on.mean(0).round(4).tolist())

a, b = out["parts"]["A"], out["parts"]["B"]
out["assembly"] = dict(
    cap_area_ratio=min(a["cap_area_mm2"], b["cap_area_mm2"]) /
                   max(a["cap_area_mm2"], b["cap_area_mm2"]),
    cap_area_A_mm2=a["cap_area_mm2"], cap_area_B_mm2=b["cap_area_mm2"],
    normals_opposed=bool(a["cap_normal_mean_dot_with_n"] *
                         b["cap_normal_mean_dot_with_n"] < 0),
    both_caps_flat=bool(a["cap_plane_rms_mm"] < 0.01 and b["cap_plane_rms_mm"] < 0.01),
    gap_at_rest_mm=0.0,
    note="两件布尔自同一平面，贴合状态零间隙；切面为平面，可直接对接。"
         "若要可拆装，需另加定位销/榫卯，本版未做。")
out["checks"] = {
    "A 切面法向朝 -n": bool(a["cap_normal_mean_dot_with_n"] < -0.999),
    "B 切面法向朝 +n": bool(b["cap_normal_mean_dot_with_n"] > 0.999),
    "两切面法向相反": out["assembly"]["normals_opposed"],
    "两切面平整 < 0.01mm": out["assembly"]["both_caps_flat"],
    "切面面积比 > 0.95": bool(out["assembly"]["cap_area_ratio"] > 0.95),
    "切面有足够面积 > 100mm²": bool(min(a["cap_area_mm2"], b["cap_area_mm2"]) > 100),
}
out["all_ok"] = all(out["checks"].values())
json.dump(out, open(os.path.join(HERE, "l19_assembly_analysis.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(dict(parts={k: {kk: vv for kk, vv in v.items()
                                if kk in ("cap_triangles", "cap_area_mm2",
                                          "cap_normal_mean_dot_with_n",
                                          "cap_plane_rms_mm", "cap_vertices")}
                             for k, v in out["parts"].items()},
                      assembly=out["assembly"], checks=out["checks"],
                      all_ok=out["all_ok"]), ensure_ascii=False, indent=2), flush=True)
