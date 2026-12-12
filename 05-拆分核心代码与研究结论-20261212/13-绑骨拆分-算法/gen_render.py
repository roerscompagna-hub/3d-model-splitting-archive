# -*- coding: utf-8 -*-
"""用完整 872,584 个顶点做 z-buffer 点云渲染，产出三视角实体分色图。

不抽面、不降采样：查看器是 LOD 交互版，这张图是「完整模型长什么样」的可见证据。
渲染口径：正交投影 + 逐像素深度测试（最近顶点胜出）+ 顶点法线 Lambert 着色。
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from split_and_rig import read_binary_stl, topology, smooth_normals, SRC

HERE = os.path.dirname(os.path.abspath(__file__))
PANEL_W, PANEL_H = 560, 800


def rot_y(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def render(V, rank_v, cen, colors, nrm, R, explode, root, scale, center, edges):
    P = V.astype(np.float32).copy()
    if explode > 0:
        P += (cen[rank_v] - cen[root]) * explode
    Q = (P - center) @ R.T
    N = nrm @ R.T
    px = np.rint(PANEL_W / 2 + Q[:, 0] * scale).astype(np.int32)
    py = np.rint(PANEL_H / 2 - Q[:, 1] * scale).astype(np.int32)
    ok = (px >= 0) & (px < PANEL_W) & (py >= 0) & (py < PANEL_H)
    idx = np.flatnonzero(ok)
    px, py, dep = px[idx], py[idx], Q[idx, 2]
    L = np.array([0.42, 0.72, 0.56])
    L /= np.linalg.norm(L)
    lit = np.clip(0.42 + 0.58 * np.maximum(0, N[idx] @ L), 0, 1)
    rgb = (colors[rank_v[idx]].astype(np.float32) * lit[:, None]).clip(0, 255).astype(np.uint8)
    o = np.argsort(-dep)                        # 近 -> 远
    offs = np.array([(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)], np.int32)
    PX = px[o][:, None] + offs[:, 0][None, :]   # 3x3 邻域，薄壳也能填实
    PY = py[o][:, None] + offs[:, 1][None, :]
    ok2 = (PX >= 0) & (PX < PANEL_W) & (PY >= 0) & (PY < PANEL_H)
    flat = (PY * PANEL_W + PX).reshape(-1).astype(np.int32)
    vid = np.broadcast_to(o[:, None], PX.shape).reshape(-1)
    mask = ok2.reshape(-1)
    fm, vm = flat[mask], vid[mask]
    _, first = np.unique(fm, return_index=True)  # 每个像素保留最近顶点
    ch, pv = vm[first], fm[first]
    im = np.full((PANEL_H, PANEL_W, 3), 250, np.uint8)
    im[pv // PANEL_W, pv % PANEL_W] = rgb[ch]
    pic = Image.fromarray(im)
    dr = ImageDraw.Draw(pic)
    C = cen.copy()
    if explode > 0:
        C = C + (C - cen[root]) * explode
    CQ = (C - center) @ R.T
    cx = np.rint(PANEL_W / 2 + CQ[:, 0] * scale).astype(int)
    cy = np.rint(PANEL_H / 2 - CQ[:, 1] * scale).astype(int)
    for u, v in edges:
        if 0 <= cx[u] < PANEL_W and 0 <= cx[v] < PANEL_W:
            dr.line([(cx[u], cy[u]), (cx[v], cy[v])], fill="#8FA3BD", width=1)
    for k in range(len(C)):
        if not (0 <= cx[k] < PANEL_W and 0 <= cy[k] < PANEL_H):
            continue
        r, col = (6, "#D94A3A") if k == root else (4, "#2B5F9E")
        dr.ellipse((cx[k] - r, cy[k] - r, cx[k] + r, cy[k] + r), fill=col, outline="#FFFFFF", width=1)
    return pic, int(len(ch))


def main():
    import json
    man = json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))
    print("read source STL ...")
    tris, _ = read_binary_stl(SRC)
    V, F, lab, nc, topo = topology(tris)
    del tris
    id2rank = {p["component_id"]: p["rank"] for p in man["parts"]}
    pof = np.full(len(V), -1, np.int32)
    pof[F.reshape(-1)] = np.repeat(lab, 3)
    rank_v = np.array([id2rank[i] for i in range(nc)], np.uint8)[pof]
    colors = np.array([p["rgb"] for p in man["parts"]], np.uint8)
    cen = np.array([p["centroid"] for p in man["parts"]], np.float32)
    cen = np.column_stack([cen[:, 0], cen[:, 2], -cen[:, 1]]).astype(np.float32)
    V = np.column_stack([V[:, 0], V[:, 2], -V[:, 1]]).astype(np.float32)
    print("smooth normals ...")
    nrm = smooth_normals(V, F)
    root = int(man["root_bone"].split("_")[1])
    center = np.array([0.0, 0.444, 0.0], np.float32)

    views = [
        ("正视 · 装配态", np.eye(3), 0.0, 720),
        ("3/4 视角 · 装配态", rot_y(0.68) @ np.array([[1, 0, 0], [0, np.cos(-0.12), -np.sin(-0.12)],
                                                      [0, np.sin(-0.12), np.cos(-0.12)]]), 0.0, 700),
        ("爆炸 · 23 件分离", np.eye(3), 0.42, 560),
    ]
    GAP, TOP = 20, 96
    W = 3 * PANEL_W + 4 * GAP
    H = TOP + PANEL_H + 96
    out = Image.new("RGB", (W, H), "#FAFAF8")
    d = ImageDraw.Draw(out)
    f = lambda s: ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", s)
    f28, f16, f13 = f(28), f(16), f(13)
    d.text((GAP, 22), "绑骨拆分 · 完整模型三视角", font=f28, fill="#20201E")
    d.text((GAP, 60), "872,584 顶点 / 1,745,172 三角面 / 23 件 / 23 骨   ·   正交投影 + z-buffer 实体渲染，未抽面",
           font=f13, fill="#5F5E5A")
    counts = []
    edges = [(int(b["name"].split("_")[1]), int(c.split("_")[1]))
             for b in man["bones"] for c in b["children"]]
    for i, (title, R, ex, sc) in enumerate(views):
        im, n = render(V, rank_v, cen, colors, nrm, R, ex, root, sc, center, edges)
        x = GAP + i * (PANEL_W + GAP)
        d.text((x, TOP - 22), title, font=f16, fill="#20201E")
        out.paste(im, (x, TOP))
        counts.append(n)
        d.rectangle((x, TOP, x + PANEL_W - 1, TOP + PANEL_H - 1), outline="#DFDDD6", width=1)
    y = TOP + PANEL_H + 14
    d.text((GAP, y), "说明：颜色 = 零件编号，与 manifest.json / parts_viewer.html 一致；", font=f13, fill="#5F5E5A")
    d.text((GAP, y + 22), "单位未知（STL 无单位元数据，未换算）；红点 = 骨架 root J_13，蓝点 = 其余关节。",
           font=f13, fill="#5F5E5A")
    d.text((GAP, y + 44), "可见像素数（三视角）：%s" % " / ".join(str(c) for c in counts), font=f13, fill="#888780")
    p = os.path.join(HERE, "parts_render_3views.png")
    out.save(p)
    print("saved", p, out.size)


if __name__ == "__main__":
    main()
