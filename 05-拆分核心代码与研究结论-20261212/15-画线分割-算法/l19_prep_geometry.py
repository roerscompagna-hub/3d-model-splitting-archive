#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 几何准备：新 STL -> 毫米口径 500k 高模 + 90k LOD 代理网格。

产出 new_model_lod.npz，字段与 L9 的 _labels.npz 对齐（verts/faces/lab/names），
使 gen_seam_draw.py 的 HTML 模板可以最小改动复用。

注意：STL 是 triangle soup，必须 process=True 先焊接顶点；否则降面会碎成数万块。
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
LOD_FACES = 90000


def edge_stats(m):
    e = m.edges_unique
    cnt = np.bincount(m.edges_unique_inverse, minlength=len(e))
    return dict(unique=int(len(e)), boundary=int((cnt == 1).sum()),
                nonmanifold=int((cnt > 2).sum()), valid=int((cnt == 2).sum()))


def main():
    t0 = time.time()
    hi = trimesh.load(SRC, file_type="stl", process=True)
    hi.apply_scale(SCALE)
    assert hi.is_watertight and len(hi.faces) == 500000

    lod = hi.simplify_quadric_decimation(face_count=LOD_FACES)
    comps = lod.split(only_watertight=False)
    main_comp = max(comps, key=lambda c: len(c.faces))
    dropped = len(lod.faces) - len(main_comp.faces)
    lod = main_comp.copy()
    lod.merge_vertices()

    V = np.asarray(lod.vertices, dtype=np.float64)
    F = np.asarray(lod.faces, dtype=np.int64)
    # 新模型没有语义标签：全部 0，HTML 里用高度渐变着色，不伪装成已分件
    L = np.zeros(len(F), dtype=np.uint8)
    names = np.array(["未分件·单一水密壳"], dtype=object)

    np.savez_compressed(os.path.join(HERE, "new_model_lod.npz"),
                        verts=V, faces=F, lab=L, names=names)
    # 高模面心：供"代理面 -> 高模面"最近邻映射复验
    hv = np.asarray(hi.vertices, dtype=np.float64)
    hf = np.asarray(hi.faces, dtype=np.int64)
    hi_centers = hv[hf].mean(axis=1)
    lod_centers = V[F].mean(axis=1)
    np.savez_compressed(os.path.join(HERE, "l19_centers.npz"),
                        hi_centers=hi_centers, lod_centers=lod_centers)

    # 映射误差：高模每个面心到最近代理面心的距离（毫米口径）
    from scipy.spatial import cKDTree
    tree = cKDTree(lod_centers)
    d, idx = tree.query(hi_centers, k=1, workers=-1)
    rep = dict(
        source=SRC, scale=SCALE, target_lod_faces=LOD_FACES,
        hi=dict(faces=int(len(hf)), vertices=int(len(hv)),
                volume=float(hi.volume), area=float(hi.area),
                watertight=bool(hi.is_watertight),
                bounds=hi.bounds.round(4).tolist(),
                extents=hi.extents.round(4).tolist(), edges=edge_stats(hi),
                euler=int(hi.euler_number)),
        lod=dict(faces=int(len(F)), vertices=int(len(V)),
                 volume=float(lod.volume), area=float(lod.area),
                 watertight=bool(lod.is_watertight),
                 winding=bool(lod.is_winding_consistent),
                 components=len(lod.split(only_watertight=False)),
                 edges=edge_stats(lod), euler=int(lod.euler_number),
                 dropped_isolated_faces=int(dropped),
                 removed_components=len(comps) - 1,
                 volume_ratio=float(lod.volume / hi.volume),
                 area_ratio=float(lod.area / hi.area)),
        mapping=dict(method="high-res face centroid -> nearest LOD face centroid (cKDTree k=1)",
                     hi_faces=int(len(hi_centers)),
                     dist_mean=float(d.mean()), dist_median=float(np.median(d)),
                     dist_p95=float(np.percentile(d, 95)),
                     dist_max=float(d.max()),
                     pct_under_1mm=float((d < 1.0).mean()),
                     pct_under_2mm=float((d < 2.0).mean())),
        elapsed_s=round(time.time() - t0, 2))
    with open(os.path.join(HERE, "l19_geometry_report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=False, indent=2), flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
