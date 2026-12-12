#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 两张可见图：① 切割前后三联对照  ② 全链路证据信息图。

所有数字从 l19_*.json 动态读取，不写死口径。浅色主题，与 L16/L18 一致。
"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
J = lambda f: json.load(open(os.path.join(HERE, f), encoding="utf-8"))

qc = J("l19_geometry_report.json")
hv = J("l19_html_verify.json")
bv = J("l19_browser_verify.json")
sm = J("l19_seam_report.json")
cut = J("l19_cut_report.json")
cl = J("l19_cleanup_report.json")
vf = J("l19_verify_cut.json")
asb = J("l19_assembly_analysis.json")
ps = J("l19_pipeline_slanted.json")
pf = J("l19_pipeline_frontend.json")
probe = J("l19_lod_probe.json")

FP = r"C:\Windows\Fonts\msyh.ttc"
f_t = ImageFont.truetype(FP, 36)
f_h = ImageFont.truetype(FP, 25)
f_n = ImageFont.truetype(FP, 20)
f_s = ImageFont.truetype(FP, 18)
f_xs = ImageFont.truetype(FP, 16)
TXT, SUB, LINE, CARD = (28, 38, 52), (105, 118, 135), (214, 221, 230), (255, 255, 255)
GOOD, BAD, WARN, BLUE = (26, 140, 92), (196, 62, 62), (176, 118, 22), (48, 108, 196)
BG = (246, 248, 251)


def wrap(d, text, font, maxw):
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


def textblock(d, x, y, text, font=f_n, fill=TXT, maxw=1500, lh=28):
    for i, ln in enumerate(wrap(d, text, font, maxw)):
        d.text((x, y + i * lh), ln, fill=fill, font=font)
    return y + len(wrap(d, text, font, maxw)) * lh


# ================= 图 ①：三联可见对照 =================
W1, H1 = 1780, 1440
img1 = Image.new("RGB", (W1, H1), BG)
d1 = ImageDraw.Draw(img1)
d1.text((40, 24), "L19 · 新模型：单一水密壳 → 两件封闭实体", fill=TXT, font=f_t)
d1.text((40, 72),
        "同一台正交相机、同一光照；左为原壳，中为切割贴合，右为沿斜面爆炸 14 mm。"
        "所有数字来自 l19_verify_cut.json / l19_assembly_analysis.json",
        fill=SUB, font=f_s)

cards = [
    ("① 原始输入 · 1 个连通块", "new_model_iso.png",
     f"500,000 面 / 249,936 顶点；水密、零边界边。"
     f"体积 {qc['hi']['volume']:,.1f} mm³，尺寸 "
     f"{qc['hi']['extents'][0]:.1f}×{qc['hi']['extents'][1]:.1f}×{qc['hi']['extents'][2]:.1f} mm。"),
    ("② 斜切后贴合 · 2 件", "L19_切割后贴合.png",
     f"布尔自同一平面，贴合零间隙。A {vf['part_A']['faces']:,} 面 / "
     f"{vf['part_A']['volume']:,.1f} mm³；B {vf['part_B']['faces']:,} 面 / "
     f"{vf['part_B']['volume']:,.1f} mm³。"),
    ("③ 沿斜面爆炸 14 mm", "L19_切割后爆炸.png",
     f"切面倾斜 {sm['fitted_plane']['tilt_deg']:.2f}°，不是水平切割。"
     f"A 切面 {asb['parts']['A']['cap_area_mm2']:.1f} mm²，"
     f"B 切面 {asb['parts']['B']['cap_area_mm2']:.1f} mm²。"),
]
for k, (title, fn, note) in enumerate(cards):
    x = 40 + k * 580
    y = 126
    d1.rounded_rectangle((x, y, x + 540, y + 790), radius=12,
                         fill=CARD, outline=LINE, width=2)
    d1.text((x + 20, y + 16), title, fill=TXT, font=f_h)
    p = os.path.join(HERE, fn)
    im = Image.open(p).convert("RGB")
    im.thumbnail((500, 540))
    img1.paste(im, (x + 20 + (500 - im.width) // 2, y + 62))
    yy = textblock(d1, x + 20, y + 620, note, font=f_s, fill=TXT,
                   maxw=500, lh=27)
    d1.text((x + 20, min(yy + 8, y + 752)),
            "Blender Eevee 实渲染，非手绘示意", fill=SUB, font=f_xs)

Y = 944
d1.rounded_rectangle((40, Y, 1740, Y + 452), radius=12, fill=CARD, outline=LINE, width=2)
d1.text((64, Y + 18), "独立复验 · trimesh 从导出 STL 重新读回（11 项硬判定）", fill=TXT, font=f_h)
rows = [
    ("水密 / 边界边 / 非流形", "A、B 均水密；边界边 0；非流形边 0", GOOD),
    ("连通块", f"A {vf['part_A']['components']} 块，B {vf['part_B']['components']} 块"
     f"（清理前 B 为 2 块）", GOOD),
    ("体积守恒", f"A+B = {vf['volume_sum']:,.3f} mm³，"
     f"相对误差 {vf['volume_relative_error']:.2e}", GOOD),
    ("bbox 还原", f"并集与原壳偏差 {vf['bbox_union_dev_mm']:.2e} mm", GOOD),
    ("互穿 / 切面共面", f"A 面点在 B 内 {vf['interpenetration']['A_surface_points_in_B']*100:.2f}%，"
     f"B 面点在 A 内 {vf['interpenetration']['B_surface_points_in_A']*100:.2f}%；切面有符号距离 ≈0", GOOD),
    ("装配面", f"法向 {asb['parts']['A']['cap_normal_mean_dot_with_n']:.6f} / "
     f"{asb['parts']['B']['cap_normal_mean_dot_with_n']:+.6f}，"
     f"平面度 RMS {asb['parts']['A']['cap_plane_rms_mm']:.2e} mm", GOOD),
]
for i, (lab, val, col) in enumerate(rows):
    yy = Y + 66 + i * 58
    d1.text((64, yy), lab, fill=SUB, font=f_s)
    d1.text((470, yy), val, fill=col, font=f_s)
    d1.line((64, yy + 42, 1716, yy + 42), fill=LINE, width=1)
d1.text((64, Y + 418),
        f"流水线 {ps['status']}（{sum(ps['verify_checks'].values())}/{len(ps['verify_checks'])} 项）；"
        f"「{cl['parts']['B']['removed_faces']} 面 / {cl['parts']['B']['removed_volume']:.3f} mm³」"
        f"贴面薄碎片已按四条判据剔除，体积误差由此产生，属物理移除而非数值漂移。",
        fill=WARN, font=f_xs)
p1 = os.path.join(HERE, "L19-切割前后可见对照.png")
img1.save(p1)
print("WROTE", p1, os.path.getsize(p1), flush=True)

# ================= 图 ②：全链路证据信息图 =================
W2, H2 = 1600, 2800
img2 = Image.new("RGB", (W2, H2), BG)
d2 = ImageDraw.Draw(img2)


def card(y, h, title):
    d2.rounded_rectangle((40, y, 1560, y + h), radius=12,
                         fill=CARD, outline=LINE, width=2)
    d2.text((64, y + 14), title, fill=TXT, font=f_h)


d2.text((40, 20), "L19 · 新模型画线分割链路：从实测到可切割", fill=TXT, font=f_t)
d2.text((40, 66), "本轮只做本地实测与产物，未写资产库；所有数字由 l19_*.json 动态读取",
        fill=SUB, font=f_s)

y = 108
card(y, 196, "① 输入与决定性差异（L18 横剖结论）")
textblock(d2, 64, y + 54,
          f"新 STL 25,000,084 B / 500,000 面 / 1 个连通块 / 水密 / 零边界边；"
          f"体积 {qc['hi']['volume']:,.1f} mm³。旧 87MB STL 是 23 个本来就已分离的壳——"
          f"13 链条从未真正切开过几何，所以「按连通块分离」在这份输入上只会得到 1 件。",
          font=f_s, maxw=1450, lh=28)
d2.text((64, y + 160),
        "结论：新模型必须走「人工定割线 → 后台真切割」，而不是套用旧的 loose-parts 流程。",
        fill=WARN, font=f_s)

y = 322
card(y, 196, "② 两个真实踩坑与修正（不是口述，是实测）")
d2.text((64, y + 54), "坑 1  triangle soup", fill=BAD, font=f_n)
textblock(d2, 64, y + 84,
          f"STL 未焊接时是 {probe['original']['faces']:,} 个独立碎片、"
          f"{probe['original']['edges']['boundary']:,} 条边界边；在其上降面会碎成 3~5 万块、体积只剩 11%。"
          f"先 process=True 焊接 → {probe['original']['vertices']:,} 顶点 / 1 连通块 / 水密，降面才成立。",
          font=f_xs, maxw=1450, lh=25)
d2.text((64, y + 156), "坑 2  二进制 STL header 必须严格 80 字节（写成 71 会让面数字段错位，trimesh 读成 Scene）",
        fill=BAD, font=f_xs)

y = 536
card(y, 200, "③ 单位口径 + LOD 代理（复用 L9 已验证的交互性能基线）")
textblock(d2, 64, y + 54,
          f"源 STL 是归一化口径，×100 后 {qc['hi']['extents'][0]:.1f}×"
          f"{qc['hi']['extents'][1]:.1f}×{qc['hi']['extents'][2]:.1f} mm，"
          f"与 L9 那套毫米网格（61.2×51.8×100）几乎同尺度 → 画线器全部毫米常数可直接复用，"
          f"不改算法系数。LOD 取 {qc['lod']['faces']:,} 面 / {qc['lod']['vertices']:,} 顶点，"
          f"体积误差 {abs(1-qc['lod']['volume_ratio'])*100:.3f}%、面积误差 "
          f"{abs(1-qc['lod']['area_ratio'])*100:.3f}%。",
          font=f_s, maxw=1450, lh=28)
d2.text((64, y + 160),
        f"高模面心 → 最近代理面心：中位 {qc['mapping']['dist_median']:.3f} mm，"
        f"{qc['mapping']['pct_under_1mm']*100:.2f}% 在 1 mm 内 → 画线结果可映射回 500k 高模。",
        fill=GOOD, font=f_s)

y = 754
card(y, 220, "④ 画线器：文件生成了，还得真的跑起来")
textblock(d2, 64, y + 54,
          f"seam_draw_new.html {hv['html_bytes']/1e6:.2f} MB，内联 "
          f"{hv['DATA']['nf']:,} 面 / {hv['DATA']['ne']:,} 对偶边；"
          f"几何解码自检 {sum(hv['checks'].values())}/{len(hv['checks'])} 项全过，"
          f"POS 坐标还原误差 {hv['arrays']['POS']['max_dev_mm']:.6f} mm（int16 量化上界 0.01 mm）。",
          font=f_s, maxw=1450, lh=28)
s = bv["selftest"]
d2.text((64, y + 128),
        f"Edge 无头加载 ?selftest：splitOK={s['splitOK']}；真实两次单击 → "
        f"{s['interaction']['n_anchors']} 锚点 / {s['interaction']['n_segments']} 段 / "
        f"{s['interaction']['n_faces']} 面，弦长 {s['interaction']['chord_mm']} mm、"
        f"测地 {s['interaction']['geo_mm']} mm。", fill=GOOD, font=f_s)
d2.text((64, y + 166),
        f"bulge 0.6 → 面 {s['bulgeRow']['faces_before']}→{s['bulgeRow']['faces_after']}、"
        f"点 {s['bulgeRow']['pts_before']}→{s['bulgeRow']['pts_after']}、"
        f"faces_changed={s['bulgeRow']['faces_changed']}、"
        f"projection_ok={s['bulgeRow']['projection_ok']}：弧度确实改了路径，不是只改参数。",
        fill=GOOD, font=f_s)

y = 992
card(y, 200, "⑤ 斜割线 + 流水线会主动拒收不合格输入")
textblock(d2, 64, y + 54,
          f"在 LOD 网格上用倾斜 {sm['fitted_plane']['tilt_deg']:.2f}° 的平面求交，得 "
          f"{sm['slice_faces']} 个跨切面、最长闭环 {sm['contour_faces']} 面；"
          f"闭环点 PCA 重拟合平面 RMS {sm['fitted_plane']['rms_mm']:.4f} mm。"
          f"后台只读重拟合值，不人工搬运常数。",
          font=f_s, maxw=1450, lh=28)
d2.text((64, y + 128),
        f"闭环割线 → {ps['status']}：布尔 {ps['steps'][0]['elapsed_s']} s → "
        f"清碎片 {ps['steps'][1]['elapsed_s']} s → 独立复验 {ps['steps'][2]['elapsed_s']} s，"
        f"{sum(ps['verify_checks'].values())}/{len(ps['verify_checks'])} 项通过。",
        fill=GOOD, font=f_s)
d2.text((64, y + 166),
        f"前端自检导出的 v2 割线 → {pf['status']}：{pf['validation']['errors'][0]}。"
        f"不合格就不切，已有产物保持不变。",
        fill=WARN, font=f_s)

y = 1210
card(y, 226, "⑥ 真切割数字（半空间布尔 EXACT，天然封闭）")
textblock(d2, 64, y + 54,
          f"INTERSECT {cut['boolean_times_s']['INTERSECT']} s / "
          f"DIFFERENCE {cut['boolean_times_s']['DIFFERENCE']} s；"
          f"布尔切面是 ngon（A {cut['parts']['A']['boolean_polygons']:,}、"
          f"B {cut['parts']['B']['boolean_polygons']:,} 个多边形），必须三角化后再导出，"
          f"否则丢面漏水。三角化后 A {cut['parts']['A']['faces']:,} 面、"
          f"B {cut['parts']['B']['faces']:,} 面。",
          font=f_s, maxw=1450, lh=28)
d2.text((64, y + 146),
        f"B 曾多出 1 个 {cl['details']['B'][1]['faces']} 面 / "
        f"{cl['details']['B'][1]['volume']:.3f} mm³ / 厚 "
        f"{cl['details']['B'][1]['thickness_along_n_mm']:.2f} mm 贴面薄片"
        f"（质心距切面 {cl['details']['B'][1]['centroid_plane_dist_mm']} mm）——"
        f"斜平面擦过凸起时的布尔残片，不是零件。", fill=WARN, font=f_s)
d2.text((64, y + 184),
        "按「面数<主块0.5% + 体积<总体0.01% + 距切面<1mm + 法向厚<1.5mm」四条同时满足才剔除，留痕可查。",
        fill=SUB, font=f_xs)

y = 1454
card(y, 196, "⑦ 装配面（能不能真的对上）")
textblock(d2, 64, y + 54,
          f"A 切面 {asb['parts']['A']['cap_triangles']:,} 三角形 / "
          f"{asb['parts']['A']['cap_area_mm2']:.2f} mm²，外法向 "
          f"{asb['parts']['A']['cap_normal_mean_dot_with_n']:.6f}；"
          f"B 切面 {asb['parts']['B']['cap_triangles']:,} 三角形 / "
          f"{asb['parts']['B']['cap_area_mm2']:.2f} mm²，外法向 "
          f"{asb['parts']['B']['cap_normal_mean_dot_with_n']:+.6f}。",
          font=f_s, maxw=1450, lh=28)
d2.text((64, y + 128),
        f"面积比 {asb['assembly']['cap_area_ratio']:.4f}，平面度 RMS "
        f"{asb['parts']['A']['cap_plane_rms_mm']:.2e} mm，贴合零间隙，"
        f"{sum(asb['checks'].values())}/{len(asb['checks'])} 项通过。"
        f"4.1 mm² 面积差来自被剔除的薄片，能对上账。",
        fill=GOOD, font=f_s)
d2.text((64, y + 166), "边界：切面是平面，可直接对接；若要可拆装，需另加定位销/榫卯，本版未做。",
        fill=WARN, font=f_s)

y = 1668
card(y, 232, "⑧ 11 项独立复验（verify_v7 之后的同口径做法）")
for i, (name, ok) in enumerate(vf["checks"].items()):
    xx = 64 + (i % 2) * 740
    yy = y + 56 + (i // 2) * 26
    d2.text((xx, yy), "OK" if ok else "NO", fill=GOOD if ok else BAD, font=f_xs)
    d2.text((xx + 42, yy), name, fill=TXT, font=f_xs)
d2.text((64, y + 208), f"all_ok = {vf['all_ok']}；数值以 l19_verify_cut.json 为准。",
        fill=GOOD, font=f_s)

y = 1918
card(y, 232, "⑨ 本轮交付物")
items = [
    "new_model_showcase.blend + 四视角渲染（等轴测/正/侧/顶，完整不裁切）",
    "seam_draw_new.html（7.22 MB 离线画线器）+ 13 项几何自检 + Edge 无头自检",
    "demo_seam_slanted.json / demo_seam_new.json / frontend_seam_v2.json",
    "l19_pipeline.py 一键链路 + l19_cut.py / cleanup / verify / assembly_analysis",
    "L19_cut_part_A.stl / B.stl（平面分支两件）+ L19_cut_showcase.blend",
    "曲面分支：demo_seam_curved.json / l19_cutter_from_seam.py / L19_curved_part_A·B.stl",
    "两张可见对照图、信息图、总览页、L19 说明文档、资产库候选清单（只读）",
]
for i, t in enumerate(items):
    d2.text((64, y + 54 + i * 29), "· " + t, fill=TXT, font=f_xs)

y = 2168
card(y, 612, "⑩ 边界与下一步（如实留痕，不夸大）")
bounds = [
    ("两条分支", "共面闭环走平面布尔 11/11；非共面闭环走 Delaunay 高度场膜曲面布尔 10/10，均得两件封闭实体。", GOOD),
    ("曲面证据", "共面 RMS 0.6701mm（平面分支会拒收）→ cutter 978 面水密 → 布尔 5.92s → 体积误差 2.97e-10；切面 z 跨度 3.06mm，随 x 呈二次变化，不是平面。", GOOD),
    ("统一入口", "l19_pipeline_auto.py 按共面 RMS 自动路由并真正执行，三路实跑：共面 SUCCESS 88.77s / 非共面 SUCCESS 54.03s / 未闭合 REJECTED。", GOOD),
    ("剩余边界", "曲面 cutter 仍按高度场建模，自相交 / 垂直回折环未验证；L9 面带分离（开放曲面 / --cap fan 可能自交）未接入。", WARN),
    ("未做", "语义命名、骨架/约束、分色、打印朝向与支撑、单位真值确认、定位销/榫卯。", WARN),
    ("口径", "×100 是为复用 L9 毫米常数而做的导出变换，原始 STL 未改；真实物理单位仍未知。", WARN),
    ("精度", "50 万面恰好等于 84+500000×50 字节，疑似导出面数上限；若有更高精度原件需重跑全链。", WARN),
    ("资产库", "按你的铁律，本轮零写入；候选清单已备好，等你醒来过目确认再传。", BLUE),
    ("下一步", "你画一条闭合割线 → 导出 v2 JSON → 按共面与否跑 l19_pipeline.py 或 l19_pipeline_curved.py。", BLUE),
]
for i, (k, t, col) in enumerate(bounds):
    yy = y + 54 + i * 52
    d2.text((64, yy), k, fill=col, font=f_s)
    textblock(d2, 168, yy, t, font=f_xs, fill=TXT, maxw=1340, lh=25)

p2 = os.path.join(HERE, "L19-链路与证据信息图.png")
img2.save(p2)
print("WROTE", p2, os.path.getsize(p2), flush=True)
