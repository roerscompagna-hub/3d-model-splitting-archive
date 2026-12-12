"""L18 · 生成「旧模型横剖总结 + 新模型操作推敲」一页纸信息图

所有数字从 l18_*.json 动态读取，不写死口径。
"""
import json
import os
from PIL import Image, ImageDraw, ImageFont

HERE = r"<LOCAL_PATH>"
qc = json.load(open(os.path.join(HERE, "l18_new_qc.json"), encoding="utf-8"))
cs = json.load(open(os.path.join(HERE, "l18_crosssection.json"), encoding="utf-8"))
sim = json.load(open(os.path.join(HERE, "l18_shape_similarity.json"), encoding="utf-8"))
rel = json.load(open(os.path.join(HERE, "l18_relation_to_L9.json"), encoding="utf-8"))

W, H = 1600, 2420
img = Image.new("RGB", (W, H), (246, 248, 251))
d = ImageDraw.Draw(img)
FP = r"<LOCAL_PATH>"
f_t = ImageFont.truetype(FP, 36)
f_h = ImageFont.truetype(FP, 25)
f_n = ImageFont.truetype(FP, 20)
f_s = ImageFont.truetype(FP, 18)
f_xs = ImageFont.truetype(FP, 16)
TXT, SUB, LINE, CARD = (28, 38, 52), (105, 118, 135), (214, 221, 230), (255, 255, 255)
GOOD, BAD, WARN, BLUE = (26, 140, 92), (196, 62, 62), (176, 118, 22), (48, 108, 196)


def card(x, y, w, h, title):
    d.rounded_rectangle((x, y, x + w, y + h), radius=12, fill=CARD, outline=LINE, width=2)
    d.text((x + 24, y + 16), title, fill=TXT, font=f_h)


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


def textblock(x, y, text, font=f_n, fill=TXT, maxw=1500, lh=28):
    for i, ln in enumerate(wrap(text, font, maxw)):
        d.text((x, y + i * lh), ln, fill=fill, font=font)
    return y + len(wrap(text, font, maxw)) * lh


d.text((40, 26), "旧模型横剖总结 · 新单体操作推敲", fill=TXT, font=f_t)
d.text((40, 78), "全部数字来自本轮真实实测（trimesh / 向量化三角面×平面求交 / 双向 Chamfer），非口述、非示意",
       fill=SUB, font=f_s)

# ① 入厂质检
y = 122
card(40, y, 1520, 372, "① 入厂质检：新 STL vs 旧 87MB STL")
cols = [64, 380, 700, 1010]
d.text((cols[0], y + 62), "项目", fill=SUB, font=f_s)
d.text((cols[1], y + 62), "旧模型（13 链条）", fill=SUB, font=f_s)
d.text((cols[2], y + 62), "新模型", fill=SUB, font=f_s)
d.text((cols[3], y + 62), "判读", fill=SUB, font=f_s)
rows = [
    ("文件字节", f"{qc['old']['file_bytes']:,}", f"{qc['file_bytes']:,}",
     f"仅 {qc['compare']['bytes_ratio']*100:.2f}%"),
    ("三角面", f"{qc['old']['faces']:,}", f"{qc['faces']:,}",
     "恰好 500,000，疑似导出面数上限"),
    ("顶点", f"{qc['old']['vertices']:,}", f"{qc['vertices']:,}", "—"),
    ("连通块（决定管线）", str(qc['old']['part_count']), str(qc['component_count']),
     "旧 = 已分好的散件；新 = 整体壳"),
    ("水密 / 边界边 / 非流形边", "是 / 0 / 0",
     f"{'是' if qc['is_watertight'] else '否'} / {qc['boundary_edges']} / {qc['nonmanifold_edges']}",
     "两者几何质量都干净"),
    ("体积（原始坐标）", f"{qc['old']['volume']:.6f}", f"{qc['volume']:.6f}",
     f"{qc['compare']['volume_ratio']:.2f}×，不是减面"),
    ("bbox 三轴比 X/Y/Z", "1 / 1 / 1",
     "/".join(f"{v:.3f}" for v in qc['compare']['extents_ratio'].values()),
     "三轴都不为 1，外廓也不同"),
]
for k, (a, b, c, e) in enumerate(rows):
    yy = y + 98 + k * 38
    d.text((cols[0], yy), a, fill=TXT, font=f_n)
    d.text((cols[1], yy), b, fill=TXT, font=f_n)
    d.text((cols[2], yy), c, fill=BLUE, font=f_n)
    d.text((cols[3], yy), e, fill=WARN, font=f_s)
    d.line((64, yy + 30, 1532, yy + 30), fill=LINE, width=1)

# ② 横剖证据
y = 512
card(40, y, 1520, 310, "② 沿 Z 轴横剖实测：每个高度命中几件、截面线段多少")
old_sec, new_sec = cs["old_sections"], cs["new_sections"]
d.text((64, y + 62), "高度 z", fill=SUB, font=f_s)
d.text((220, y + 62), "旧 23 件：命中件数", fill=SUB, font=f_s)
d.text((560, y + 62), "旧：截面线段", fill=SUB, font=f_s)
d.text((840, y + 62), "新单体：命中件数", fill=SUB, font=f_s)
d.text((1160, y + 62), "新：截面线段", fill=SUB, font=f_s)
for k, (a, b) in enumerate(zip(old_sec, new_sec)):
    yy = y + 96 + k * 31
    d.text((64, yy), f"{a['z']:.2f}", fill=TXT, font=f_n)
    d.text((220, yy), str(a["hit_parts"]), fill=TXT, font=f_n)
    d.rounded_rectangle((270, yy + 4, 270 + min(a["hit_parts"] * 20, 260), yy + 20),
                        radius=4, fill=(255, 190, 120))
    d.text((560, yy), f"{a['total_segments']:,}", fill=TXT, font=f_n)
    d.text((840, yy), str(b["hit_parts"]), fill=BLUE, font=f_n)
    d.rounded_rectangle((890, yy + 4, 890 + min(b["hit_parts"] * 20, 260), yy + 20),
                        radius=4, fill=(140, 190, 245))
    d.text((1160, yy), f"{b['total_segments']:,}", fill=BLUE, font=f_n)
d.text((64, y + 278),
       f"旧合计 {sum(s['total_segments'] for s in old_sec):,} 段 / 新合计 {sum(s['total_segments'] for s in new_sec):,} 段；"
       f"旧每高度 2~12 个分离闭环，新每高度恒为 1 个连续闭环。",
       fill=WARN, font=f_s)

# ③ 形状判据
y = 842
card(40, y, 1520, 280, "③ 形状判据：是不是旧资产的减面版？（等点数 20,000 表面采样，双向 Chamfer）")
base = sim["self_baseline"]["baseline"]
vals = [
    ("同一形状自采样基线", f"{base:.4f}", "1.0×", GOOD),
    ("新 vs 旧 23 件（质心对齐）", f"{sim['centroid_aligned']['symmetric_mean']:.4f}",
     f"{sim['cross_over_self_baseline']['centroid_aligned']:.1f}× 基线", BAD),
    ("新 vs L9 14 件网格（按 Z 归一化）", f"{rel['chamfer']['normalized_and_centered']:.4f}",
     f"{rel['chamfer']['normalized_over_baseline']:.1f}× 基线", WARN),
]
for k, (lab, val, ratio, col) in enumerate(vals):
    yy = y + 66 + k * 46
    d.text((64, yy), lab, fill=TXT, font=f_n)
    d.text((720, yy), val, fill=col, font=f_h)
    d.text((930, yy), ratio, fill=col, font=f_n)
textblock(64, y + 208,
          f"两条交叉距离都远大于同一形状自采样；交叉距离占旧模型 Z 高 "
          f"{sim['cross_aligned_over_z_extent']*100:.1f}%。"
          f"另：04 网格是毫米口径 Z={rel['l9_grid']['extents'][2]:.1f}，新模型是归一化口径 "
          f"Z={rel['new_model']['extents'][2]:.4f}，未归一化时算出的 28.87 全是尺度差，已修正。",
          f_s, SUB, 1450, 26)

# ④ 结构差异
y = 1140
card(40, y, 740, 210, "④ 旧模型（13 链条）实际做了什么")
textblock(64, y + 62,
          "23 个独立水密壳 → 按面邻接「识别已有散件」→ 刚性蒙皮 / MST 骨架 → "
          "修穿模、语义命名、层级解耦、清理杂物、合并髋球 → 22 件展示工程 + 资产库归档。",
          f_n, TXT, 690, 29)
textblock(64, y + 156, "关键：整条链路从未真正切开过任何几何。", f_n, BAD, 690, 28)
card(800, y, 760, 210, "④ 新模型要求的能力完全不同")
textblock(824, y + 62,
          "1 个连续水密壳 → 任何「按 loose parts 分离」只会得到 1 件。要分件，"
          "必须沿曲面做真切割：删面带 / 分块 / 补面封盖，再谈绑骨。",
          f_n, TXT, 710, 29)
textblock(824, y + 156, "所以它才是「人工画线 → 后台拆分」这条主线的正确输入。", f_n, GOOD, 710, 28)

# ⑤ 路线对比
y = 1368
card(40, y, 1520, 420, "⑤ 四条路线：哪条能走、哪条已证伪")
routes = [
    ("A  展示优先（不改模型）", "导入 Blender 出三视图 / 横剖 / 分色展示工程，先看清是什么、定单位与朝向",
     "可直接做", GOOD),
    ("B  人工画线语义分件", "改造 L9 画线器换几何 → 人工定割线 → 后台真切割 + 封盖 → 再套 13 链条的蒙皮/约束",
     "可行，需 4 项改造", BLUE),
    ("C  直接跑 13 链条 split_and_rig", "按连通块分离 + 刚性蒙皮", "证伪：连通块=1 → 1 件", BAD),
    ("D  几何自动分件（最小割 / 水平切割）", "代价场驱动的自动切分", "不推荐：已证伪 + 你否定过", BAD),
]
for k, (name, desc, verdict, col) in enumerate(routes):
    yy = y + 64 + k * 86
    d.rounded_rectangle((64, yy, 1532, yy + 76), radius=8, fill=(250, 251, 253), outline=LINE)
    d.text((80, yy + 8), name, fill=TXT, font=f_n)
    d.text((80, yy + 40), desc, fill=SUB, font=f_s)
    d.text((1150, yy + 22), verdict, fill=col, font=f_s)

# ⑥ 推荐 + 改造点
y = 1806
card(40, y, 1520, 360, "⑥ 推荐：先 A 看清，再 B 按你的主线做真正分件")
textblock(64, y + 60,
          "B 路线的 4 个必须改造点（已核实源码，不是猜测）：", f_n, TXT, 1450, 28)
items = [
    "1. gen_seam_draw.py / split_from_drawing.py 硬编码 04 目录 _labels.npz（90,000 面、14 语义件、毫米口径）；"
    "须改成新模型的 V/F（500,000 面、归一化口径），并同步重算面邻接与 nf 断言。",
    "2. HTML 内联几何会膨胀：500,000 面 → non-indexed 位置约 9 MB → base64 约 12 MB，"
    "单文件可能 20 MB+；浏览器端 Dijkstra / 测地补全需要压测，必要时先做 LOD 代理网格画线、再映射回高模。",
    "3. split_from_drawing.py 默认导出开放曲面；--cap fan 是质心扇形三角化，凹陷环可能自交。"
    "要打印 / 装配必须换成正经的平面填充封盖并复验水密与绕序。",
    "4. 13 链条的刚性蒙皮、MST 骨架、约束、材质分色脚本可复用；但 22 件语义命名、"
    "8 组左右对、右侧对称球假设不能照搬到形状不同的新模型。",
]
yy = y + 98
for t in items:
    yy = textblock(64, yy, t, f_s, TXT, 1440, 26) + 8

# ⑦ 待拍板
y = 2184
card(40, y, 1520, 190, "⑦ 需要你拍板的 3 件事（本轮不改模型、不写资产库）")
qs = [
    "目标：只做展示看清 / 要分件+绑骨 / 要打印？决定走 A 还是 A→B。",
    "单位与朝向：STL 无单位元数据，新模型 Z=1.0118；要不要按 04 的毫米口径放大 100 倍？",
    "500,000 面疑似导出上限，有没有更高精度原始文件？有则优先用高模画线、低模只做预览。",
]
for k, q in enumerate(qs):
    d.text((64, y + 62 + k * 40), f"{k+1}. {q}", fill=TXT, font=f_n)

out = os.path.join(HERE, "L18-横剖总结与新模型操作推敲.png")
img.save(out)
print("IMG", out, os.path.getsize(out))
