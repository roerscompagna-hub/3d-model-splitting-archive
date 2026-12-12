#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19：平面分支 vs 曲面分支可见对照（渲染四联 + 切面剖面曲线 + 数字表）。"""
import json
import os

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
J = lambda f: json.load(open(os.path.join(HERE, f), encoding="utf-8"))
vp, vc = J("l19_verify_cut.json"), J("l19_verify_curved.json")
cp, cc = J("l19_pipeline_slanted.json"), J("l19_pipeline_curved.json")
sm = J("l19_seam_report.json")

FP = r"C:\Windows\Fonts\msyh.ttc"
f_t = ImageFont.truetype(FP, 36)
f_h = ImageFont.truetype(FP, 24)
f_n = ImageFont.truetype(FP, 19)
f_s = ImageFont.truetype(FP, 17)
f_xs = ImageFont.truetype(FP, 15)
TXT, SUB, LINE, CARD = (28, 38, 52), (105, 118, 135), (214, 221, 230), (255, 255, 255)
GOOD, WARN, BLUE, ORANGE = (26, 140, 92), (176, 118, 22), (48, 108, 196), (206, 106, 40)
BG = (246, 248, 251)

W, H = 1780, 1660
img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)


def wrap(text, font, maxw):
    lines, cur = [], ""
    for ch in text:
        if d.textlength(cur + ch, font=font) > maxw:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def tb(x, y, text, font=f_s, fill=TXT, maxw=700, lh=26):
    for i, ln in enumerate(wrap(text, font, maxw)):
        d.text((x, y + i * lh), ln, fill=fill, font=font)
    return y + len(wrap(text, font, maxw)) * lh


d.text((40, 22), "L19 · 平面切割 vs 曲面切割", fill=TXT, font=f_t)
d.text((40, 70), "同一原始 500k 面水密壳、同一相机光照；左为斜平面割线，右为非共面抛物面割线。"
                 "渲染与剖面数据均来自实测 JSON", fill=SUB, font=f_s)

# 上：四联渲染
panel = [
    ("平面 · 贴合", "L19_切割后贴合.png"),
    ("平面 · 爆炸 14 mm", "L19_切割后爆炸.png"),
    ("曲面 · 贴合", "L19_曲面切割贴合.png"),
    ("曲面 · 爆炸 14 mm", "L19_曲面切割爆炸.png"),
]
for k, (title, fn) in enumerate(panel):
    x = 40 + k * 435
    y = 120
    d.rounded_rectangle((x, y, x + 415, y + 620), radius=12, fill=CARD,
                        outline=LINE, width=2)
    d.text((x + 18, y + 14), title, fill=BLUE if k < 2 else ORANGE, font=f_h)
    im = Image.open(os.path.join(HERE, fn)).convert("RGB")
    im.thumbnail((380, 520))
    img.paste(im, (x + 18 + (380 - im.width) // 2, y + 58))

d.text((40, 756), "统一入口 l19_pipeline_auto.py 按割线共面 RMS 自动路由：", fill=TXT, font=f_h)
d.text((40, 792), "closed=false → 拒收  |  RMS<0.5 mm → 平面布尔  |  RMS≥0.5 mm → Delaunay 膜曲面布尔",
       fill=SUB, font=f_s)

# 中：剖面曲线
Y = 846
d.rounded_rectangle((40, Y, 880, Y + 400), radius=12, fill=CARD, outline=LINE, width=2)
d.text((64, Y + 14), "切面剖面：z 随 x 的变化（实测顶点分箱均值）", fill=TXT, font=f_h)
px0, py0, pw, ph = 90, Y + 70, 740, 270
d.rectangle((px0, py0, px0 + pw, py0 + ph), fill=(250, 251, 253), outline=LINE)
zmin, zmax = 60.0, 68.5
X = lambda x: px0 + (x + 24) / 48 * pw
Z = lambda z: py0 + ph - (z - zmin) / (zmax - zmin) * ph
for z in (62, 64, 66, 68):
    d.line((px0, Z(z), px0 + pw, Z(z)), fill=(228, 233, 240), width=1)
    d.text((px0 - 34, Z(z) - 9), str(z), fill=SUB, font=f_xs)
for x in (-20, -10, 0, 10, 20):
    d.line((X(x), py0, X(x), py0 + ph), fill=(238, 241, 246), width=1)
    d.text((X(x) - 8, py0 + ph + 6), str(x), fill=SUB, font=f_xs)

# 两条线都用「实测切面顶点按 x 分箱的 z 均值」，口径完全一致；
# 不用解析公式，避免把拟合平面的外推斜率误当成实测切面。
pf = J("l19_cut_report.json")["plane_fit"]
_n, _c = np.array(pf["n"]), np.array(pf["c"])
_m = trimesh.load(os.path.join(HERE, "L19_cut_part_A.stl"), file_type="stl", process=True)
_v = np.asarray(_m.vertices)
_cap = _v[np.abs((_v - _c) @ _n) < 0.05]


def bin_profile(points, edges=np.linspace(-24, 24, 9)):
    out = []
    for i in range(len(edges) - 1):
        s = (points[:, 0] >= edges[i]) & (points[:, 0] < edges[i + 1])
        if s.sum() > 3:
            out.append((float(points[s, 0].mean()), float(points[s, 2].mean())))
    return out


plane_prof = bin_profile(_cap)
d.text((64, Y + 368), f"实测切面顶点：平面 {len(_cap):,} 个 / 曲面 {vc['curved_cap']['A']['cap_vertices']:,} 个",
       fill=SUB, font=f_xs)
pp = [(X(x), Z(z)) for x, z in plane_prof]
for i in range(len(pp) - 1):
    d.line((pp[i][0], pp[i][1], pp[i + 1][0], pp[i + 1][1]), fill=BLUE, width=3)
for p in pp:
    d.ellipse((p[0] - 4, p[1] - 4, p[0] + 4, p[1] + 4), fill=BLUE)
prof = vc["curved_cap"]["A"]["profile"]
pts = [(X(p["x_mid"]), Z(p["z_mean"])) for p in prof]
for i in range(len(pts) - 1):
    d.line((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]), fill=ORANGE, width=3)
for p in pts:
    d.ellipse((p[0] - 4, p[1] - 4, p[0] + 4, p[1] + 4), fill=ORANGE)
d.text((px0 + pw - 250, py0 + 8), "蓝：平面切面（实测，直线）", fill=BLUE, font=f_xs)
d.text((px0 + pw - 250, py0 + 30), "橙：曲面切面（实测，二次）", fill=ORANGE, font=f_xs)
d.text((px0 + pw - 180, py0 + ph + 6), "x (mm)", fill=SUB, font=f_xs)

# 右：数字对照表
d.rounded_rectangle((900, Y, 1740, Y + 400), radius=12, fill=CARD, outline=LINE, width=2)
d.text((924, Y + 14), "量化对照", fill=TXT, font=f_h)
rows = [
    ("割线共面 RMS", f"{cp['validation']['refit_plane']['rms_mm']:.4f} mm",
     f"{cc['cutter']['coplanar_rms_mm']:.4f} mm"),
    ("路由结果", cp["status"], cc["status"]),
    ("切割体", "半空间盒（平面）", "Delaunay 高度场膜 978 面"),
    ("A / B 面数", f"{vp['part_A']['faces']:,} / {vp['part_B']['faces']:,}",
     f"{vc['part_A']['faces']:,} / {vc['part_B']['faces']:,}"),
    ("体积守恒误差", f"{vp['volume_relative_error']:.2e}", f"{vc['volume_relative_error']:.2e}"),
    ("切面 z 跨度", "0（共面）", f"{vc['curved_cap']['A']['z_span']:.2f} mm"),
    ("独立复验", f"{sum(vp['checks'].values())}/{len(vp['checks'])}",
     f"{sum(vc['checks'].values())}/{len(vc['checks'])}"),
    ("碎片处理", "剔除 210 面贴面薄片", "无需剔除"),
]
d.text((924, Y + 58), "项目", fill=SUB, font=f_s)
d.text((1210, Y + 58), "平面分支", fill=BLUE, font=f_s)
d.text((1470, Y + 58), "曲面分支", fill=ORANGE, font=f_s)
for i, (a, b, c2) in enumerate(rows):
    yy = Y + 90 + i * 38
    d.text((924, yy), a, fill=TXT, font=f_xs)
    d.text((1210, yy), b, fill=TXT, font=f_xs)
    d.text((1470, yy), c2, fill=TXT, font=f_xs)
    d.line((924, yy + 28, 1716, yy + 28), fill=LINE, width=1)

# 底部结论
YB = 1274
d.rounded_rectangle((40, YB, 1740, YB + 340), radius=12, fill=CARD, outline=LINE, width=2)
d.text((64, YB + 16), "结论与边界", fill=TXT, font=f_h)
lines = [
    ("两条分支都得到封闭实体", "平面 11/11、曲面 10/10；均水密、零边界、各 1 连通块、体积守恒。", GOOD),
    ("曲面不是伪平面", "切面顶点 z 随 x 呈二次变化，跨度 3.06 mm，到抛物面中位偏差 0.0018 mm；"
     "爆炸渲染中 B 件顶部呈波浪状。", GOOD),
    ("v1 失败留痕", "径向环法因闭环非星形（8 次极角回折）自交，cutter 5 条非流形边 / 5 连通块，"
     "未拿去布尔；改 2D Delaunay 后水密。", WARN),
    ("剩余边界", "曲面 cutter 按高度场建模，自相交 / 垂直回折环未验证；"
     "L9 面带分离（开放曲面 / --cap fan 可能自交）未接入。", WARN),
    ("资产库", "本轮零写入；候选清单已备好，等你过目确认后再传。", BLUE),
]
for i, (k, t, col) in enumerate(lines):
    yy = YB + 60 + i * 54
    d.text((64, yy), k, fill=col, font=f_s)
    tb(300, yy, t, font=f_xs, fill=TXT, maxw=1400, lh=23)

p = os.path.join(HERE, "L19-平面与曲面切割对照.png")
img.save(p)
print("WROTE", p, os.path.getsize(p), flush=True)
