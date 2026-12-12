"""诊断：23 件里的镜像对称件、重复几何、以及黄色/绿色件之间的穿模。

不猜测、不构造反例：全部数字来自 parts/part_XX.stl 的真实三角面。
判据：
  - 重复几何：两件出现逐坐标相同的三角形（或沿对称平面镜像后相同）
  - 镜像对称：镜像后的双向 Chamfer 距离 / bbox 对角 足够小
  - 穿模：一件表面采样点落在另一件闭合网格内部，且穿透深度 > 装配间隙量级
"""
import itertools
import json
import os

import numpy as np
import trimesh
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
Q = 1e-5                     # 三角键量化步长
N_SURF = 4000                # 每件表面采样点
SEED = 20261108

parts = []
for i in range(23):
    m = trimesh.load(os.path.join(HERE, "parts", f"part_{i:02d}.stl"), process=False)
    parts.append(m)
print("loaded", len(parts), "total faces", sum(len(m.faces) for m in parts), flush=True)

manifest = json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))
info = {p["rank"]: p for p in manifest["parts"]}

# ---------- 基础指纹 ----------
fp = []
for i, m in enumerate(parts):
    fp.append(dict(
        i=i, faces=len(m.faces), verts=len(m.vertices),
        volume=float(m.volume), area=float(m.area),
        size=np.asarray(m.extents).tolist(),
        centroid=np.asarray(m.centroid).tolist(),
        diag=float(np.linalg.norm(m.extents)),
        watertight=bool(m.is_watertight),
        rgb=info[i]["rgb"], bone=info[i]["bone"],
    ))
    pts = trimesh.sample.sample_surface(m, N_SURF)[0]
    fp[-1]["surf"] = pts

# ---------- 三角键（检测字面重复几何） ----------
def tri_key_set(m, mirror_center=None):
    v = np.asarray(m.vertices, dtype=np.float64).copy()
    if mirror_center is not None:
        v[:, 0] = 2.0 * mirror_center - v[:, 0]
    t = v[np.asarray(m.faces)]
    k = np.rint(t / Q).astype(np.int64)
    key = k[:, :, 0] * 1000000000000 + k[:, :, 1] * 1000000 + k[:, :, 2]
    idx = np.argsort(key, axis=1)
    ks = np.take_along_axis(k, idx[:, :, None], axis=1).reshape(-1, 9)
    u = np.unique(np.ascontiguousarray(ks), axis=0)
    raw = np.ascontiguousarray(u).view(np.dtype("S72")).ravel()
    return set(raw.tolist())

keys = [tri_key_set(m) for m in parts]
print("tri keys built", flush=True)

# ---------- 成对筛选：面数 / 体积接近 ----------
cands = []
for i, j in itertools.combinations(range(23), 2):
    a, b = fp[i], fp[j]
    fd = abs(a["faces"] - b["faces"]) / max(a["faces"], b["faces"])
    vd = abs(a["volume"] - b["volume"]) / max(a["volume"], b["volume"])
    if fd < 0.08 and vd < 0.12:
        cands.append((i, j, fd, vd))
print("shape-similar candidate pairs", len(cands), [(i, j) for i, j, _, _ in cands], flush=True)

# ---------- 镜像 Chamfer + 镜像后重复三角 ----------
def chamfer(P, Qp, tree):
    d, _ = tree.query(P, k=1)
    return float(np.mean(d)), float(np.median(d)), float(np.percentile(d, 95))

sym = []
for i, j, fd, vd in cands:
    ci, cj = fp[i]["centroid"][0], fp[j]["centroid"][0]
    c = 0.5 * (ci + cj)
    Pi = fp[i]["surf"].copy()
    Pi[:, 0] = 2.0 * c - Pi[:, 0]
    Pj = fp[j]["surf"]
    t_j = cKDTree(Pj)
    t_i_mirror = cKDTree(Pi)
    d1 = chamfer(Pi, Pj, t_j)
    d2 = chamfer(Pj, Pi, t_i_mirror)
    scale = 0.5 * (fp[i]["diag"] + fp[j]["diag"])
    score = 0.5 * (d1[0] + d2[0]) / scale
    mirror_keys = tri_key_set(parts[i], mirror_center=c)
    dup = len(mirror_keys & keys[j])
    dup_direct = len(keys[i] & keys[j])
    sym.append(dict(i=i, j=j, plane_x=c, face_diff=fd, vol_diff=vd,
                    chamfer_mean=d1[0], chamfer_median=d1[1], chamfer_p95=d1[2],
                    chamfer_rev_mean=d2[0], sym_score=score,
                    mirror_shared_tris=dup, direct_shared_tris=dup_direct,
                    mirror_shared_frac=dup / min(len(mirror_keys), len(keys[j]))))

sym.sort(key=lambda r: r["sym_score"])
print("\n=== TOP 12 mirror-symmetry candidates ===")
for r in sym[:12]:
    print(f"  {r['i']:02d}-{r['j']:02d} plane_x={r['plane_x']:+.4f} "
          f"score={r['sym_score']:.4f} chamfer={r['chamfer_mean']:.5f}/{r['chamfer_rev_mean']:.5f} "
          f"mirror_shared={r['mirror_shared_tris']} ({r['mirror_shared_frac']*100:.1f}%) "
          f"direct_shared={r['direct_shared_tris']} face_diff={r['face_diff']:.3f}")

# ---------- 任意两件的直接重复三角形 ----------
anydup = []
for i, j in itertools.combinations(range(23), 2):
    n = len(keys[i] & keys[j])
    if n:
        anydup.append((i, j, n))
print("\n=== direct identical triangles (any pair) ===",
      anydup[:20], "count", len(anydup), flush=True)

# ---------- 绑定姿态下的穿模（AABB 粗筛 -> 内部点精判） ----------
boxes = [np.array([parts[k].bounds[0], parts[k].bounds[1]]) for k in range(23)]
overlap_pairs = []
for i, j in itertools.combinations(range(23), 2):
    lo = np.maximum(boxes[i][0], boxes[j][0])
    hi = np.minimum(boxes[i][1], boxes[j][1])
    ov = hi - lo
    if np.all(ov > 0):
        overlap_pairs.append((i, j, float(np.prod(ov))))
print("\nAABB-overlapping pairs", len(overlap_pairs), flush=True)

clash = []
for n, (i, j, ov) in enumerate(overlap_pairs):
    if n % 10 == 0:
        print("  clash progress", n, "/", len(overlap_pairs), flush=True)
    pi = fp[i]["surf"]
    pj = fp[j]["surf"]
    # 只在对方 AABB 内做昂贵的内含判定，绝大多数点可直接排除
    mi = np.all((pi >= boxes[j][0]) & (pi <= boxes[j][1]), axis=1)
    mj = np.all((pj >= boxes[i][0]) & (pj <= boxes[i][1]), axis=1)
    si, sj = pi[mi], pj[mj]
    in_i = int(np.count_nonzero(parts[j].contains(si))) if len(si) else 0
    in_j = int(np.count_nonzero(parts[i].contains(sj))) if len(sj) else 0
    clash.append(dict(i=i, j=j, aabb_overlap_vol=ov,
                      pts_i_in_j=in_i, pts_j_in_i=in_j,
                      aabb_pts_i=int(mi.sum()), aabb_pts_j=int(mj.sum()),
                      frac_i_in_j=in_i / N_SURF, frac_j_in_i=in_j / N_SURF,
                      nearest_i_to_j=None, nearest_j_to_i=None,
                      mean_i_to_j=None,
                      rgb_i=fp[i]["rgb"], rgb_j=fp[j]["rgb"]))

# 精确最近表面距离只算「有穿插」或「AABB 重叠明显」的对，控制耗时
focus = [r for r in clash if r["pts_i_in_j"] + r["pts_j_in_i"] > 0]
focus += [r for r in clash if r not in focus and r["aabb_overlap_vol"] > 1e-5][:12]
for r in focus:
    i, j = r["i"], r["j"]
    pi, pj = fp[i]["surf"][:800], fp[j]["surf"][:800]
    _, d_ij, _ = trimesh.proximity.closest_point(parts[j], pi[:400])
    _, d_ji, _ = trimesh.proximity.closest_point(parts[i], pj[:400])
    inside_ij = parts[j].contains(pi[:400])
    r["nearest_i_to_j"] = float(np.min(d_ij))
    r["nearest_j_to_i"] = float(np.min(d_ji))
    r["mean_i_to_j"] = float(np.mean(d_ij))
    r["max_i_in_j_depth"] = float(np.max(d_ij[inside_ij])) if np.any(inside_ij) else 0.0

clash.sort(key=lambda r: -(r["pts_i_in_j"] + r["pts_j_in_i"]))
print("\n=== TOP 15 clash pairs (bind pose) ===")
for r in clash[:15]:
    nd = r["nearest_i_to_j"]
    nds = f"{nd:.6f}" if nd is not None else "n/a"
    print(f"  {r['i']:02d}-{r['j']:02d} inside={r['pts_i_in_j']}/{r['pts_j_in_i']} "
          f"frac={r['frac_i_in_j']:.3f}/{r['frac_j_in_i']:.3f} "
          f"nearest={nds} aabb_ov={r['aabb_overlap_vol']:.3e} "
          f"rgb={r['rgb_i']}/{r['rgb_j']}")

out = dict(fingerprints=[{k: v for k, v in f.items() if k != "surf"} for f in fp],
           shape_candidates=[dict(i=i, j=j, face_diff=fd, vol_diff=vd) for i, j, fd, vd in cands],
           symmetry=sym, direct_duplicate_triangles=anydup,
           aabb_overlap=[dict(i=i, j=j, vol=v) for i, j, v in overlap_pairs],
           clash=clash,
           params=dict(quant=Q, surf_samples=N_SURF, seed=SEED))
with open(os.path.join(HERE, "clash_diagnosis.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("\nWROTE clash_diagnosis.json", flush=True)
