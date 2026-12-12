"""v2 结构审计信息图：对称配对表 + 骨架层级树 + 缺口清单 + 复验结论。"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
pairs = json.load(open(os.path.join(HERE, "structure_pairs.json"), encoding="utf-8"))
v2 = json.load(open(os.path.join(HERE, "structure_v2.json"), encoding="utf-8"))
ver = json.load(open(os.path.join(HERE, "verify_v2.json"), encoding="utf-8"))
old_of = v2["names"]
inv = {v: k for k, v in old_of.items()}

W, H = 1500, 1560
img = Image.new("RGB", (W, H), (20, 23, 32))
d = ImageDraw.Draw(img)
F = lambda sz, bold=False: ImageFont.truetype(
    r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc", sz)
f_t, f_h, f_n, f_s = F(34, True), F(23, True), F(19), F(16)
COL = dict(text=(232, 236, 245), dim=(150, 160, 180), line=(58, 64, 80),
           good=(64, 196, 132), fair=(232, 186, 72), bad=(232, 84, 78),
           accent=(96, 176, 240), purple=(172, 138, 232))

d.text((36, 26), "v2 结构审计 · 细节分层与装配逻辑", fill=COL["text"], font=f_t)
d.text((36, 74), "23 件 / 8 组左右对称 / 3 中线核心 / 4 缺对称孤件 · 几何与绑定姿态零变更",
       fill=COL["dim"], font=f_n)

# --- 顶部统计块 ---
stats = [("8", "左右对称对", COL["good"]), ("3", "中线核心件", COL["accent"]),
         ("4", "缺对称孤件", COL["bad"]), ("8/8", "父节点镜像一致", COL["purple"])]
for k, (num, lab, c) in enumerate(stats):
    x = 36 + k * 360
    d.rounded_rectangle([x, 120, x + 336, 218], radius=10, fill=(30, 34, 46),
                        outline=COL["line"], width=1)
    d.text((x + 20, 132), num, fill=c, font=F(40, True))
    d.text((x + 20, 184), lab, fill=COL["dim"], font=f_n)

# --- 对称配对表 ---
y0 = 250
d.text((36, y0), "左右对称对（按高度自上而下）", fill=COL["text"], font=f_h)
hy = y0 + 44
cols = [36, 300, 430, 560, 1080, 1240]
for x, t in zip(cols, ["部位", "左件", "右件", "镜像残差 (0 → 0.20)", "数值", "评级"]):
    d.text((x, hy), t, fill=COL["dim"], font=f_s)
d.line([(36, hy + 28), (W - 36, hy + 28)], fill=COL["line"], width=1)

ROW = 46
for r, p in enumerate(v2["pairs"]):
    label = p["label"]
    # 从 v2 名称反推 L/R 编号
    li = next((i for i, n in old_of.items() if n == "L_" + label), None)
    ri = next((i for i, n in old_of.items() if n == "R_" + label), None)
    lab = {"Shoulder": "肩甲", "Wing": "翼", "ChestPanel": "胸侧装甲",
           "WaistSide": "腰侧", "Hip": "髋甲", "LegArmor": "腿甲",
           "Leg": "小腿", "Foot": "脚"}.get(label, label or str(p["quality"]))
    y = hy + 40 + r * ROW
    mn = p["mirror_norm"]
    c = COL["good"] if mn < 0.10 else COL["fair"] if mn < 0.16 else COL["bad"]
    d.text((cols[0], y), lab, fill=COL["text"], font=f_n)
    d.text((cols[1], y), li or "-", fill=COL["accent"], font=f_n)
    d.text((cols[2], y), ri or "-", fill=COL["accent"], font=f_n)
    bx, bw = cols[3], 480
    d.rounded_rectangle([bx, y + 6, bx + bw, y + 22], radius=7, fill=(38, 42, 56))
    fill = int(bw * min(1.0, mn / 0.20))
    if fill > 0:
        d.rounded_rectangle([bx, y + 6, bx + fill, y + 22], radius=7, fill=c)
    d.text((cols[4], y), f"{mn:.4f}", fill=c, font=f_n)
    d.text((cols[5], y), p["quality"], fill=c, font=f_s)

# --- 底部左：层级树 ---
ty = hy + 40 + 8 * ROW + 34
d.text((36, ty), "骨架层级（左右镜像一致，root = CORE_Torso）", fill=COL["text"], font=f_h)
tree = [
    ("CORE_Torso 躯干", 0), ("CORE_Head 头", 1), ("CORE_Spine 中轴", 1),
    ("L_Shoulder → L_ChestPanel → L_WaistSide → L_Hip → L_LegArmor → L_Leg → L_Foot", 1),
    ("R_Shoulder → R_ChestPanel → R_WaistSide → R_Hip → R_LegArmor → R_Leg → R_Foot", 1),
    ("L_Wing / R_Wing 双翼", 1),
    ("R_ShoulderDetail ← R_Shoulder · R_FootDetail ← R_Foot", 1),
    ("L_JointPin ← L_LegArmor · R_ChestPin ← R_WaistSide", 1),
]
for k, (t, lv) in enumerate(tree):
    d.text((46 + lv * 26, ty + 44 + k * 34), ("└ " if lv else "") + t,
           fill=COL["text"] if lv == 0 else COL["dim"], font=f_s)

# --- 底部右：孤件 + 分组 ---
rx = 830
d.text((rx, ty), "缺对称伙伴的孤件（红色高亮）", fill=COL["bad"], font=f_h)
for k, i in enumerate(pairs["singleton"]):
    d.rounded_rectangle([rx, ty + 44 + k * 38, rx + 300, ty + 76 + k * 38],
                        radius=6, fill=(46, 28, 32), outline=COL["bad"], width=1)
    d.text((rx + 12, ty + 50 + k * 38), f"part_{i:02d}  →  {old_of[f'part_{i:02d}']}",
           fill=(240, 190, 190), font=f_s)
gy = ty + 44 + 4 * 38 + 16
d.text((rx, gy), "细节分层（7 个 Collection）", fill=COL["text"], font=f_h)
for k, g in enumerate(v2["groups"]):
    d.text((rx + 6, gy + 40 + k * 27), f"{g}   ×{len(v2['groups'][g])}",
           fill=COL["dim"], font=f_s)

# --- 底部结论条 ---
cy = H - 86
d.rounded_rectangle([36, cy, W - 36, cy + 56], radius=9, fill=(28, 40, 36),
                    outline=(52, 92, 72), width=1)
d.text((52, cy + 14),
       f"复验：几何偏差 {ver['geometry_max_bbox_deviation']:.1f} · "
       f"绑定姿态偏差 {ver['rest_pose_max_deviation']:.1f} · "
       f"层级符合设计 {ver['parents_match']} · "
       f"镜像一致 {ver['mirror_consistent']}/{ver['mirror_total']} · "
       f"顶点组/修改器 {ver['vertex_groups_ok']}/{ver['armature_modifiers_ok']}",
       fill=COL["good"], font=f_n)

out = os.path.join(HERE, "v2结构审计图.png")
img.save(out)
print("SAVED", out, img.size)
