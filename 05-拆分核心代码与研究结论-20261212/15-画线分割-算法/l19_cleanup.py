#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 流水线显式一环：剔除布尔切割产生的「贴切面薄碎片」。

判据（四条同时满足才删，避免误删真实小零件）：
  faces < 主块面数 0.5%  AND  volume < 总体积 0.01%
  AND |质心到切割平面有符号距离| < 1 mm
  AND 沿平面法向的厚度 < 1.5 mm
被剔除块逐项记录；改写同名 STL；verify 读清理后的文件。
重复执行是幂等的（无碎片时 removed=0）。
"""
import json
import os
import struct

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))


def load(p):
    m = trimesh.load(p, file_type="stl", process=True)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(
            [g for g in m.geometry.values() if isinstance(g, trimesh.Trimesh)])
    return m


def write_stl(path, m, name):
    v = np.asarray(m.vertices, dtype=np.float64)
    f = np.asarray(m.faces, dtype=np.int64)
    tri = v[f].astype(np.float32)
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    ln[ln == 0] = 1.0
    nrm /= ln[:, None]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec = np.zeros(len(f), dtype=dt)
    rec["n"], rec["v"] = nrm, tri
    header = (name.encode("ascii", "replace") + b" " * 80)[:80]
    with open(path, "wb") as fh:
        fh.write(header)
        fh.write(struct.pack("<I", len(f)))
        fh.write(rec.tobytes())
    return len(f), os.path.getsize(path)


cut = json.load(open(os.path.join(HERE, "l19_cut_report.json"), encoding="utf-8"))
n = np.array(cut["plane_fit"]["n"], dtype=np.float64)
c = np.array(cut["plane_fit"]["c"], dtype=np.float64)
orig = load((r"<LOCAL_PATH>\微信\xwechat_files\<WXID>"
             r"\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl"))
orig.apply_scale(100.0)
TOTAL_VOL = float(orig.volume)

report = dict(plane=cut["plane_fit"], total_source_volume=TOTAL_VOL,
              criteria=dict(face_share_max=0.005, volume_share_max=0.0001,
                            centroid_plane_dist_mm_max=1.0,
                            thickness_along_n_mm_max=1.5),
              parts={})
for tag in ("A", "B"):
    p = os.path.join(HERE, f"L19_cut_part_{tag}.stl")
    m = load(p)
    comps = sorted(m.split(only_watertight=False),
                   key=lambda x: len(x.faces), reverse=True)
    main_faces = len(comps[0].faces)
    keep, removed = [], []
    for i, cm in enumerate(comps):
        cen = np.asarray(cm.centroid)
        dist = float((cen - c) @ n)
        proj = (np.asarray(cm.vertices) - c) @ n
        thick = float(proj.max() - proj.min())
        vshare = float(cm.volume) / TOTAL_VOL
        fshare = len(cm.faces) / main_faces
        scrap = bool(i > 0 and fshare < 0.005 and vshare < 0.0001
                     and abs(dist) < 1.0 and thick < 1.5)
        row = dict(rank=i, faces=int(len(cm.faces)), volume=float(cm.volume),
                   face_share=fshare, volume_share=vshare,
                   centroid_plane_dist_mm=dist, thickness_along_n_mm=thick,
                   watertight=bool(cm.is_watertight), removed=scrap)
        (removed if scrap else keep).append((cm, row))
        (report.setdefault("details", {}).setdefault(tag, [])).append(row)

    if removed:
        kept = trimesh.util.concatenate([cm for cm, _ in keep])
        nf, nb = write_stl(p, kept, tag)
        report["parts"][tag] = dict(before_faces=int(len(m.faces)),
                                   before_components=len(comps),
                                   after_faces=nf, after_bytes=nb,
                                   removed_blocks=len(removed),
                                   removed_faces=sum(r["faces"] for _, r in removed),
                                   removed_volume=sum(r["volume"] for _, r in removed),
                                   action="rewritten")
    else:
        report["parts"][tag] = dict(before_faces=int(len(m.faces)),
                                   before_components=len(comps),
                                   after_faces=int(len(m.faces)),
                                   removed_blocks=0, removed_volume=0.0,
                                   action="unchanged_already_clean")
    print(tag, json.dumps(report["parts"][tag], ensure_ascii=False), flush=True)

json.dump(report, open(os.path.join(HERE, "l19_cleanup_report.json"), "w",
                       encoding="utf-8"), ensure_ascii=False, indent=2)
print("DONE", flush=True)
