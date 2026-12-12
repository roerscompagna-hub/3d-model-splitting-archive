#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成 line_quality_comparison.png：同一条割线的三种离散化，统一口径定量对照。

三条折线全部来自真实前端/后台产物，不是构造样例：
  1) 面心折线（v1 口径）  ← my_seam_v2demo.json 的 segments[].faces 求面心
  2) 边中点折线（v2）     ← my_seam_v2demo.json 的 segments[].pts
  3) Taubin 平滑后折线    ← my_seam_v2demo_refined.json 的 refine.segments_pts

统一重采样到 ds=0.6 mm 再算转折角，避免点数差异造成「假改善」。
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = r"<LOCAL_PATH>\1-分件建模与模型\04-分件结构分析\parts_struct\_labels.npz"
FONT = "C:/Windows/Fonts/msyh.ttc"
DS = 0.6


def resample(P, ds):
    d = np.linalg.norm(np.diff(P, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(d)])
    total = cum[-1]
    n = max(3, int(round(total / ds)) + 1)
    s = np.linspace(0, total, n)
    out = np.zeros((n, 3))
    j = 0
    for i, si in enumerate(s):
        while j < len(cum) - 2 and cum[j + 1] < si:
            j += 1
        t = 0.0 if cum[j + 1] - cum[j] < 1e-12 else (si - cum[j]) / (cum[j + 1] - cum[j])
        out[i] = P[j] * (1 - t) + P[j + 1] * t
    return out


def turning(P):
    a = np.diff(P, axis=0)
    la = np.linalg.norm(a, axis=1)
    ok = (la[:-1] > 1e-9) & (la[1:] > 1e-9)
    co = np.sum(a[:-1] * a[1:], axis=1) / (la[:-1] * la[1:] + 1e-18)
    return float(np.degrees(np.arccos(np.clip(co[ok], -1, 1))).sum())


def plen(P):
    return float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum())


def main():
    d0 = json.load(open(os.path.join(HERE, "my_seam_v2demo.json"), encoding="utf-8"))
    d1 = json.load(open(os.path.join(HERE, "my_seam_v2demo_refined.json"), encoding="utf-8"))
    z = np.load(LAB, allow_pickle=True)
    V, F = z["verts"], z["faces"]
    CEN = V[F].mean(axis=1)

    # 1) 面心折线（v1 口径）：每段 faces 的面心，首尾换成真实锚点
    pc = []
    for s in d0["segments"]:
        pc.append(d0["anchors"][s["a"]]["point"])
        for f in s["faces"][1:-1]:
            pc.append(CEN[int(f)].tolist())
        pc.append(d0["anchors"][s["b"]]["point"])
    # 2) 边中点折线（v2 前端真实输出）
    pe = []
    for s in d0["segments"]:
        for p in s["pts"]:
            if not pe or np.linalg.norm(np.asarray(p) - pe[-1]) > 1e-6:
                pe.append([float(x) for x in p])
    # 3) 平滑后折线
    ps = np.concatenate([np.asarray(x, float)
                         for x in d1["refine"]["segments_pts"]], axis=0)

    series = []
    for tag, P, col in [("① 面心折线（v1 口径）", np.asarray(pc, float), (136, 142, 158)),
                        ("② 边中点折线（v2 线段式）", np.asarray(pe, float), (255, 214, 70)),
                        ("③ Taubin 平滑后（后台）", ps, (102, 215, 154))]:
        R = resample(P, DS)
        series.append(dict(tag=tag, P=P, R=R, col=col,
                           turn=turning(R), length=plen(R), n=len(P)))

    W, H = 1420, 640
    img = Image.new("RGB", (W, H), (20, 22, 28))
    dr = ImageDraw.Draw(img)
    f22 = ImageFont.truetype(FONT, 22)
    f15 = ImageFont.truetype(FONT, 15)
    f13 = ImageFont.truetype(FONT, 13)
    fg, mut, cyan = (233, 236, 243), (152, 160, 179), (80, 205, 235)

    dr.text((22, 14), "同一条割线 · 三种离散化的线条质量（统一重采样 ds=0.6 mm）", font=f22, fill=fg)
    base = series[0]["turn"]
    dr.text((22, 48),
            "  |  ".join(f"{s['tag']}  转折角 {s['turn']:.0f}° "
                         f"({100*(base-s['turn'])/base:+.1f}%)  弧长 {s['length']:.2f} mm"
                         for s in series),
            font=f13, fill=cyan)

    allp = np.vstack([s["R"] for s in series])
    lo, hi = allp.min(0), allp.max(0)
    ax, ay = 0, 2                      # XZ 视图：割线在这一面最展开
    pw, ph, top, gap = 448, 480, 90, 16
    for i, s in enumerate(series):
        ox = 22 + i * (pw + gap)
        dr.rounded_rectangle([ox, top, ox + pw, top + ph], radius=8,
                             fill=(28, 31, 40), outline=(46, 51, 64), width=1)
        dr.text((ox + 14, top + 10), s["tag"], font=f15, fill=fg)
        dr.text((ox + 14, top + 32),
                f"原始点数 {s['n']} → 重采样 {len(s['R'])}", font=f13, fill=mut)
        span = max(float(hi[ax] - lo[ax]), float(hi[ay] - lo[ay]), 1e-6)
        scale = (pw - 50) / span
        cx = ox + pw / 2 - (float(lo[ax] + hi[ax]) / 2) * scale
        cy = top + ph / 2 + 20 + (float(lo[ay] + hi[ay]) / 2) * scale
        pts = [(cx + float(p[ax]) * scale, cy - float(p[ay]) * scale) for p in s["R"]]
        dr.line(pts, fill=s["col"], width=2)
        for p in (pts[0], pts[-1]):
            dr.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3], fill=(255, 255, 255))
        dr.text((ox + 14, top + ph - 54), f"转折角 {s['turn']:.0f}°", font=f15, fill=s["col"])
        dr.text((ox + 14, top + ph - 30), f"弧长 {s['length']:.2f} mm", font=f13, fill=mut)

    dr.text((22, H - 60),
            "口径：三条线来自同一份 v2 前端产物（my_seam_v2demo.json）与后台产物（*_refined.json）；"
            "① 由同一份 faces 反算面心，非另一次手绘。",
            font=f13, fill=mut)
    dr.text((22, H - 36),
            "公平比较：全部重采样到同一弧长步长后再算转折角，避免点数不同造成假改善；"
            "数字与 selftest_v2.json / refine_report.json 可互相复算。",
            font=f13, fill=(255, 180, 84))
    out = os.path.join(HERE, "line_quality_comparison.png")
    img.save(out)
    print("wrote", out)
    for s in series:
        print(f"  {s['tag']}: 原始 {s['n']} 点, 重采样 {len(s['R'])}, "
              f"转折角 {s['turn']:.2f}°, 弧长 {s['length']:.3f} mm")
    json.dump([{k: (v.tolist() if isinstance(v, np.ndarray) else v)
                for k, v in s.items() if k not in ("P", "R", "col")}
               for s in series],
              open(os.path.join(HERE, "line_quality_metrics.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
