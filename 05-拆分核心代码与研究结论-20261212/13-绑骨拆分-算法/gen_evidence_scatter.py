"""穿模证据图：把外挂件表面采样点按「是否落在主体实体内部」着色（x-z 投影）。

判据是闭合网格上的 ray-casting 奇偶判定，不是有符号距离（后者在近共面处会误判）。
"""
import os

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
np.random.seed(21)

CELL_W, CELL_H = 620, 470
HEAD, PAD, TITLE = 46, 16, 58
W = PAD + 2 * (CELL_W + PAD)
H = TITLE + PAD + 2 * (CELL_H + HEAD + PAD)
img = Image.new("RGB", (W, H), (22, 25, 34))
d = ImageDraw.Draw(img)
f_title = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 23)
f_head = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 17)
f_small = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 15)

d.text((PAD + 4, 14), "实体互穿证据 · 红点 = 外挂件表面落在主体内部（穿模）",
       fill=(238, 240, 247), font=f_title)

results = {}
for row, (a, b, label) in enumerate([
    ("part_02", "part_13", "part_02 ↔ part_13（绿色装甲 / 黄色躯干）"),
    ("part_05", "part_10", "part_05 ↔ part_10（第二处黄绿互穿）"),
]):
    body = trimesh.load(os.path.join(HERE, "parts_baseline", b + ".stl"), process=True)
    bb = np.asarray(body.bounds)
    bg = trimesh.sample.sample_surface(body, 6000)[0]
    cache = {}
    for tag in ["before", "after"]:
        pa = trimesh.load(os.path.join(HERE,
                                       "parts_baseline" if tag == "before" else "parts_fixed",
                                       a + ".stl"), process=True)
        pts = trimesh.sample.sample_surface(pa, 6000)[0]
        sel = pts[np.all((pts >= bb[0]) & (pts <= bb[1]), axis=1)]
        if len(sel) > 1500:
            sel = sel[np.random.choice(len(sel), 1500, replace=False)]
        ins = np.concatenate([
            np.asarray(body.contains(sel[k:k + 50]), dtype=bool)
            for k in range(0, len(sel), 50)
        ])
        cache[tag] = (sel, ins)
        results[f"{a}_{tag}"] = dict(n=int(len(sel)), inside=int(ins.sum()))
        print(a, tag, "inside", int(ins.sum()), "/", len(sel), flush=True)

    allp = np.concatenate([cache["before"][0][:, [0, 2]],
                           cache["after"][0][:, [0, 2]],
                           bg[:, [0, 2]]], axis=0)
    xmin, zmin = allp.min(axis=0)
    xmax, zmax = allp.max(axis=0)
    sx = (CELL_W - 60) / max(1e-9, xmax - xmin)
    sz = (CELL_H - 50) / max(1e-9, zmax - zmin)
    s = min(sx, sz)

    for col, tag in enumerate(["before", "after"]):
        sel, ins = cache[tag]
        x0 = PAD + col * (CELL_W + PAD)
        y0 = TITLE + PAD + row * (CELL_H + HEAD + PAD)
        d.rectangle([x0, y0, x0 + CELL_W, y0 + CELL_H], fill=(30, 34, 46),
                    outline=(64, 70, 86), width=1)

        def px(p):
            return (int(x0 + 30 + (p[0] - xmin) * s),
                    int(y0 + CELL_H - 25 - (p[2] - zmin) * s))

        for q in bg[::12]:
            X, Y = px(q)
            d.point((X, Y), fill=(110, 118, 136))
        for q, inside in zip(sel, ins):
            X, Y = px(q)
            if inside:
                d.ellipse((X - 2, Y - 2, X + 2, Y + 2), fill=(231, 76, 60))
            else:
                d.point((X, Y), fill=(46, 204, 113))
        n_in, n = int(ins.sum()), len(sel)
        d.text((x0 + 6, y0 + CELL_H + 8),
               f"{label} · {'修复前' if tag == 'before' else '修复后'}    "
               f"嵌入 {n_in}/{n} ({n_in / max(1, n) * 100:.1f}%)",
               fill=(228, 232, 242), font=f_head)
        d.text((x0 + 6, y0 + CELL_H + 30),
               "灰=主体表面  绿=外挂件在主体外  红=外挂件嵌入主体（穿模）",
               fill=(150, 160, 180), font=f_small)

out = os.path.join(HERE, "穿模证据-实体内外散点.png")
img.save(out)
print("SAVED", out, img.size, flush=True)
