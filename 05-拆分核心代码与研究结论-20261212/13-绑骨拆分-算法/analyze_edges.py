"""L14 / 步骤 A：量化 23 件的锐边与边长分布。

目的：判断「按二面角选边的局部倒角」是否可行，并复核 R4 中
「三档 Bevel 宽度结果完全相同」是不是 clamp_overlap 被极短三角边钳死。
只读，不改任何资产。
"""
import os
import json
import numpy as np
import trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "parts_v2_baseline")
THRESH = [10, 20, 30, 45, 60]


def q(a, ps=(0, 1, 5, 25, 50, 75, 95, 99, 100)):
    return {f"p{p}": round(float(np.percentile(a, p)), 8) for p in ps}


def chains(edges, mask, nv):
    """锐边构成的顶点图里，连通分量的规模分布。"""
    e = edges[mask]
    if len(e) == 0:
        return dict(n_edges=0, n_components=0, largest_edges=0)
    g = coo_matrix((np.ones(len(e) * 2, dtype=np.int8),
                    (np.concatenate([e[:, 0], e[:, 1]]),
                     np.concatenate([e[:, 1], e[:, 0]]))),
                   shape=(nv, nv))
    n, lab = connected_components(g, directed=False)
    cnt = np.bincount(lab[e[:, 0]], minlength=n)
    # 只统计真正含边的连通分量；孤立顶点各算一个分量会虚高数十万
    used = cnt[cnt > 0]
    return dict(n_edges=int(len(e)), n_components=int(len(used)),
                largest_edges=int(used.max()),
                components_ge_10=int((used >= 10).sum()),
                components_ge_50=int((used >= 50).sum()))


per_part = []
all_len, all_ang = [], []
sharp_len = {t: [] for t in THRESH}
chain_stat = {t: [] for t in THRESH}

for i in range(23):
    m = trimesh.load(os.path.join(SRC, f"part_{i:02d}.stl"), process=True)
    ang = np.degrees(np.asarray(m.face_adjacency_angles))
    e = np.asarray(m.face_adjacency_edges)
    v = np.asarray(m.vertices)
    elen = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
    all_len.append(elen)
    all_ang.append(ang)

    rec = dict(part=i, faces=int(len(m.faces)), vertices=int(len(m.vertices)),
               adj_edges=int(len(ang)), watertight=bool(m.is_watertight),
               edge_len_q=q(elen), angle_q=q(ang))
    for t in THRESH:
        mask = ang > t
        rec[f"sharp_gt_{t}"] = int(mask.sum())
        rec[f"sharp_gt_{t}_frac"] = round(float(mask.mean()), 6)
        if mask.any():
            sharp_len[t].append(elen[mask])
        cs = chains(e, mask, len(v))
        chain_stat[t].append(cs)
        rec[f"chain_gt_{t}"] = cs
    per_part.append(rec)
    print(f"PART {i:02d} faces={len(m.faces):>7} adj={len(ang):>7} "
          f"edge_p50={np.percentile(elen,50):.6f} ang_p50={np.percentile(ang,50):.3f} "
          f"gt30={int((ang>30).sum()):>6} ({100*(ang>30).mean():.2f}%) "
          f"gt45={int((ang>45).sum()):>6}", flush=True)

L = np.concatenate(all_len)
A = np.concatenate(all_ang)
print("\n=== 汇总 ===", flush=True)
print("TOTAL_ADJ_EDGES", len(A), flush=True)
print("EDGE_LEN_Q", q(L), flush=True)
print("ANGLE_Q", q(A), flush=True)
for t in THRESH:
    n = int((A > t).sum())
    sl = np.concatenate(sharp_len[t]) if sharp_len[t] else np.array([0.0])
    cs = chain_stat[t]
    print(f"THRESH {t:>2}deg edges={n:>8} frac={n/len(A):.5f} "
          f"sharp_edge_len_p50={np.percentile(sl,50):.6f} "
          f"chains={sum(x['n_components'] for x in cs):>7} "
          f"longest={max(x['largest_edges'] for x in cs):>6} "
          f"chains>=10={sum(x['components_ge_10'] for x in cs):>5}", flush=True)

# R4 复核：若无 angle 限制地对所有边倒角，clamp 会被最短边钳到什么量级
print("\n=== R4 复核：clamp 下限 ===", flush=True)
for p in [0, 0.1, 1, 5, 25, 50]:
    print(f"  ALL_EDGE_LEN_p{p} = {np.percentile(L,p):.8f}", flush=True)
short = np.percentile(L, 1)
for w in [0.0002, 0.0006, 0.001, 0.002, 0.004]:
    frac = float((L < w).mean())
    print(f"  width={w:.4f} -> {100*frac:.2f}% 的边比它短（会被 clamp）", flush=True)
print(f"  clamp 参考量级 p1 = {short:.8f}", flush=True)

out = dict(method="trimesh process=True 焊接顶点后统计面邻接二面角",
           total_adj_edges=int(len(A)), edge_len_q=q(L), angle_q=q(A),
           thresholds={str(t): dict(edges=int((A > t).sum()),
                                    frac=float((A > t).mean()),
                                    sharp_edge_len_q=q(np.concatenate(sharp_len[t]))
                                    if sharp_len[t] else None,
                                    chains_chains=sum(x["n_components"] for x in chain_stat[t]),
                                    longest_chain=max(x["largest_edges"] for x in chain_stat[t]))
                       for t in THRESH},
           per_part=per_part)
json.dump(out, open(os.path.join(HERE, "edge_audit.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("\nWROTE edge_audit.json", flush=True)
