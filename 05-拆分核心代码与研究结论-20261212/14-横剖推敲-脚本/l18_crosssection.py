"""L18 · 旧 23 件 / 新单体 横剖实测 + 形状相似度

- 自写向量化「三角面 × 平面求交」，避免逐面 Python 循环
- 沿 Z 轴 6 个绝对高度取横截面，记录每个截面命中哪些零件
- 输出可见横剖对照图 + 量化 JSON
"""
import json
import os
import time
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from PIL import Image, ImageDraw, ImageFont

HERE = r"<LOCAL_PATH>"
OLD_DIR = r"<LOCAL_PATH>"
NEW = r"<LOCAL_PATH><WXID>\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl"
Z_LEVELS = [0.10, 0.25, 0.40, 0.55, 0.70, 0.85]

man = json.load(open(os.path.join(OLD_DIR, "manifest.json"), encoding="utf-8"))


def cross_segments(V, F, axis, val):
    """返回 (M,2,3) 截面线段；向量化三角面与平面求交。"""
    T = V[F.astype(np.int64)]
    d = T[:, :, axis] - val
    pts, owner = [], []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        di, dj = d[:, i], d[:, j]
        idx = np.flatnonzero(di * dj < 0)
        if idx.size == 0:
            continue
        t = di[idx] / (di[idx] - dj[idx])
        P = T[idx, i, :] + t[:, None] * (T[idx, j, :] - T[idx, i, :])
        pts.append(P)
        owner.append(idx)
    if not pts:
        return np.zeros((0, 2, 3))
    P = np.concatenate(pts)
    O = np.concatenate(owner)
    order = np.argsort(O, kind="stable")
    P, O = P[order], O[order]
    _, start, counts = np.unique(O, return_index=True, return_counts=True)
    s = start[counts >= 2]
    return np.stack([P[s], P[s + 1]], axis=1)


def load_all():
    old_parts = []
    for p in man["parts"]:
        m = trimesh.load(os.path.join(OLD_DIR, p["file"]), file_type="stl", process=False)
        old_parts.append(dict(name=p["name"], rgb=tuple(p["rgb"]),
                              V=np.asarray(m.vertices, dtype=np.float64),
                              F=np.asarray(m.faces, dtype=np.int64),
                              bounds_min=np.array(p["bbox_min"]),
                              bounds_max=np.array(p["bbox_max"])))
    new_m = trimesh.load(NEW, file_type="stl", process=True)
    new_part = dict(name="NEW_SINGLE_SHELL", rgb=(235, 235, 235),
                    V=np.asarray(new_m.vertices, dtype=np.float64),
                    F=np.asarray(new_m.faces, dtype=np.int64),
                    bounds_min=np.asarray(new_m.bounds)[0],
                    bounds_max=np.asarray(new_m.bounds)[1])
    return old_parts, new_part


def sections(parts):
    out = []
    for z in Z_LEVELS:
        per_part = []
        for p in parts:
            if not (p["bounds_min"][2] < z < p["bounds_max"][2]):
                continue
            seg = cross_segments(p["V"], p["F"], 2, z)
            if len(seg) == 0:
                continue
            length = float(np.linalg.norm(seg[:, 0] - seg[:, 1], axis=1).sum())
            xy = seg.reshape(-1, 3)[:, :2]
            per_part.append(dict(name=p["name"], rgb=list(p["rgb"]),
                                 segments=int(len(seg)),
                                 perimeter=round(length, 6),
                                 xy_min=xy.min(0).round(6).tolist(),
                                 xy_max=xy.max(0).round(6).tolist(),
                                 seg=seg[:, :, :2].round(6).tolist()))
        out.append(dict(z=z, hit_parts=len(per_part),
                        total_segments=sum(x["segments"] for x in per_part),
                        parts=per_part))
    return out


def sample_points(parts, total=20000, seed=7):
    """按各件表面积占比分配固定总点数，保证新旧两侧采样密度公平。"""
    rng = np.random.default_rng(seed)
    tris, sums = [], []
    for p in parts:
        t = p["V"][p["F"]]
        a = 0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
        tris.append(t)
        sums.append(float(a.sum()))
    w = np.array(sums) / sum(sums)
    counts = (w * total).astype(int)
    counts[-1] += total - int(counts.sum())
    chunks = []
    for t, n in zip(tris, counts):
        if n <= 0:
            continue
        a = 0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
        prob = a / a.sum()
        take = rng.choice(len(t), size=min(n, len(t)), replace=False, p=prob)
        tri = t[take]
        u, v = rng.random(len(tri)), rng.random(len(tri))
        sq = np.sqrt(u)
        P = ((1 - sq)[:, None] * tri[:, 0] + (sq * (1 - v))[:, None] * tri[:, 1]
             + (sq * v)[:, None] * tri[:, 2])
        chunks.append(P)
    return np.vstack(chunks)


def chamfer(A, B):
    tA, tB = cKDTree(A), cKDTree(B)
    return float((tA.query(B)[0].mean() + tB.query(A)[0].mean()) / 2)


def main():
    t0 = time.time()
    old_parts, new_part = load_all()
    print(f"LOAD {time.time()-t0:.1f}s old_parts={len(old_parts)} new_faces={len(new_part['F'])}", flush=True)

    old_sec = sections(old_parts)
    new_sec = sections([new_part])
    print("SECTIONS", [(s['z'], s['hit_parts'], s['total_segments']) for s in old_sec],
          [(s['z'], s['hit_parts'], s['total_segments']) for s in new_sec], flush=True)

    # 形状相似度：等点数双向 Chamfer，并用「同一形状两次独立采样」做对照基线
    po, pn = sample_points(old_parts, seed=7), sample_points([new_part], seed=7)
    po2, pn2 = sample_points(old_parts, seed=19), sample_points([new_part], seed=19)
    print("SAMPLES", po.shape, pn.shape, flush=True)
    to, tn = cKDTree(po), cKDTree(pn)
    d_on, d_no = to.query(pn)[0], tn.query(po)[0]
    co, cn = po.mean(0), pn.mean(0)
    to2, tn2 = cKDTree(po - co), cKDTree(pn - cn)
    d_on2, d_no2 = to2.query(pn - cn)[0], tn2.query(po - co)[0]
    self_old = chamfer(po, po2)
    self_new = chamfer(pn, pn2)
    cross_raw = chamfer(po, pn)
    cross_aligned = chamfer(po - co, pn - cn)
    baseline = max(self_old, self_new)
    sim = dict(
        method="equal-count area-weighted surface sampling (20,000 pts each), bidirectional Chamfer",
        old_points=int(len(po)), new_points=int(len(pn)),
        raw=dict(new_to_old_median=float(np.median(d_on)),
                 old_to_new_median=float(np.median(d_no)),
                 symmetric_mean=cross_raw),
        centroid_aligned=dict(new_to_old_median=float(np.median(d_on2)),
                              old_to_new_median=float(np.median(d_no2)),
                              symmetric_mean=cross_aligned),
        self_baseline=dict(old_self_chamfer=self_old, new_self_chamfer=self_new,
                           baseline=baseline),
        cross_over_self_baseline=dict(raw=cross_raw / baseline,
                                      centroid_aligned=cross_aligned / baseline),
        centroid_delta=(cn - co).round(6).tolist(),
        old_z_extent=0.8877781,
        cross_aligned_over_z_extent=cross_aligned / 0.8877781,
    )

    rep = dict(z_levels=Z_LEVELS, old_sections=old_sec, new_sections=new_sec,
               shape_similarity=sim, elapsed_sec=round(time.time() - t0, 2))
    json.dump(rep, open(os.path.join(HERE, "l18_crosssection.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
    json.dump(sim, open(os.path.join(HERE, "l18_shape_similarity.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("SIM", json.dumps(sim, ensure_ascii=False), flush=True)

    # ---------- 可见横剖对照图 ----------
    W, H = 1600, 1620
    img = Image.new("RGB", (W, H), (246, 248, 251))
    d = ImageDraw.Draw(img)
    fp = r"<LOCAL_PATH>"
    f_t = ImageFont.truetype(fp, 34)
    f_h = ImageFont.truetype(fp, 23)
    f_s = ImageFont.truetype(fp, 18)
    f_n = ImageFont.truetype(fp, 17)
    CARD, LINE, TXT, SUB = (255, 255, 255), (214, 221, 230), (28, 38, 52), (105, 118, 135)
    d.text((40, 24), "旧 23 件模型 / 新单体 · 沿 Z 轴横剖实测对照", fill=TXT, font=f_t)
    d.text((40, 70), "截面线段由「三角面 × 平面求交」向量化计算，非示意图；颜色 = manifest 中该件的分件色",
           fill=SUB, font=f_s)

    # 统一 XY 视图范围（旧模型 X/Y bbox）
    lo = np.min(np.array([p["bbox_min"] for p in man["parts"]]), 0)
    hi = np.max(np.array([p["bbox_max"] for p in man["parts"]]), 0)
    xmin, xmax, ymin, ymax = lo[0] - 0.04, hi[0] + 0.04, lo[1] - 0.04, hi[1] + 0.04
    PW, PH = 660, 190
    xs = np.array([xmin, xmax]); ys = np.array([ymin, ymax])

    def to_px(x, y, ox, oy, w=PW, h=PH):
        return (ox + (x - xmin) / (xmax - xmin) * w, oy + h - (y - ymin) / (ymax - ymin) * h)

    for k, z in enumerate(Z_LEVELS):
        y0 = 116 + k * 225
        for col, (title, secs) in enumerate([("旧模型 · 23 件", old_sec), ("新模型 · 1 件", new_sec)]):
            ox = 40 + col * 780
            d.rounded_rectangle((ox, y0, ox + 740, y0 + 212), radius=10, fill=CARD, outline=LINE)
            d.text((ox + 14, y0 + 8), title, fill=TXT, font=f_h)
            s = secs[k]
            d.text((ox + 200, y0 + 11),
                   f"z = {z:.2f}   命中 {s['hit_parts']} 件   截面线段 {s['total_segments']:,}",
                   fill=SUB, font=f_s)
            # 绘图区
            gx, gy, gw, gh = ox + 14, y0 + 40, 712, 136
            d.rectangle((gx, gy, gx + gw, gy + gh), fill=(250, 251, 253), outline=LINE)
            for pp in s["parts"]:
                col_rgb = tuple(pp["rgb"]) if col == 0 else (60, 130, 210)
                seg = np.array(pp["seg"])
                if len(seg) == 0:
                    continue
                a = np.array([to_px(p[0], p[1], gx, gy, gw, gh) for p in seg[:, 0]])
                b = np.array([to_px(p[0], p[1], gx, gy, gw, gh) for p in seg[:, 1]])
                for p, q in zip(a, b):
                    d.line((p[0], p[1], q[0], q[1]), fill=col_rgb, width=1)
            # 统计条
            names = ", ".join(x["name"].replace("part_", "p") for x in s["parts"][:9])
            if len(s["parts"]) > 9:
                names += f" … +{len(s['parts'])-9}"
            d.text((gx, gy + gh + 3), names if names else "该高度无实体截面",
                   fill=SUB, font=f_n)

    foot_y = 116 + 6 * 225 + 4
    d.text((40, foot_y),
           f"形状判据（等点数 20,000 表面采样，双向 Chamfer）：同一形状自采样基线 "
           f"{sim['self_baseline']['baseline']:.4f}，新旧交叉 {sim['centroid_aligned']['symmetric_mean']:.4f}"
           f" → {sim['cross_over_self_baseline']['centroid_aligned']:.1f}× 基线",
           fill=TXT, font=f_h)
    d.text((40, foot_y + 38),
           f"交叉距离占旧模型 Z 高 {sim['cross_aligned_over_z_extent']*100:.1f}%；"
           f"原始坐标 {sim['raw']['symmetric_mean']:.4f} / 质心对齐 {sim['centroid_aligned']['symmetric_mean']:.4f}。"
           f"以倍数基线判定，不用拍脑袋阈值。",
           fill=SUB, font=f_s)
    d.text((40, foot_y + 70),
           "结论以 l18_crosssection.json / l18_new_qc.json 为准；本图是实测截面渲染，不是手绘示意。",
           fill=SUB, font=f_s)
    out = os.path.join(HERE, "L18-旧23件与新单体横剖对照.png")
    img.save(out)
    print("IMG", out, os.path.getsize(out), flush=True)
    print("DONE", rep["elapsed_sec"], "s", flush=True)


if __name__ == "__main__":
    main()
