"""结构审计（基于修复版 23 件网格）：全量镜像配对、中线件识别、按 z 分层、骨架层级冲突。

不预设语义名，先让几何把「左右对」和「中线件」自己浮出来。
"""
import itertools
import json
import os

import numpy as np
import trimesh
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
N = 3000
np.random.seed(20261108)

ms, S, C, SIZE, F, V = [], [], [], [], [], []
for i in range(23):
    m = trimesh.load(os.path.join(HERE, "parts_v2_baseline", f"part_{i:02d}.stl"),
                     process=True)
    ms.append(m)
    S.append(trimesh.sample.sample_surface(m, N)[0])
    C.append(np.asarray(m.centroid))
    SIZE.append(np.asarray(m.extents))
    F.append(len(m.faces))
    V.append(float(m.volume))
print("loaded 23, total faces", sum(F), flush=True)

man = json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))
info = {p["rank"]: p for p in man["parts"]}

# ---------- 1. 全量镜像配对 ----------
rows = []
for i, j in itertools.combinations(range(23), 2):
    c = 0.5 * (C[i][0] + C[j][0])
    A = S[i].copy()
    A[:, 0] = 2.0 * c - A[:, 0]
    B = S[j]
    tB = cKDTree(B)
    tA = cKDTree(A)
    d1 = float(np.mean(tB.query(A, k=1)[0]))
    d2 = float(np.mean(tA.query(B, k=1)[0]))
    score = 0.5 * (d1 + d2)
    scale = 0.5 * (np.linalg.norm(SIZE[i]) + np.linalg.norm(SIZE[j]))
    d0 = float(np.mean(cKDTree(B).query(S[i], k=1)[0]))
    rows.append(dict(
        i=i, j=j, plane_x=float(c), mirror_score=score,
        mirror_norm=score / scale, direct_score=d0,
        improve=d0 / max(score, 1e-9),
        dz=float(abs(C[i][2] - C[j][2])),
        dy=float(abs(C[i][1] - C[j][1])),
        face_diff=float(abs(F[i] - F[j]) / max(F[i], F[j])),
        vol_diff=float(abs(V[i] - V[j]) / max(V[i], V[j])),
        opposite_x=bool(C[i][0] * C[j][0] < 0),
        rgb_i=info[i]["rgb"], rgb_j=info[j]["rgb"],
    ))

# 「结构对称」候选：左右分居 + 同高 + 镜像确实显著优于直接比较
sym = [r for r in rows
       if r["opposite_x"] and r["dz"] < 0.09
       and r["improve"] > 1.5 and r["mirror_norm"] < 0.30]
sym.sort(key=lambda r: r["mirror_norm"])
print("\n=== mirror-pair candidates ===")
for r in sym:
    print(f"  {r['i']:02d}-{r['j']:02d} plane={r['plane_x']:+.4f} "
          f"mirror_norm={r['mirror_norm']:.4f} improve={r['improve']:5.2f}x "
          f"dz={r['dz']:.4f} dy={r['dy']:.4f} face_diff={r['face_diff']:.2f}")

# 每件的最佳镜像伙伴
best = {}
for r in rows:
    for a, b in [(r["i"], r["j"]), (r["j"], r["i"])]:
        if a not in best or r["mirror_norm"] < best[a]["mirror_norm"]:
            best[a] = dict(partner=b, **r)

# ---------- 2. 中线件 / 分层 ----------
paired = set()
for r in sym:
    paired.add(r["i"])
    paired.add(r["j"])
center_parts = [i for i in range(23) if i not in paired]
print("\ncenter-line parts", center_parts)

def layer(z):
    if z >= 0.60:
        return "upper"
    if z >= 0.38:
        return "middle"
    if z >= 0.15:
        return "lower"
    return "base"

parts_meta = []
for i in range(23):
    b = best.get(i, {})
    parts_meta.append(dict(
        i=i, name=f"part_{i:02d}", faces=F[i], volume=V[i],
        centroid=C[i].tolist(), size=SIZE[i].tolist(),
        rgb=info[i]["rgb"], bone=info[i]["bone"],
        layer=layer(float(C[i][2])),
        best_partner=b.get("partner"),
        mirror_norm=b.get("mirror_norm"),
        in_mirror_pair=i in paired,
    ))
print("\n=== parts by height ===")
for p in sorted(parts_meta, key=lambda p: -p["centroid"][2]):
    print(f"  {p['name']} z={p['centroid'][2]:.3f} x={p['centroid'][0]:+.3f} "
          f"y={p['centroid'][1]:+.3f} faces={p['faces']:>6} "
          f"layer={p['layer']:<7} pair={p['best_partner']} "
          f"mn={p['mirror_norm']:.4f}" if p["mirror_norm"] is not None else
          f"  {p['name']} z={p['centroid'][2]:.3f} x={p['centroid'][0]:+.3f} "
          f"faces={p['faces']:>6} layer={p['layer']}")

# ---------- 3. 骨架层级（MST）与语义冲突 ----------
bones = {b["name"]: b for b in man["bones"]}
children = {}
for b in man["bones"]:
    if b["parent"]:
        children.setdefault(b["parent"], []).append(b["name"])
print("\n=== MST armature tree (root", man["root_bone"], ") ===")
def show(n, d=0):
    print("   " + "  " * d + n + "  (" + bones[n]["part"] + ")")
    for ch in sorted(children.get(n, [])):
        show(ch, d + 1)
show(man["root_bone"])

# 对称对在骨架里是否挂到同一个父节点
print("\n=== symmetric pairs: parent consistency ===")
for r in sym:
    bi, bj = info[r["i"]]["bone"], info[r["j"]]["bone"]
    pi, pj = bones[bi]["parent"], bones[bj]["parent"]
    print(f"  {r['i']:02d}-{r['j']:02d}: {bi}<-{pi} | {bj}<-{pj}  "
          f"{'OK' if pi == pj else 'MISMATCH'}")

out = dict(mirror_all=rows, mirror_candidates=sym, center_parts=center_parts,
           parts=parts_meta, root_bone=man["root_bone"],
           bones=man["bones"], params=dict(samples=N))
json.dump(out, open(os.path.join(HERE, "structure_audit.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print("\nWROTE structure_audit.json", flush=True)
