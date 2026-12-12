#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 探测：500k 面单一水密壳做 LOD 降面时，拓扑为何崩坏、哪条路线可用。

不修改源 STL。坐标 ×100（归一化口径 -> 毫米口径，与 L9 画线器同尺度），
仅在本脚本内存中做变换。
"""
import json
import os
import time

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = (r"<LOCAL_PATH>\微信\xwechat_files\<WXID>"
       r"\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl")
SCALE = 100.0


def edge_stats(m):
    e = m.edges_unique
    cnt = np.bincount(m.edges_unique_inverse, minlength=len(e))
    return dict(unique_edges=int(len(e)),
                boundary=int((cnt == 1).sum()),
                nonmanifold=int((cnt > 2).sum()),
                valid=int((cnt == 2).sum()))


def face_areas(m):
    tri = np.asarray(m.vertices)[np.asarray(m.faces)]
    a = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0],
                                      tri[:, 2] - tri[:, 0]), axis=1)
    return a


def main():
    t0 = time.time()
    # 关键：STL 是 triangle soup，必须先焊接顶点，否则降面算法看不到面邻接，
    # 会把每个三角形当独立碎片塌缩（L19 第一次踩的坑，见报告）。
    m = trimesh.load(SRC, file_type="stl", process=True)
    m.apply_scale(SCALE)
    assert m.is_watertight and len(m.faces) == 500000, "焊接后应保持 50 万面水密"
    ar = face_areas(m)
    comps = m.split(only_watertight=False)
    base = dict(faces=int(len(m.faces)), vertices=int(len(m.vertices)),
                bounds=m.bounds.round(4).tolist(), extents=m.extents.round(4).tolist(),
                volume=float(m.volume), area=float(m.area),
                watertight=bool(m.is_watertight), winding=bool(m.is_winding_consistent),
                euler=int(m.euler_number), edges=edge_stats(m),
                degenerate_faces=int((ar < 1e-9).sum()),
                area_min=float(ar.min()), area_median=float(np.median(ar)),
                components=len(comps))
    print("ORIG", json.dumps(base, ensure_ascii=False), flush=True)

    rows = []
    for target in (250000, 150000, 90000, 60000):
        t = time.time()
        s = m.simplify_quadric_decimation(face_count=target)
        sa = face_areas(s)
        c = s.split(only_watertight=False)
        row = dict(target=target, faces=int(len(s.faces)), vertices=int(len(s.vertices)),
                   elapsed_s=round(time.time() - t, 2),
                   watertight=bool(s.is_watertight),
                   winding=bool(s.is_winding_consistent),
                   euler=int(s.euler_number), edges=edge_stats(s),
                   degenerate_faces=int((sa < 1e-9).sum()),
                   volume=float(s.volume), volume_ratio=round(float(s.volume / m.volume), 6),
                   area_ratio=round(float(s.area / m.area), 6),
                   components=len(c),
                   biggest_components=sorted([len(x.faces) for x in c], reverse=True)[:5])
        rows.append(row)
        print("DECIMATE", json.dumps(row, ensure_ascii=False), flush=True)

    # 尝试：降面后强制合并顶点 / 去掉退化面，检查能否把拓扑救回来
    repairs = []
    for target in (90000, 60000):
        s = m.simplify_quadric_decimation(face_count=target)
        t = time.time()
        try:
            sa = face_areas(s)
            keep = np.flatnonzero(sa > 1e-9)
            s2 = s.submesh([keep], append=True) if hasattr(s, "submesh") else s.copy()
            s2.merge_vertices()
            c = s2.split(only_watertight=False)
            repairs.append(dict(target=target, kind="trimesh_repair",
                                elapsed_s=round(time.time() - t, 2),
                                removed_faces=int(len(s.faces) - len(keep)),
                                faces=int(len(s2.faces)), components=len(c),
                                volume_ratio=round(float(s2.volume / m.volume), 6),
                                watertight=bool(s2.is_watertight),
                                edges=edge_stats(s2)))
        except Exception as ex:
            repairs.append(dict(target=target, kind="trimesh_repair", error=repr(ex)))
        print("REPAIR", json.dumps(repairs[-1], ensure_ascii=False), flush=True)

    out = dict(source=SRC, scale=SCALE, original=base, quadric_sweep=rows,
               repairs=repairs,
               note="fast_simplification quadric decimation 在本薄壁/多孔模型上的拓扑表现诊断",
               elapsed_s=round(time.time() - t0, 1))
    with open(os.path.join(HERE, "l19_lod_probe.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("DONE", out["elapsed_s"], "s", flush=True)


if __name__ == "__main__":
    main()
