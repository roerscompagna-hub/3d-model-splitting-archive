"""把 23 件定成「一对一左右对称对 + 中线件 + 缺失对称件的孤件」。

不用无约束 Hungarian：它会把 x≈0 的中线躯干强行配给侧件（结构荒谬）。
改用硬约束 + 按代价升序的互最佳贪心，允许任何件「不配对」。
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
d = json.load(open(os.path.join(HERE, "structure_audit.json"), encoding="utf-8"))
rows = d["mirror_all"]
parts = {p["i"]: p for p in d["parts"]}

cands = []
for r in rows:
    ok = (r["opposite_x"] and r["dz"] < 0.09
          and r["improve"] > 1.8
          and r["mirror_norm"] < 0.20
          and r["face_diff"] < 0.45)
    if not ok:
        continue
    cost = (r["mirror_norm"] + 0.35 * r["face_diff"]
            + 1.20 * r["dz"] + 0.40 * r["dy"])
    cands.append((cost, r))
cands.sort(key=lambda t: t[0])

seen, pairs = set(), []
for cost, r in cands:
    i, j = r["i"], r["j"]
    if i in seen or j in seen:
        continue
    seen.add(i)
    seen.add(j)
    q = ("perfect" if r["mirror_norm"] < 0.05 else
         "good" if r["mirror_norm"] < 0.10 else
         "fair" if r["mirror_norm"] < 0.16 else "poor")
    pairs.append(dict(i=i, j=j, cost=float(cost),
                      mirror_norm=r["mirror_norm"], improve=r["improve"],
                      dz=r["dz"], dy=r["dy"], face_diff=r["face_diff"],
                      plane_x=r["plane_x"], quality=q,
                      z=float((parts[i]["centroid"][2] + parts[j]["centroid"][2]) / 2)))
pairs.sort(key=lambda p: -p["z"])

unpaired = [i for i in range(23) if i not in seen]
center, singleton = [], []
for i in unpaired:
    x = parts[i]["centroid"][0]
    (center if abs(x) < 0.05 else singleton).append(i)

print("=== one-to-one mirror pairs (constrained) ===")
for p in pairs:
    print(f"  {p['i']:02d}-{p['j']:02d} z={p['z']:.3f} "
          f"mn={p['mirror_norm']:.4f} improve={p['improve']:5.2f}x "
          f"dz={p['dz']:.4f} face_diff={p['face_diff']:.2f} {p['quality']}")
print("\ncenter-line (|x|<0.05):", center)
for i in center:
    p = parts[i]
    print(f"  {i:02d} z={p['centroid'][2]:.3f} x={p['centroid'][0]:+.4f} faces={p['faces']}")
print("\nUNPAIRED SIDE PARTS (missing mirror) =", singleton)
for i in singleton:
    p = parts[i]
    print(f"  {i:02d} z={p['centroid'][2]:.3f} x={p['centroid'][0]:+.4f} faces={p['faces']}")
print("\npair count", len(pairs), "quality",
      {q: sum(1 for p in pairs if p["quality"] == q)
       for q in ["perfect", "good", "fair", "poor"]})

json.dump(dict(pairs=pairs, center=center, singleton=singleton,
               method="constrained mutual-best greedy"),
          open(os.path.join(HERE, "structure_pairs.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("WROTE structure_pairs.json", flush=True)
