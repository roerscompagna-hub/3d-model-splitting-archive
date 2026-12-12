"""生成「怎么分别 / 怎么打印」的一页纸实物。

产出：
- parts_id_sheet.png / .pdf   A4 300dpi 识别图（彩色正/侧视图 + 14 件对照表 + 装配警告）
- print_worksheet.csv / .md   打印作业单（14 行，朝向/支撑/耗材上界/风险）
- print_data.json             供离线手册复用的结构化数据（数字现场取，不硬编码）
- mesh_preview.npz            14 件简化网格，供 3D 手册内联

口径：
- 「屏幕类别色」= L8 查看器 golden-angle HSV 调色板，与你截图里的彩虹色一致，仅用于区分类别。
- 「建议耗材色」= manifest.json 的 rgb，按角色语义给的人工映射，是打印配色建议。
- 装配数字全部来自 assembly_check.json 现场实测；接缝条数来自 costfield_validity.json。
"""
import os, json, csv, colorsys, time
import numpy as np
import trimesh
import fast_simplification
from PIL import Image, ImageDraw, ImageFont

ROOT = r"<LOCAL_PATH>"
SRC = os.path.join(ROOT, "04-分件结构分析", "parts_struct")
OUT = os.path.join(ROOT, "11-分件打印交付包")
L9 = os.path.join(ROOT, "09-最小证伪实验")
F_REG, F_BOLD = "<LOCAL_PATH>", "<LOCAL_PATH>"
PLA_G_CM3 = 1.24  # PLA 密度；只用于算 100% 实心的材料上界

t0 = time.time()
man = json.load(open(os.path.join(SRC, "manifest.json"), encoding="utf-8"))
chk = json.load(open(os.path.join(OUT, "assembly_check.json"), encoding="utf-8"))
gt = json.load(open(os.path.join(L9, "costfield_validity.json"), encoding="utf-8"))["ground_truth"]
parts = man["parts"]
K = len(parts)
keys = [p["file"][5:-4] for p in parts]

# 与 L8 查看器完全相同的类别可区分色
palette = []
for i in range(K):
    h = (i * 0.618033988749895 + 0.07) % 1.0
    r, g, b = colorsys.hsv_to_rgb(h, 0.58 if i % 2 else 0.72, 0.94)
    palette.append((round(float(r), 3), round(float(g), 3), round(float(b), 3)))

# 人工语义映射：manifest rgb 对应的常见 PLA 色名（不是数据，是建议）
FIL = ["珠光白 / 浅灰白", "金黄", "肉色 / 肤色", "紫罗兰", "紫罗兰",
       "浅灰白", "天蓝", "驼色 / 浅棕", "薄荷绿", "米黄",
       "淡紫", "灰蓝", "深灰蓝", "粉红"]


def font(sz, bold=False):
    return ImageFont.truetype(F_BOLD if bold else F_REG, sz, index=0)


def rgb8(c):
    return tuple(max(0, min(255, int(round(v * 255)))) for v in c)


# ---------- 1. 简化预览网格（供本页渲染与 3D 手册共用） ----------
VV, FF, PP = [], [], []
for i, p in enumerate(parts):
    m = trimesh.load(os.path.join(SRC, p["file"]))
    v = np.ascontiguousarray(m.vertices, dtype=np.float32)
    f = np.ascontiguousarray(m.faces, dtype=np.int32)
    target = min(2600, max(400, len(f) // 2))
    if len(f) > target:
        v, f = fast_simplification.simplify(v, f, target_count=target)
    off = sum(len(x) for x in VV)
    VV.append(np.asarray(v, np.float32))
    FF.append(np.asarray(f, np.int32) + off)
    PP.append(np.full(len(f), i, np.uint8))
PV = np.vstack(VV).astype(np.float32)
PF = np.vstack(FF).astype(np.int32)
PPID = np.concatenate(PP)
np.savez_compressed(os.path.join(OUT, "mesh_preview.npz"),
                    verts=PV, faces=PF, pid=PPID)
print(f"[mesh] preview(STL薄壳) faces={len(PF)} verts={len(PV)}", flush=True)

# 2D 识别图要用【单层原始标签网格】——与用户截图（L8 查看器）同源。
# 不能用上面的 STL：14 件各自加厚 1.2mm 后在分界面互相穿插，
# 深度测试会交替选中相邻件的壳面，渲染成彩色马赛克（那是内侵的真实后果，不是分类着色）。
zl = np.load(os.path.join(SRC, "_labels.npz"), allow_pickle=True)
V = np.asarray(zl["verts"], np.float32)
F = np.asarray(zl["faces"], np.int32)
CLRID = np.asarray(zl["lab"], np.uint8)
TRI = V[F]
N = np.cross(TRI[:, 1] - TRI[:, 0], TRI[:, 2] - TRI[:, 0])
N /= (np.linalg.norm(N, axis=1, keepdims=True) + 1e-9)
CEN = TRI.mean(axis=1)
LIGHT = np.array([-0.35, -0.65, 0.68], np.float64)
LIGHT /= np.linalg.norm(LIGHT)
SHADE = np.clip(0.46 + 0.54 * np.abs(N @ LIGHT), 0.34, 1.0)


def render_view(w, h, view, labels=False):
    """逐像素 z-buffer 正交投影。

    这些零件是 1.2mm 薄壳（内外两层），用「面质心深度排序」的画家算法会把
    内层三角形错盖到外层前面，出现彩色马赛克。改为按顶点插值深度做遮挡测试。
    front 从 -Y 看，side 从 +X 看；depth 越小越靠近相机。
    """
    # 不做背面剔除：原始标签网格存在绕序不一致，按法向剔除会漏掉一部分
    # 外表面、露出后方不同标签的面（侧面视角会出现彩色条纹）。
    # 全部三角面参与深度测试，最靠前的自然胜出。
    if view == "front":
        uid, did = 0, 1
        uall = V[:, 0]
    else:
        uid, did = 1, 0
        uall = V[:, 1]
    vvis = np.ones(len(F), bool)
    vall = V[:, 2]
    umin, umax, vmin, vmax = uall.min(), uall.max(), vall.min(), vall.max()
    sc = min((w - 70) / (umax - umin), (h - 70) / (vmax - vmin))
    ox = (w - (umax - umin) * sc) / 2
    oy = (h - (vmax - vmin) * sc) / 2

    def px(x):
        return (x - umin) * sc + ox

    def py(z):
        return h - ((z - vmin) * sc + oy)

    zbuf = np.full((h, w), np.inf, np.float32)
    cbuf = np.zeros((h, w, 3), np.uint8)
    cbuf[:] = np.array([20, 23, 30], np.uint8)
    P2 = np.empty((len(F), 3, 2), np.float64)
    P2[:, :, 0] = px(TRI[:, :, uid])
    P2[:, :, 1] = py(TRI[:, :, 2])
    DPT = TRI[:, :, did].astype(np.float64) if view == "front" else -TRI[:, :, did]

    for j in np.flatnonzero(vvis):
        (x0, y0), (x1, y1), (x2, y2) = P2[j]
        minx, maxx = max(0, int(np.floor(min(x0, x1, x2)))), min(w - 1, int(np.ceil(max(x0, x1, x2))))
        miny, maxy = max(0, int(np.floor(min(y0, y1, y2)))), min(h - 1, int(np.ceil(max(y0, y1, y2))))
        if maxx < minx or maxy < miny:
            continue
        gx, gy = np.meshgrid(np.arange(minx, maxx + 1), np.arange(miny, maxy + 1))
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-9:
            continue
        w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
        w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not inside.any():
            continue
        d = w0 * DPT[j, 0] + w1 * DPT[j, 1] + w2 * DPT[j, 2]
        zs = zbuf[miny:maxy + 1, minx:maxx + 1]
        m = inside & (d < zs)
        if not m.any():
            continue
        zs[m] = d[m]
        c = palette[int(CLRID[j])]
        col = np.array([max(0, min(255, int(255 * c[k] * SHADE[j]))) for k in range(3)], np.uint8)
        cbuf[miny:maxy + 1, minx:maxx + 1][m] = col

    im = Image.fromarray(cbuf, "RGB")
    D = ImageDraw.Draw(im)
    D.text((16, 12), "正面" if view == "front" else "侧面", fill=(190, 198, 214), font=font(24, True))
    if labels:
        # 头盔/头发、武器/手臂的质心几乎重合：做碰撞避让并画引线回原位置
        boxes, offs = [], [(0, 0), (0, -48), (0, 48), (-56, 0), (56, 0),
                           (-56, -48), (56, -48), (-56, 48), (56, 48),
                           (0, -96), (0, 96), (-112, 0), (112, 0), (0, -144), (0, 144)]
        for i in range(K):
            sel = CLRID == i
            if not sel.any():
                continue
            c = CEN[sel].mean(axis=0)
            ax, ay = px(c[uid]), py(c[2])
            xx, yy = ax, ay
            for dx, dy in offs:
                r = (ax + dx - 22, ay + dy - 17, ax + dx + 22, ay + dy + 17)
                if not any(r[0] < b[2] and r[2] > b[0] and r[1] < b[3] and r[3] > b[1]
                           for b in boxes):
                    xx, yy = ax + dx, ay + dy
                    boxes.append(r)
                    break
            else:
                boxes.append((xx - 22, yy - 17, xx + 22, yy + 17))
            if abs(xx - ax) + abs(yy - ay) > 20:
                D.line([(ax, ay), (xx, yy)], fill=rgb8(palette[i]), width=2)
            tag = f"{i:02d}"
            D.rounded_rectangle([xx - 22, yy - 17, xx + 22, yy + 17], radius=8,
                                fill=(16, 18, 24), outline=rgb8(palette[i]), width=2)
            bb = D.textbbox((0, 0), tag, font=font(21, True))
            D.text((xx - (bb[2] - bb[0]) / 2, yy - (bb[3] - bb[1]) / 2 - 2),
                   tag, fill=(245, 247, 252), font=font(21, True))
    return im


# ---------- 2. 结构化作业单数据 ----------
rows = []
for i, p in enumerate(parts):
    k = keys[i]
    d = chk["parts"][k]
    vol = d["volume_cm3"]
    down = d["down_area_frac"]
    minext = d["min_extent_mm"]
    nb = chk["neighbors"].get(k, [])
    if vol < 0.10 or minext < 8:
        risk = "高"
    elif minext < 16 or down < 0.02:
        risk = "中"
    else:
        risk = "低"
    rows.append(dict(
        idx=i, key=k, cn=p["cn"], en=p["name"], file=p["file"],
        faces=int(d["faces"]), shells=int(d["shells"]),
        extents_mm=d["extents_mm"], min_extent_mm=minext,
        volume_cm3=vol, mass_upper_g=round(vol * PLA_G_CM3, 2),
        down_area_frac=down,
        placement="可直接平放" if down >= 0.10 else "需底筏 / 支撑",
        risk=risk, filament=FIL[i],
        screen_rgb=[round(x, 3) for x in palette[i]],
        filament_rgb=[round(x, 3) for x in p["rgb"]],
        n_neighbors=len(nb), neighbors=nb))

summary = chk["summary"]
data = dict(
    generated="2026-11-06", src=SRC, wall_mm=chk["wall_mm"], n_parts=K,
    total_height_mm=chk["total_height_mm"], total_volume_cm3=chk["total_volume_cm3"],
    seam_edges=gt["seam_edges"], seam_frac=gt["seam_frac"], dual_edges=gt["dual_edges"],
    pla_g_cm3=PLA_G_CM3, rows=rows, summary=summary, verdict=chk["verdict"],
    caveats=chk["caveats"] + [
        "屏幕类别色是 L8 查看器的 golden-angle HSV 调色板，仅用于区分类别，不是打印配色",
        "建议耗材色为按角色语义做的人工映射，非实测颜色",
        "克数是按 100% 实心 PLA 密度算的材料上界，FDM 实际用量取决于填充率/壁厚/支撑",
        "朝向判据：朝下面积占比 ≥10% 记为可平放，否则建议底筏/支撑；未做自动摆放优化"])
json.dump(data, open(os.path.join(OUT, "print_data.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

# ---------- 3. CSV / MD 作业单 ----------
cols = ["编号", "中文名", "英文 id", "文件", "三角面", "壳体数", "尺寸mm(X×Y×Z)",
        "最小边长mm", "体积cm³", "材料上界g", "朝下面积占比", "摆放建议", "风险",
        "建议耗材色", "邻接件数", "邻接件", "屏幕类别色RGB", "耗材色RGB"]
with open(os.path.join(OUT, "print_worksheet.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(cols)
    for r in rows:
        w.writerow([f"{r['idx']:02d}", r["cn"], r["en"], r["file"], r["faces"], r["shells"],
                    "×".join(f"{x:.1f}" for x in r["extents_mm"]), r["min_extent_mm"],
                    r["volume_cm3"], r["mass_upper_g"], r["down_area_frac"],
                    r["placement"], r["risk"], r["filament"], r["n_neighbors"],
                    " ".join(r["neighbors"]),
                    ",".join(f"{x:.2f}" for x in r["screen_rgb"]),
                    ",".join(f"{x:.2f}" for x in r["filament_rgb"])])

md = [
    "# 宇航员公仔 · 14 件打印作业单", "",
    f"- 源数据：`{SRC}`；总高 {chk['total_height_mm']} mm，合计体积 {chk['total_volume_cm3']} cm³，壁厚 {chk['wall_mm']} mm 薄壳。",
    f"- 材料上界按 100% 实心 PLA（密度 {PLA_G_CM3} g/cm³）计算，**不是实际用量**；FDM 需按填充率、壁厚、支撑另算。",
    f"- 摆放判据：朝下（法向 z < −0.9）面积占比 ≥10% 记为可平放，否则建议底筏 / 支撑。14 件里仅 "
    f"{sum(r['placement'] == '可直接平放' for r in rows)} 件达标。", "",
    "| # | 部件 | 文件 | 尺寸 mm | 体积 cm³ | 材料上界 g | 摆放 | 风险 | 建议耗材色 | 邻接 |",
    "|---|---|---|---|---:|---:|---|---|---|---:|",
]
for r in rows:
    md.append(f"| {r['idx']:02d} | {r['cn']} | `{r['file']}` | "
              f"{'×'.join(f'{x:.1f}' for x in r['extents_mm'])} | {r['volume_cm3']:.2f} | "
              f"{r['mass_upper_g']:.2f} | {r['placement']} | {r['risk']} | {r['filament']} | "
              f"{r['n_neighbors']} |")
md += [
    "", "## 打印前必读", "",
    f"1. **1:1 打印会装不上**：{summary['n_touch_pairs']} 对贴合分界面中位间隙仅 "
    f"{summary['median_seam_gap_mm']} mm，{summary['n_intruding_pairs']} 对存在内侵（最大 "
    f"{summary['max_intrusion']} mm）。这些件是从同一张连续表面按标签切开、各自原地加厚得到的，配合面零公差。",
    "2. 要能装配：在分件阶段给配合面做**单侧 0.15~0.25 mm 偏置**（缩一件或放另一件），并补定位榫与装配顺序；"
    "本交付包未修改任何原始 STL。",
    f"3. 全部 {K} 件水密、无非流形边，可切片；但壁厚仅 {chk['wall_mm']} mm，建议 0.4 mm 喷嘴下至少 3 条外壁，"
    "小件（眼睛 / 背包）低于 0.1 cm³，注意最小特征与支撑拆除。",
    "4. 屏幕截图里的彩虹色是**类别区分色**，与「建议耗材色」不是一回事；分色 3MF 用的是后者。", "",
    "## 口径限定", "",
] + [f"- {c}" for c in data["caveats"]]
open(os.path.join(OUT, "print_worksheet.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")

# ---------- 4. A4 一页纸识别图 ----------
W, H = 2480, 3508
BG = (24, 27, 34)
CARD = (32, 36, 45)
FG = (238, 241, 248)
MUTED = (155, 164, 182)
CYAN = (86, 214, 224)
ORANGE = (255, 178, 84)
RED = (242, 96, 96)
GREEN = (108, 216, 154)
GRID = (58, 64, 76)
im = Image.new("RGB", (W, H), BG)
D = ImageDraw.Draw(im)

D.text((100, 58), "宇航员公仔 · 14 件分件识别图", fill=FG, font=font(76, True))
D.text((102, 158), "「这张图是什么意思 / 14 件怎么分别 / 要怎么打印」一页纸对照  ·  A4 可直接打印",
       fill=MUTED, font=font(32))

# 上半：两视图
VW, VH = 545, 1230
front = render_view(VW, VH, "front", labels=True)
side = render_view(VW, VH, "side", labels=False)
im.paste(front, (100, 260))
im.paste(side, (665, 260))
D.rectangle([100, 260, 100 + VW, 260 + VH], outline=GRID, width=2)
D.rectangle([665, 260, 665 + VW, 260 + VH], outline=GRID, width=2)

# 上半右：解释卡
X, Y, CW = 1280, 260, 1100
D.rounded_rectangle([X, Y, X + CW, Y + VH], radius=14, fill=CARD, outline=GRID, width=2)
D.text((X + 34, Y + 26), "你截图里看到的是什么", fill=FG, font=font(40, True))
yy = Y + 94


def para(lines, color=FG, sz=27, gap=41):
    global yy
    for ln in lines:
        D.text((X + 34, yy), ln, fill=color, font=font(sz))
        yy += gap


para(["彩色块 = 9 万面上的 14 类语义部件标签。",
      "由高度带 / 前后 / 凸出深度规则生成，",
      "不是设计师手绘的藏缝。"])
yy += 16
para(["青色锯齿线 = 相邻三角面标签不同的共享边，",
      f"共 {gt['seam_edges']:,} 条 / 占 {gt['seam_frac']:.2%}。它沿网格边走，",
      "所以呈锯齿；是标签推导的边界，不是切割路径。"], color=CYAN)
yy += 16
para(["彩虹色只用来区分类别；建议打印耗材色",
      "见下表右列，两套颜色不是一回事。"], color=ORANGE)
yy += 20

# 网格 + 锯齿线示意小图
sx, sy = X + 40, yy + 6
D.text((sx, sy), "为什么是锯齿：标签边界贴着三角网格边", fill=MUTED, font=font(25))
gx, gy = sx + 4, sy + 48
cell = 46
for r in range(4):
    for c in range(8):
        x0, y0 = gx + c * cell, gy + r * cell
        D.line([(x0, y0), (x0 + cell, y0), (x0 + cell, y0 + cell), (x0, y0 + cell), (x0, y0)],
               fill=(76, 84, 98), width=1)
        D.line([(x0, y0), (x0 + cell, y0 + cell)], fill=(76, 84, 98), width=1)
        D.polygon([(x0 + 4, y0 + 4), (x0 + cell - 4, y0 + 4), (x0 + cell - 4, y0 + cell - 4)],
                  fill=(96, 74, 58) if c > 3 else (54, 68, 88))
# 沿三角网格边走的锯齿边界（特意压暗两类配色，让青线突出）
bx = gx + 4 * cell
path = [(bx, gy)]
for r in range(4):
    y0 = gy + r * cell
    path += [(bx + cell, y0 + cell), (bx, y0 + cell)]
D.line(path, fill=CYAN, width=7)
D.ellipse([bx - 6, gy - 6, bx + 6, gy + 6], fill=CYAN)
D.ellipse([bx - 6, gy + 4 * cell - 6, bx + 6, gy + 4 * cell + 6], fill=CYAN)
D.text((gx, gy + 4 * cell + 18), "左：躯干类   右：脸类   |   青线 = 两类之间的对偶边",
       fill=MUTED, font=font(24))
yy = gy + 4 * cell + 74

# 装配实测卡
D.rounded_rectangle([X + 34, yy, X + CW - 34, yy + 268], radius=10,
                    fill=(42, 34, 26), outline=(122, 90, 42), width=2)
D.text((X + 54, yy + 18), "装配实测（assembly_check.json）", fill=ORANGE, font=font(30, True))
for j, ln in enumerate([
    f"贴合分界面 {summary['n_touch_pairs']} 对 · 中位间隙 {summary['median_seam_gap_mm']} mm",
    f"内侵 {summary['n_intruding_pairs']} 对 · 最大内侵 {summary['max_intrusion']} mm",
    "→ 1:1 打印会顶死：配合面是零公差甚至互相穿插。",
    "→ 要能装：单侧偏置 0.15~0.25 mm + 定位榫 + 装配顺序。",
]):
    D.text((X + 54, yy + 66 + j * 46), ln,
           fill=RED if j >= 2 else FG, font=font(26, j >= 2))

# 表格
TY = 1560
D.text((100, TY), "14 件对照表  ·  屏幕上按编号找色块，打印时按右列配色备料", fill=FG, font=font(38, True))
HY = TY + 62
COLS = [("编号 / 两色对照", 220), ("部件", 170), ("英文 id", 210), ("三角面", 160),
        ("尺寸 mm (X×Y×Z)", 320), ("体积 cm³", 160), ("材料上界 g", 180),
        ("建议耗材色", 230), ("摆放 / 支撑", 330), ("邻接", 110)]
xs, acc = [], 100
for nm, w in COLS:
    xs.append(acc)
    acc += w
D.rectangle([100, HY, acc, HY + 74], fill=(44, 50, 62))
for (nm, w), x in zip(COLS, xs):
    D.text((x + 12, HY + 20), nm, fill=FG, font=font(26, True))
RH = 88
for i, r in enumerate(rows):
    y = HY + 74 + i * RH
    if i % 2 == 0:
        D.rectangle([100, y, acc, y + RH], fill=(30, 34, 42))
    D.line([(100, y + RH), (acc, y + RH)], fill=GRID, width=1)
    # 两色块
    D.rectangle([xs[0] + 12, y + 22, xs[0] + 52, y + 62], fill=rgb8(r["screen_rgb"]))
    D.rectangle([xs[0] + 58, y + 22, xs[0] + 98, y + 62], fill=rgb8(r["filament_rgb"]))
    D.text((xs[0] + 108, y + 26), f"{i:02d}", fill=FG, font=font(30, True))
    D.text((xs[0] + 108, y + 60), "屏/料", fill=MUTED, font=font(18))
    cells = [r["cn"], r["en"], f"{r['faces']:,}",
             "×".join(f"{x:.0f}" for x in r["extents_mm"]),
             f"{r['volume_cm3']:.2f}", f"{r['mass_upper_g']:.2f}",
             r["filament"], r["placement"], str(r["n_neighbors"])]
    for (nm, w), x, val in zip(COLS[1:], xs[1:], cells):
        cc = FG
        if nm == "摆放 / 支撑":
            cc = GREEN if val == "可直接平放" else ORANGE
        D.text((x + 12, y + 28), val, fill=cc, font=font(26))

# 底部指引
BY = HY + 74 + K * RH + 40
D.rectangle([100, BY, W - 100, BY + 3], fill=GRID)
D.text((100, BY + 22), "打印作业指引", fill=FG, font=font(38, True))
guide = [
    ("材料", f"PLA 密度按 {PLA_G_CM3} g/cm³ 估算；「材料上界 g」= 体积 × 密度，按 100% 实心计，"
             "实际 FDM 用量取决于填充率 / 壁厚 / 支撑，务必另算。"),
    ("切片", f"全部 {K} 件水密、无非流形边，可直接切片；壁厚仅 {chk['wall_mm']} mm，"
             "0.4 mm 喷嘴建议 ≥3 条外壁。小件（眼睛 / 背包 < 0.1 cm³）注意最小特征与支撑拆除。"),
    ("摆放", f"朝下面积占比 ≥10% 才算可平放，14 件中仅 "
             f"{sum(r['placement'] == '可直接平放' for r in rows)} 件达标；其余建议底筏 / 支撑。"
             "本表未做自动摆放优化。"),
    ("装配", "零公差是这套分件的硬伤：分件阶段给配合面做单侧 0.15~0.25 mm 偏置并补定位榫，"
             "再按邻接件数安排装配顺序。本交付包不修改任何原始 STL。"),
]
yy = BY + 82
for tag, txt in guide:
    D.rounded_rectangle([100, yy + 2, 210, yy + 44], radius=6, fill=(52, 60, 76))
    D.text((118, yy + 8), tag, fill=CYAN, font=font(25, True))
    # 简单折行
    line, lines = "", []
    for ch in txt:
        line += ch
        if D.textlength(line, font=font(25)) > W - 200 - 140:
            lines.append(line)
            line = ""
    if line:
        lines.append(line)
    for j, ln in enumerate(lines[:2]):
        D.text((230, yy + 6 + j * 36), ln, fill=FG, font=font(25))
    yy += max(64, 36 * len(lines[:2]) + 18)

D.text((100, H - 96),
       "屏幕类别色 = golden-angle HSV（与截图一致，仅区分用） · 建议耗材色 = manifest rgb 的人工语义映射 · "
       "所有几何数字现场实测自 STL 与 JSON", fill=MUTED, font=font(23))
D.text((100, H - 58), "详见 print_worksheet.md / .csv、assembly_check.json、离线 3D 手册 print_manual.html",
       fill=CYAN, font=font(23))

png = os.path.join(OUT, "parts_id_sheet.png")
im.save(png, optimize=True)
im.convert("RGB").save(os.path.join(OUT, "parts_id_sheet.pdf"), "PDF", resolution=300.0)
print(f"[sheet] {png}  ({W}×{H}, {time.time()-t0:.1f}s)")
print("交付：parts_id_sheet.png/.pdf, print_worksheet.csv/.md, print_data.json, mesh_preview.npz")
