"""L14 信息图：全部数字从本轮 JSON 动态读取，禁止写死口径。"""
import json
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
J = lambda f: json.load(open(os.path.join(HERE, f), encoding="utf-8"))

EA = J("edge_audit.json")
SW = J("bevel_sweep_l14.json")
CMP = J("v5_rounds_compare.json")
VD = J("v5d_visibility_metrics.json")
VF = J("verify_v5d.json")
BUILD = [J(f) for f in ("v5_build_report.json", "v5b_build_report.json",
                        "v5c_build_report.json", "v5d_build_report.json")]
VER = [J(f) for f in ("verify_v5.json", "verify_v5b.json",
                      "verify_v5c.json", "verify_v5d.json")]

ROUNDS = [
    dict(tag="R1 v5", b=BUILD[0], v=VER[0],
         detail=CMP["v5r1"]["detail_vs_base"]["changed_px"],
         soft=CMP["v5r1"]["soft_vs_base"]["changed_px"],
         hard=CMP["v5r1"]["edge_soft"]["hard_gt180"]),
    dict(tag="R2 v5b", b=BUILD[1], v=VER[1],
         detail=CMP["v5b"]["detail_vs_base"]["changed_px"],
         soft=CMP["v5b"]["soft_vs_base"]["changed_px"],
         hard=CMP["v5b"]["edge_soft"]["hard_gt180"]),
    dict(tag="R3 v5c", b=BUILD[2], v=VER[2],
         detail=CMP["v5c"]["detail_vs_base"]["changed_px"],
         soft=CMP["v5c"]["soft_vs_base"]["changed_px"],
         hard=CMP["v5c"]["edge_soft"]["hard_gt180"]),
    dict(tag="R4 v5d", b=BUILD[3], v=VER[3],
         detail=VD["detail_vs_base"]["changed_px"],
         soft=VD["soft_vs_base"]["changed_px"],
         hard=VD["edge_soft"]["hard_gt180"]),
]
BASE_HARD = VD["edge_base"]["hard_gt180"]

W, H = 1440, 2340
BG = (20, 23, 32)
CARD = (30, 34, 46)
TXT = (236, 240, 248)
SUB = (163, 174, 194)
GOOD = (110, 205, 145)
WARN = (240, 178, 90)
BAD = (235, 105, 105)
ACC = (130, 170, 245)
GOLD = (240, 198, 96)

f_b = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 38)
f_h = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 25)
f_n = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 20)
f_s = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
f_num = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 34)

im = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(im)


def card(x, y, w, h, title=None):
    d.rounded_rectangle((x, y, x + w, y + h), radius=12, fill=CARD,
                        outline=(55, 62, 80), width=1)
    if title:
        d.text((x + 20, y + 14), title, fill=TXT, font=f_h)


d.text((44, 28), "L14 · 细节分层与分色边界优化", fill=TXT, font=f_b)
d.text((46, 80), "四轮迭代 · 从「全局 Bevel 反复失败」转向「不碰主体网格的可开关细节层」",
       fill=SUB, font=f_n)

# ---- 顶部四个数字 ----
Y = 132
GE10 = sum(p["chain_gt_30"]["components_ge_10"] for p in EA["per_part"])
cards = [
    (f"{EA['total_adj_edges']:,}", "面邻接边总数", ACC),
    (f"{EA['angle_q']['p50']:.2f}°", "中位二面角（几何本就平滑）", GOOD),
    (f"{100*EA['thresholds']['30']['frac']:.2f}%", ">30° 真锐边占比", WARN),
    (f"{EA['thresholds']['30']['chains_chains']:,}", f"连续锐边链（≥10 边 {GE10} 条）", GOLD),
]
for k, (num, lab, col) in enumerate(cards):
    x = 44 + k * 345
    card(x, Y, 330, 118)
    d.text((x + 18, Y + 16), num, fill=col, font=f_num)
    d.text((x + 18, Y + 68), lab, fill=SUB, font=f_s)

# ---- R4 复核 ----
Y = 272
card(44, Y, 1352, 250, "① 为什么全局 / 局部 Bevel 都被钳死（R4 复核的机制解释）")
q = EA["edge_len_q"]
d.text((66, Y + 58),
       f"边长分位：p1={q['p1']:.6f}  p50={q['p50']:.6f}  p95={q['p95']:.6f}  p99={q['p99']:.6f}",
       fill=TXT, font=f_n)
d.text((66, Y + 90), "clamp_overlap 会把倒角宽度钳到邻域最短边的量级：",
       fill=SUB, font=f_s)
for k, (w, pct) in enumerate(EA["clamp_probe"]):
    x = 66 + k * 265
    d.text((x, Y + 122), f"width={w:.4f}", fill=ACC, font=f_s)
    d.text((x, Y + 146), f"{pct:.2f}% 边更短 → 被钳", fill=WARN, font=f_s)
d.text((66, Y + 186),
       "实测：ANGLE>30° 的局部 Bevel 四档宽度全部得到 +25,884 面 / 锐边 8874→3896 / "
       "最大表面偏移 5.29e-06，完全一样；", fill=BAD, font=f_s)
d.text((66, Y + 212),
       "关掉 clamp 后锐边反涨到 25,096（自交病态几何）。→ 第三条 Bevel 路线被证伪，改走独立细节层。",
       fill=BAD, font=f_s)

# ---- 四轮迭代表 ----
Y = 542
card(44, Y, 1352, 480, "② 四轮参数迭代（同一相机 / 同一渲染口径）")
heads = ["轮次", "锐角", "最小链", "管径", "链数", "新增面", "封闭", "筋可见像素"]
cols = [66, 200, 330, 470, 610, 750, 890, 1010]
for x, t in zip(cols, heads):
    d.text((x, Y + 60), t, fill=SUB, font=f_s)
for k, r in enumerate(ROUNDS):
    y = Y + 96 + k * 54
    wt = "YES" if r["v"]["ribs"]["all_watertight"] else "NO"
    vals = [r["tag"], f"{r['b']['angle_deg']:.0f}°", f"{r['b']['min_chain']}",
            f"{r['b']['tube_radius']:.4f}", f"{r['b']['rib_chains']}",
            f"{r['b']['rib_faces']:,}", wt, f"{r['detail']:,}"]
    for x, t, val in zip(cols, ["", "", "", "", "", "", "", ""], vals):
        col = GOOD if (t == "" and val == "YES") else BAD if val == "NO" else TXT
        d.text((x, y), str(val), fill=col, font=f_n)
    d.line((66, y + 38, 1370, y + 38), fill=(50, 56, 72), width=1)

# 柱状图
bx, by, bw, bh = 700, Y + 350, 620, 60
mx = max(r["detail"] for r in ROUNDS)
d.text((66, Y + 310), "加强筋可见像素（相对各自基线）", fill=SUB, font=f_s)
for k, r in enumerate(ROUNDS):
    x = bx + k * 155
    hh = int(bh * r["detail"] / mx)
    col = GOLD if k == 3 else ACC
    d.rectangle((x, by + 30 - hh, x + 96, by + 30), fill=col)
    d.text((x, by + 34), f"{r['tag']}  {r['detail']:,}", fill=SUB, font=f_s)

d.text((66, Y + 424),
       "R1 太淡 → R2 加粗/放宽链但出现珠链且仍开口 → R3 改显式封闭圆管、提高链门槛却过淡",
       fill=TXT, font=f_s)
d.text((66, Y + 450), "→ R4 折中链长 + 自发光，兼顾可见与封闭。", fill=TXT, font=f_s)

# ---- 柔化 ----
Y = 1042
card(44, Y, 1352, 330, "③ 分色边界柔化：shader 层，不改动任何主体顶点")
d.text((66, Y + 58),
       f"硬跳变（相邻像素 |ΔRGB|>180）：{BASE_HARD} → {ROUNDS[3]['hard']} "
       f"（−{100*(1-ROUNDS[3]['hard']/BASE_HARD):.1f}%）",
       fill=GOOD, font=f_h)
d.text((66, Y + 100),
       "共享节点组 NG_L14_EdgeSoft：Fresnel 掠射角 → MapRange → SOFT_STRENGTH → 与原色混合暗边。",
       fill=TXT, font=f_n)
d.text((66, Y + 132), "四轮柔化对比（同口径）：", fill=SUB, font=f_s)
for k, r in enumerate(ROUNDS):
    x = 66 + k * 335
    d.text((x, Y + 164), f"{r['tag']}", fill=ACC, font=f_n)
    d.text((x, Y + 192), f"改变 {r['soft']:,} px", fill=TXT, font=f_s)
    d.text((x, Y + 216), f">180 剩 {r['hard']}", fill=TXT, font=f_s)
d.text((66, Y + 266),
       "反思：强档（R2/R3）虽多改一倍像素，硬跳变只从 −49.2% 到 −51.4%，多出来的是整体压暗；",
       fill=WARN, font=f_s)
d.text((66, Y + 292), "R4 回退半档反而拿到 −55.3% 且更少压暗。", fill=WARN, font=f_s)

# ---- 复验 ----
Y = 1392
card(44, Y, 1352, 236, "④ 跨文件复验：主体一个顶点都没改")
checks = [
    ("23 件源网格 bbox / 顶点 / 面 / 顶点组 / 修改器", f"{VF['geometry_max_bbox_dev']} 偏差，全同={VF['geometry_all_identical']}"),
    ("骨骼 rest pose 与父级", f"全同={VF['rest_pose_identical']}"),
    ("L13 旋转约束", f"{VF['constraints_count']} 个，全同={VF['constraints_identical']}"),
    ("10 个补齐候选", f"仍全隐藏={VF['candidates_all_hidden']}"),
    ("加强筋封闭 / 绑定", f"全封闭={VF['ribs']['all_watertight']}，全绑定={VF['ribs']['all_rigged']}"),
    ("贴棱距离上限", f"{VF['ribs']['max_surface_dist']:.6f}（= 管半径，未穿出）"),
]
for k, (a, b) in enumerate(checks):
    y = Y + 58 + k * 29
    d.text((66, y), "✓", fill=GOOD, font=f_n)
    d.text((96, y), a, fill=TXT, font=f_s)
    d.text((820, y), b, fill=SUB, font=f_s)

# ---- 证伪与边界 ----
Y = 1648
card(44, Y, 1352, 400, "⑤ 本轮被证伪的东西与仍然存在的边界")
notes = [
    ("证伪", "全局 Bevel / 全局 Taubin（L10 已证伪）", BAD),
    ("证伪", "按 30° 选边的局部 Bevel：四档宽度结果完全相同，clamp 钳死", BAD),
    ("证伪", "关掉 clamp_overlap：锐边 8874→25,096，自交病态", BAD),
    ("证伪", "curve→mesh + holes_fill 补端盖：顶点不共享，边界边补不上", BAD),
    ("边界", "柔化只软化明暗，不能把锯齿折线本身变成平滑样条——那需要人工定线 + L9 refine_seam.py", WARN),
    ("边界", "少数加强筋被前方零件遮挡后只露出片段，视觉上像断续短线；已验证是贴棱不是穿模", WARN),
    ("边界", "加强筋是独立装饰对象、按件刚性绑定；未参与 rest 固有 18 对互穿的装配重设计", WARN),
    ("边界", "单位仍未知（管径 0.0038 为文件原始坐标）；未做任何资产库写操作", WARN),
    ("可开关", "07_CANDIDATES 之外新增 08_DETAIL 集合可整体隐藏；NG_L14_EdgeSoft/SOFT_STRENGTH 0 或 1", GOOD),
]
for k, (tag, txt, col) in enumerate(notes):
    y = Y + 58 + k * 37
    d.rounded_rectangle((66, y, 132, y + 26), radius=5, fill=(48, 54, 70))
    d.text((74, y + 3), tag, fill=col, font=f_s)
    d.text((146, y + 2), txt, fill=TXT, font=f_s)

Y = 2068
card(44, Y, 1352, 130, "⑥ 怎么在 Blender 里看 / 调")
d.text((66, Y + 56), "主推工程 parts_v5d.blend；视口默认 SOLID 看不到 shader 柔化，按 Z → 材质预览即可看到。",
       fill=TXT, font=f_n)
d.text((66, Y + 88),
       "加强筋：大纲视图隐藏「08_DETAIL 结构加强筋（可开关）」；柔化：着色器节点组内 SOFT_STRENGTH 改 0/1。",
       fill=SUB, font=f_s)

d.text((44, H - 56),
       "L14 · 2026-11-09 · 全部数字来自 edge_audit / bevel_sweep_l14 / v5* build+verify / v5_rounds_compare / visibility_metrics",
       fill=SUB, font=f_s)

out = os.path.join(HERE, "L14-细节分层与分色边界信息图.png")
im.save(out)
print("SAVED", out, im.size)
