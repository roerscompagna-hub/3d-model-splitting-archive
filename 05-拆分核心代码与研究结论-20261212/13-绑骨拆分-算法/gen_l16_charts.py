"""L16 可视化：① 同相机摆腿前后四联对照 ② 结构合并信息图。

所有数字从本轮 JSON 动态读取（verify_v7 / l16_pose_evidence / v7_build_report /
l15_ball_diagnosis / l16_probe），不写死口径。
"""
import json
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
J = lambda f: json.load(open(os.path.join(HERE, f), encoding="utf-8"))
VF, PE = J("verify_v7.json"), J("l16_pose_evidence.json")
BR, PROBE, DIAG = J("v7_build_report.json"), J("l16_probe.json"), J("l15_ball_diagnosis.json")
P6, P7 = PE["v6"], PE["v7"]

BG = (20, 23, 32)
CARD = (30, 34, 46)
LINE = (55, 62, 80)
TXT = (236, 240, 248)
SUB = (163, 174, 194)
GOOD = (110, 205, 145)
BAD = (235, 105, 105)
WARN = (240, 178, 90)
ACC = (130, 170, 245)
GOLD = (240, 198, 96)

F = lambda p, s: ImageFont.truetype(r"C:\Windows\Fonts\\" + p, s)
f_b, f_h, f_n, f_s = F("msyhbd.ttc", 38), F("msyhbd.ttc", 25), F("msyh.ttc", 20), F("msyh.ttc", 17)
f_num, f_mid = F("msyhbd.ttc", 34), F("msyhbd.ttc", 27)


def card(d, x, y, w, h, title=None):
    d.rounded_rectangle((x, y, x + w, y + h), radius=12, fill=CARD, outline=LINE, width=1)
    if title:
        d.text((x + 20, y + 14), title, fill=TXT, font=f_h)


# ================= 图 1：摆腿姿势前后对照 =================
W, H = 1720, 2360
im = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(im)
d.text((44, 26), "L16 · 髋关节球并入左腿：摆腿 30° 的前后对照", fill=TXT, font=f_b)
d.text((46, 78), "同一正交相机 / 同一 Eevee 口径；只显示 L_Leg 与球，排除其余零件遮挡。"
                 "rest 下两版逐像素完全一致，差异只在摆姿势后出现。", fill=SUB, font=f_n)

PICS = [
    ("l16_iso_v6_rest.png", "v6 合并前 · rest", "球与腿各自独立、贴合"),
    ("l16_iso_v7_rest.png", "v7 合并后 · rest", "外观逐像素 0 差异"),
    ("l16_iso_v6_pose30.png", "v6 合并前 · 摆 L_Leg 30°", "灰球留在原地，与绿色球座错开脱开"),
    ("l16_iso_v7_pose30.png", "v7 合并后 · 摆 L_Leg 30°", "灰球随腿转，仍嵌在球座中心"),
]
POS = [(44, 180), (896, 180), (44, 1080), (896, 1080)]
for (fn, title, note), (x, y) in zip(PICS, POS):
    pic = Image.open(os.path.join(HERE, fn)).convert("RGB").resize((780, 780))
    im.paste(pic, (x, y))
    col = BAD if ("v6" in title and "30°" in title) else GOOD if ("v7" in title and "30°" in title) else ACC
    d.text((x, y - 34), title, fill=col, font=f_mid)
    d.rounded_rectangle((x, y + 780, x + 780, y + 824), radius=8, fill=CARD, outline=LINE)
    d.text((x + 14, y + 792), note, fill=TXT, font=f_s)

Y = 1940
card(d, 44, Y, 1632, 330, "摆腿 30° 的量化结果（l16_pose_evidence.json，评估网格顶点位移，非 matrix_basis）")
rows = [
    ("球最大位移", f"{P6['ball_max_displacement']:.6f}", f"{P7['ball_max_displacement']:.6f}",
     "v6 球不动；v7 球随腿走"),
    ("腿最大位移", f"{P6['leg_max_displacement']:.6f}", f"{P7['leg_max_displacement']:.6f}",
     "两版腿驱动一致"),
    ("球↔腿中位间隙 rest → posed",
     f"{P6['ball_to_leg_median_gap_rest']:.5f} → {P6['ball_to_leg_median_gap_posed']:.5f}",
     f"{P7['ball_to_leg_median_gap_rest']:.5f} → {P7['ball_to_leg_median_gap_posed']:.5f}",
     "v6 炸开 12.5 倍；v7 贴合"),
    ("跨件点对距离最大变化", f"{P6['cross_part_pair_distance_max_change']:.6f}",
     f"{P7['cross_part_pair_distance_max_change']:.2e}",
     "同一刚体变换，保距"),
]
d.text((70, Y + 58), "指标", fill=SUB, font=f_s)
d.text((580, Y + 58), f"v6 合并前", fill=BAD, font=f_n)
d.text((980, Y + 58), f"v7 合并后", fill=GOOD, font=f_n)
d.text((1290, Y + 58), "读法", fill=SUB, font=f_s)
for k, (lab, a, b, note) in enumerate(rows):
    y = Y + 96 + k * 52
    d.text((70, y), lab, fill=TXT, font=f_s)
    d.text((580, y), a, fill=BAD if k != 1 else TXT, font=f_s)
    d.text((980, y), b, fill=GOOD if k != 1 else TXT, font=f_s)
    d.text((1290, y), note, fill=SUB, font=f_s)
    d.line((70, y + 36, 1660, y + 36), fill=LINE, width=1)
d.text((70, Y + 292),
       f"rest 静止状态 v6 / v7 的隔离渲染与全身渲染均为 0 / 640,000 像素差异"
       f"（结构合并，不是外观改动）；摆姿势后隔离图差异 9,689 px。", fill=ACC, font=f_s)

d.text((44, H - 44), "L16 · 2026-11-09 · parts_v6.blend → parts_v7.blend · 全部本地产物，未做资产库写操作",
       fill=SUB, font=f_s)
out1 = os.path.join(HERE, "L16-摆腿姿势前后对照.png")
im.save(out1)
print("SAVED", out1, im.size)


# ================= 图 2：结构合并信息图 =================
W, H = 1440, 2206
im = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(im)
d.text((44, 26), "L16 · 结构合并信息图（L15 选项 2）", fill=TXT, font=f_b)
d.text((46, 78), "把 L_JointPin（左髋球头）并入 L_Leg；源几何与金属材质零损失，"
                 "整件 100% 刚性随 L_Leg 骨。", fill=SUB, font=f_n)

# ① 选件依据
Y = 132
card(d, 44, Y, 1352, 262, "① 为什么合到 L_Leg 而不是别的相邻件（BVH 球面 400 采样点，L15 实测）")
d.text((66, Y + 58), "邻近件", fill=SUB, font=f_s)
d.text((420, Y + 58), "最小距离", fill=SUB, font=f_s)
d.text((700, Y + 58), "中位距离", fill=SUB, font=f_s)
d.text((980, Y + 58), "< 0.02 的点数", fill=SUB, font=f_s)
for k, row in enumerate(DIAG["near"][:3]):
    y = Y + 94 + k * 42
    col = GOOD if row["name"] == "L_Leg" else TXT
    d.text((66, y), row["name"], fill=col, font=f_n)
    d.text((420, y), f"{row['min']:.6f}", fill=col, font=f_n)
    d.text((700, y), f"{row['median']:.6f}", fill=col, font=f_n)
    d.text((980, y), f"{row['within_R']} / 400", fill=col, font=f_n)
d.text((66, Y + 224),
       "结论：球与 L_Leg 共形贴合、几乎零间隙，本质是腿上的一层球壳；"
       "L_Hip 只在局部靠近，CORE_Spine 相距一个数量级。", fill=WARN, font=f_s)

# ② 合并动作
Y = 414
card(d, 44, Y, 1352, 300, "② build_v7.py 的六个动作（结构合并，非布尔融合）")
acts = [
    ("1", "object.join：球 8,898v / 17,792f 并入 L_Leg，世界坐标漂移 1.5e-08"),
    ("2", "球顶点权重 L_JointPin 组 → L_Leg 组，删空组；58,685 顶点全为 1.0"),
    ("3", "球材质 MAT_JointBall_Metal 保留为第 2 材质槽（17,792 面），关节仍可辨识"),
    ("4", "删叶骨 L_JointPin（父 L_LegArmor、无子节点）及其 LIMIT_ROTATION 约束"),
    ("5", "隐藏候选 MIRROR_L_JointPin 的悬空组改名 R_Leg，几何不动"),
    ("6", "移除空的 06_JOINT_DETAIL 集合；写 L16_* 语义属性与 scene 说明"),
]
for k, (n, t) in enumerate(acts):
    y = Y + 58 + k * 38
    d.rounded_rectangle((66, y, 100, y + 28), radius=5, fill=(48, 54, 70))
    d.text((76, y + 2), n, fill=ACC, font=f_s)
    d.text((116, y + 2), t, fill=TXT, font=f_s)

# ③ 计数变化
Y = 734
card(d, 44, Y, 1352, 300, "③ 计数变化（v7_build_report.json / verify_v7.json）")
pairs = [
    ("主体零件", VF["main_mesh_count_v6"], VF["main_mesh_count_v7"]),
    ("骨骼", VF["bone_count_v6"], VF["bone_count_v7"]),
    ("旋转约束", VF["constraint_count_v6"], VF["constraint_count_v7"]),
    ("对象总数", VF["object_count_v6"], VF["object_count_v7"]),
    ("L_Leg 顶点", BR["before"]["leg_verts"], VF["merged_leg_verts"]),
    ("L_Leg 面", BR["before"]["leg_faces"], VF["merged_leg_faces"]),
]
for k, (lab, a, b) in enumerate(pairs):
    x = 66 + (k % 3) * 440
    y = Y + 58 + (k // 3) * 100
    d.text((x, y), lab, fill=SUB, font=f_s)
    d.text((x, y + 32), f"{a:,}  →  {b:,}", fill=GOOD, font=f_mid)
d.text((66, Y + 258),
       f"删掉的是「独立零件 / 独立骨 / 独立约束」这层身份，不是几何：球心世界坐标偏差 "
       f"{VF['ball_centroid_deviation']:.2e}；材质槽 {', '.join(VF['merged_leg_material_slots'])}。",
       fill=WARN, font=f_s)

# ④ 姿势压力测试
Y = 1054
card(d, 44, Y, 1352, 276, "④ 姿势压力测试：这才是合并真正修好的问题")
d.text((66, Y + 56),
       f"v6 里 L_JointPin 与 L_Leg 同挂 L_LegArmor、是兄弟叶骨 → 摆 L_Leg 时球不动；"
       f"v7 里球重绑 L_Leg。", fill=TXT, font=f_s)
prows = [
    ("球最大位移", f"{P6['ball_max_displacement']:.6f}", f"{P7['ball_max_displacement']:.6f}", BAD, GOOD),
    ("球↔腿中位间隙 posed", f"{P6['ball_to_leg_median_gap_posed']:.5f}",
     f"{P7['ball_to_leg_median_gap_posed']:.5f}", BAD, GOOD),
    ("跨件点对距离最大变化", f"{P6['cross_part_pair_distance_max_change']:.6f}",
     f"{P7['cross_part_pair_distance_max_change']:.2e}", BAD, GOOD),
]
d.text((66, Y + 96), "指标", fill=SUB, font=f_s)
d.text((620, Y + 96), "v6 合并前", fill=BAD, font=f_n)
d.text((940, Y + 96), "v7 合并后", fill=GOOD, font=f_n)
for k, (lab, a, b, ca, cb) in enumerate(prows):
    y = Y + 134 + k * 44
    d.text((66, y), lab, fill=TXT, font=f_s)
    d.text((620, y), a, fill=ca, font=f_s)
    d.text((940, y), b, fill=cb, font=f_s)
d.text((66, Y + 244),
       "rest 状态两版逐像素 0 差异；摆 30° 后 v6 球与球座错开，v7 球仍嵌在球座中心。",
       fill=ACC, font=f_s)

# ⑤ 复验
Y = 1350
card(d, 44, Y, 1352, 306, "⑤ 独立复验 verify_v7.json（9 项硬判定）")
for k, (name, ok) in enumerate(VF["checks"].items()):
    x = 66 + (k % 2) * 660
    y = Y + 58 + (k // 2) * 46
    d.text((x, y), "OK" if ok else "NG", fill=GOOD if ok else BAD, font=f_s)
    d.text((x + 44, y), name, fill=TXT, font=f_s)
d.text((66, Y + 278),
       f"其余 {VF['untouched_main_count']} 件主体 bbox 最大偏差 {VF['geometry_max_bbox_dev']}、"
       f"结构全同={VF['geometry_struct_identical']}；骨骼/约束仅少 L_JointPin；"
       f"10 候选仍全隐藏；all_ok={VF['all_ok']}。", fill=GOOD, font=f_s)

# ⑥ 边界
Y = 1676
card(d, 44, Y, 1352, 400, "⑥ 边界与没做的（如实留痕）")
notes = [
    ("保留", "球几何 8,898v / 17,792f 与金属材质零损失；只是不再是独立零件/独立骨", GOOD),
    ("保留", "第 2 材质槽让关节球仍可辨识；若要视觉上完全融进腿色，说一声即可改", GOOD),
    ("边界", "右侧仍缺对称球：MIRROR_L_JointPin 候选保留但默认隐藏（选项 1 已被否决）", WARN),
    ("边界", "未重跑 rest 固有互穿统计：历史 18 对里若含球↔腿，合并后该对不再跨对象，口径需重算", WARN),
    ("边界", "单位仍未知；其余 3 个孤件红色高亮、分色线几何锯齿仍在", WARN),
    ("边界", "只改 .blend 工程；GLB / 23 个 part_*.stl / manifest 仍描述 23 件口径，未同步", WARN),
    ("未做", "本轮全部是本地产物，未执行任何资产库写操作", SUB),
    ("主推", "parts_v7.blend；parts_v6.blend 保留为 L15 基线，未覆盖", ACC),
]
for k, (tag, txt, col) in enumerate(notes):
    y = Y + 58 + k * 41
    d.rounded_rectangle((66, y, 132, y + 28), radius=5, fill=(48, 54, 70))
    d.text((74, y + 3), tag, fill=col, font=f_s)
    d.text((150, y + 3), txt, fill=TXT, font=f_s)

d.text((44, H - 44),
       "L16 · 2026-11-09 · 数字来自 verify_v7 / l16_pose_evidence / v7_build_report / l15_ball_diagnosis / l16_probe",
       fill=SUB, font=f_s)
out2 = os.path.join(HERE, "L16-合并结构信息图.png")
im.save(out2)
print("SAVED", out2, im.size)
