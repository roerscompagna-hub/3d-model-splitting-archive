"""L18 · 新模型与 L9 画线器所绑网格（04 目录 14 件语义版）的几何关系

目的：判断新 STL 是不是 04 那个「宇航员 14 件」模型的合并/整体版，
从而决定 L9 画线链路的几何与语义命名能否复用。
"""
import json
import os
import numpy as np
import trimesh
from scipy.spatial import cKDTree

HERE = r"<LOCAL_PATH>"
LAB = r"<LOCAL_PATH>"
NEW = r"<LOCAL_PATH><WXID>\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl"


def sample(V, F, total=20000, seed=7):
    rng = np.random.default_rng(seed)
    t = V[F]
    a = 0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    take = rng.choice(len(t), size=total, replace=False, p=a / a.sum())
    tri = t[take]
    u, v = rng.random(total), rng.random(total)
    sq = np.sqrt(u)
    return ((1 - sq)[:, None] * tri[:, 0] + (sq * (1 - v))[:, None] * tri[:, 1]
            + (sq * v)[:, None] * tri[:, 2])


def chamfer(A, B):
    tA, tB = cKDTree(A), cKDTree(B)
    return float((tA.query(B)[0].mean() + tB.query(A)[0].mean()) / 2)


z = np.load(LAB, allow_pickle=True)
V4, F4 = z["verts"], z["faces"]
names = [str(x) for x in z["names"]]
m = trimesh.load(NEW, file_type="stl", process=True)
VN, FN = np.asarray(m.vertices), np.asarray(m.faces)

# 单位陷阱：04 网格是毫米口径（Z≈100），新模型是归一化口径（Z≈1）。
# 先按各自 Z 高度把尺度对齐，再把质心都移到原点，否则 Chamfer 量到的全是尺度差。
ext4 = np.ptp(V4, axis=0)
extN = np.asarray(m.extents)
scale = float(extN[2] / ext4[2])
V4_aligned = (V4 - V4.mean(0)) * scale
VN_aligned = VN - VN.mean(0)

p4, pn = sample(V4_aligned, F4), sample(VN_aligned, FN)
p4b, pnb = sample(V4_aligned, F4, seed=19), sample(VN_aligned, FN, seed=19)
self4, selfn = chamfer(p4, p4b), chamfer(pn, pnb)
raw = chamfer(p4, pn)
aligned = chamfer(p4 - p4.mean(0), pn - pn.mean(0))
baseline = max(self4, selfn)

old_sim = json.load(open(os.path.join(HERE, "l18_shape_similarity.json"), encoding="utf-8"))
res = dict(
    l9_grid=dict(npz=LAB, verts=int(len(V4)), faces=int(len(F4)),
                 semantic_parts=len(names), part_names=names,
                 extents=np.ptp(V4, axis=0).round(6).tolist()),
    new_model=dict(verts=int(len(VN)), faces=int(len(FN)),
                   extents=np.asarray(m.extents).round(6).tolist()),
    unit_note=("04 网格为毫米口径 Z=100.0131，新模型为归一化口径 Z=1.011833；"
               "先按 Z 高度缩放再质心对齐，否则 Chamfer 量到的是尺度差而非形状差"),
    scale_applied_to_l9=scale,
    chamfer=dict(normalized_and_centered=raw, centroid_aligned=aligned,
                 self_l9=self4, self_new=selfn, baseline=baseline,
                 normalized_over_baseline=raw / baseline,
                 raw_over_baseline=raw / baseline),
    comparison_with_old_23=dict(
        old23_centroid_aligned=old_sim["centroid_aligned"]["symmetric_mean"],
        new_vs_l9_normalized=raw,
        l9_is_closer=bool(raw < old_sim["centroid_aligned"]["symmetric_mean"])),
    verdict=("新模型与 L9 网格形状接近，可复用语义命名 / 割线设计"
             if raw < baseline * 3 else
             "新模型与 L9 网格形状不同，L9 链路需整体换几何"),
)
json.dump(res, open(os.path.join(HERE, "l18_relation_to_L9.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print(json.dumps(res, ensure_ascii=False, indent=2))
