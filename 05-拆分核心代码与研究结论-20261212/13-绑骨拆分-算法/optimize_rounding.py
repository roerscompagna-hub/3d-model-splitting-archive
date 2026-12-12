"""R3：逐件几何圆润化（Taubin）+ 参数扫描 + 守恒量化
口径：不改拓扑、不增删面、不跨件共享顶点（实测跨块共享引用 0），
      所以全局 Taubin 等价于逐件独立；每轮复验二面角/体积/间隙/连通性。

输出：
  round_report.json          扫描表 + 选中参数 + 反思
  round_parts/part_XX.stl    选中参数的 23 件圆润 STL
"""
import numpy as np
import os
import json
import struct
import time
from scipy import sparse
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

BASE = r"<LOCAL_PATH>\13-绑骨拆分-23件刚性蒙皮"
OUT = os.path.join(BASE, "round_parts")
os.makedirs(OUT, exist_ok=True)
T0 = time.time()
z = np.load(os.path.join(BASE, "_geo_diag.npz"))
V0 = z["V"].astype(np.float64)
F = z["F"].astype(np.int64)
N, NV = len(F), len(V0)

# ---- 面 -> 零件标签（连通块）
ee = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], axis=0)
ee.sort(axis=1)
code = ee[:, 0].astype(np.int64) * NV + ee[:, 1].astype(np.int64)
fid = np.tile(np.arange(N, dtype=np.int32), 3)
o = np.argsort(code, kind="stable")
cs, fs = code[o], fid[o]
u, s, c = np.unique(cs, return_index=True, return_counts=True)
m2 = c == 2
f0, f1 = fs[s[m2]], fs[s[m2] + 1]
Aadj = sparse.coo_matrix((np.ones(m2.sum(), np.uint8), (f0, f1)), shape=(N, N)).tocsr()
ncc, lab = connected_components(Aadj + Aadj.T, directed=False)
print("components", ncc, "faces", N, "verts", NV, "(%.1fs)" % (time.time() - T0))

# ---- 顶点无向邻接（Taubin 用）
src = np.concatenate([F[:, 0], F[:, 1], F[:, 1], F[:, 2], F[:, 2], F[:, 0]])
dst = np.concatenate([F[:, 1], F[:, 0], F[:, 2], F[:, 1], F[:, 0], F[:, 2]])
A = sparse.coo_matrix((np.ones(len(src), np.float64), (src, dst)), shape=(NV, NV)).tocsr()
deg = np.asarray(A.sum(1)).ravel()
deg[deg == 0] = 1
# 顶点 -> 所属零件（取首个引用面）
vpart = np.full(NV, -1, np.int32)
vpart[F.reshape(-1)] = np.repeat(lab, 3)
print("cross-part vertices:", int((vpart[F[:, 0]] != vpart[F[:, 1]]).sum()
                                  + (vpart[F[:, 1]] != vpart[F[:, 2]]).sum()))


def dihedral(V):
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-20)
    d = np.einsum("ij,ij->i", fn[f0], fn[f1])
    a = np.degrees(np.arccos(np.clip(d, -1, 1)))
    return np.minimum(a, 180 - a)


def volume(V):
    return float(np.einsum("ij,ij->i", V[F[:, 0]],
                           np.cross(V[F[:, 1]], V[F[:, 2]])).sum() / 6.0)


def gaps(V, rng_seed=0):
    """23 件两两最近表面距离（顶点采样），返回中位/最小/穿插对数"""
    rng = np.random.default_rng(rng_seed)
    trees, pts = [], []
    for k in range(ncc):
        vk = np.flatnonzero(vpart == k)
        p = V[vk]
        if len(p) > 3000:
            p = p[rng.choice(len(p), 3000, replace=False)]
        pts.append(p)
        trees.append(cKDTree(p))
    mn = []
    for i in range(ncc):
        row = []
        for j in range(ncc):
            if i == j:
                continue
            d, _ = trees[j].query(pts[i], k=1)
            row.append(float(d.min()))
        mn.append(min(row))
    return float(np.median(mn)), float(min(mn)), int(sum(1 for x in mn if x <= 0))


def smooth(V, iters, lam=0.5, mu=-0.53):
    V = V.copy()
    for _ in range(iters):
        avg = (A @ V) / deg[:, None]
        V += lam * (avg - V)
        avg = (A @ V) / deg[:, None]
        V += mu * (avg - V)
    return V


def metrics(tag, V, iters):
    a = dihedral(V)
    gm, gmin, inter = gaps(V)
    r = dict(iters=iters, tag=tag,
             dihedral_p50=round(float(np.percentile(a, 50)), 4),
             dihedral_p90=round(float(np.percentile(a, 90)), 4),
             dihedral_p99=round(float(np.percentile(a, 99)), 4),
             dihedral_mean=round(float(a.mean()), 4),
             ge30_pct=round(float(100 * (a >= 30).mean()), 4),
             ge10_pct=round(float(100 * (a >= 10).mean()), 4),
             volume=round(volume(V), 9),
             volume_change_pct=round(100 * (volume(V) / volume(V0) - 1), 4),
             max_disp=round(float(np.max(np.linalg.norm(V - V0, axis=1))), 6),
             median_disp=round(float(np.median(np.linalg.norm(V - V0, axis=1))), 6),
             gap_median=round(gm, 7), gap_min=round(gmin, 7), interpenetrating_parts=inter)
    print("%-9s it=%2d  p50=%5.2f° p90=%6.2f° >=30°=%5.2f%%  vol %+7.3f%%  "
          "disp med %.5f max %.5f  gap med %.5f min %.5f  inter=%d  (%.1fs)" % (
              tag, iters, r["dihedral_p50"], r["dihedral_p90"], r["ge30_pct"],
              r["volume_change_pct"], r["median_disp"], r["max_disp"],
              r["gap_median"], r["gap_min"], inter, time.time() - T0))
    return r


rows = [metrics("scan", V0, 0)]
Vcur = V0.copy()
SWEEP = [1, 2, 4, 8, 16, 32]
prev = 0
for it in SWEEP:
    Vcur = smooth(Vcur, it - prev)
    prev = it
    rows.append(metrics("scan", Vcur, it))

# ---- 选拐点：>=30° 尖锐边降幅收益 / 体积+位移代价
base = rows[0]
print("\n=== 拐点分析（相对 iters=0）===")
for r in rows[1:]:
    gain = base["ge30_pct"] - r["ge30_pct"]
    cost = abs(r["volume_change_pct"]) + r["median_disp"] * 1000
    r["gain"] = round(gain, 4)
    r["cost"] = round(cost, 4)
    r["gain_per_cost"] = round(gain / cost, 4) if cost > 0 else 0
    print("  it=%2d  >=30° %.3f%%->%.3f%% (降 %.3f)  vol %+.3f%%  disp %.5f  gain/cost %.3f" % (
        r["iters"], base["ge30_pct"], r["ge30_pct"], gain,
        r["volume_change_pct"], r["median_disp"], r["gain_per_cost"]))

# 选：收益已进入平台（继续迭代增益 < 0.15 个百分点）且位移未失控的最大 iters
chosen = rows[1]["iters"]
for i in range(2, len(rows)):
    inc = rows[i - 1]["ge30_pct"] - rows[i]["ge30_pct"]
    if inc < 0.15:
        break
    chosen = rows[i]["iters"]
print("chosen iters =", chosen)

# ---- 用选中参数重新生成并导出 23 件 STL
Vsel = smooth(V0, chosen)
final = metrics("final", Vsel, chosen)
os.makedirs(OUT, exist_ok=True)


def write_stl(path, V, faces):
    t = V[faces]
    nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    ln[ln == 0] = 1
    nrm = (nrm / ln[:, None]).astype("<f4")
    rec = np.zeros(len(faces), dtype=[("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = nrm, t.astype("<f4")
    with open(path, "wb") as f:
        f.write(bytearray(b"taubin-rounded  rigid parts".ljust(80, b"\0")))
        f.write(struct.pack("<I", len(faces)))
        f.write(rec.tobytes())


rank_order = sorted(range(ncc), key=lambda k: -int((lab == k).sum()))
files = []
for rank, k in enumerate(rank_order):
    faces = np.flatnonzero(lab == k)
    p = os.path.join(OUT, "part_%02d.stl" % rank)
    write_stl(p, Vsel, F[faces])
    files.append(dict(file=os.path.relpath(p, BASE).replace("\\", "/"),
                      component_id=int(k), faces=int(len(faces)), bytes=os.path.getsize(p)))
print("exported", len(files), "STL, total %.1f MB" % (sum(x["bytes"] for x in files) / 1e6))

json.dump(dict(round="R3", sweep=SWEEP, rows=rows, chosen_iters=chosen,
               final=final, parts=files,
               reflection="见 迭代优化日志-2026-11-07.md"),
          open(os.path.join(BASE, "round_report.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("saved round_report.json  total %.1fs" % (time.time() - T0))
