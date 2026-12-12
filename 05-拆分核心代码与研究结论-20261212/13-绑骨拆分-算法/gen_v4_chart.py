"""L13/v4 信息图：层级解耦 + 量化约束 + 候选代价，一张图讲清本轮结论。"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
V = json.load(open(os.path.join(HERE, 'verify_v4.json'), encoding='utf-8'))
C = json.load(open(os.path.join(HERE, 'candidate_analysis.json'), encoding='utf-8'))
L = json.load(open(os.path.join(HERE, 'pose_limits_v4.json'), encoding='utf-8'))
S = json.load(open(os.path.join(HERE, 'v4_structure.json'), encoding='utf-8'))
D = json.load(open(os.path.join(HERE, 'decouple_verify.json'), encoding='utf-8'))

THR5 = L['threshold']
THR15 = int(L['rest_baseline'] * 0.15)


def safe_of(seq, thr):
    s = 0
    for q in seq:
        if q['delta'] > thr:
            break
        s = q['deg']
    return s


def n_locked(thr):
    return sum(1 for bv in L['bones'].values() for av in bv.values()
               if safe_of(av['pos']['seq'], thr) == 0
               and safe_of(av['neg']['seq'], thr) == 0)


LOCK5, LOCK15 = n_locked(THR5), n_locked(THR15)
EX = max(((abs(safe_of(av['pos']['seq'], THR5) - safe_of(av['neg']['seq'], THR5)),
           bn, ax, safe_of(av['pos']['seq'], THR5), safe_of(av['neg']['seq'], THR5))
          for bn, bv in L['bones'].items() for ax, av in bv.items()))

W, H = 1400, 1840
BG = (22, 25, 34)
CARD = (31, 36, 48)
TXT = (236, 240, 247)
SUB = (170, 180, 198)
GOOD = (112, 214, 152)
WARN = (245, 176, 92)
BAD = (238, 108, 108)
ACC = (128, 178, 255)
im = Image.new('RGB', (W, H), BG)
d = ImageDraw.Draw(im)
f_t = ImageFont.truetype(r'C:\Windows\Fonts\msyhbd.ttc', 40)
f_h = ImageFont.truetype(r'C:\Windows\Fonts\msyhbd.ttc', 26)
f_n = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 20)
f_s = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 17)


def card(x, y, w, h, title):
    d.rounded_rectangle((x, y, x + w, y + h), radius=12, fill=CARD)
    d.text((x + 20, y + 14), title, fill=TXT, font=f_h)


d.text((40, 28), 'v4 结构优化 · 层级解耦与量化约束', fill=TXT, font=f_t)
d.text((42, 82), '判据：BVH 奇偶射线实体互穿点数（固定顶点采样）｜源网格一个顶点未改',
       fill=SUB, font=f_n)

# --- 顶部数字卡 ---
base = V['rest_baseline']
st = V['stress']
on = st['arms_fwd_60_constraints_on']
off = st['arms_fwd_60_constraints_off']
cut = 100 * (1 - on['delta'] / max(off['delta'], 1))
cards = [
    ('静止姿态固有互穿', str(base), '18 对零件 · 源模型装甲内嵌', WARN),
    ('60° 摆臂 · 关闭（增量）', f"+{off['delta']}", f"新增 {off['n_new']} 对 · 位移 {off['max_disp']:.3f}", BAD),
    ('60° 摆臂 · 开启（增量）', f"+{on['delta']}", f"新增 {on['n_new']} 对 · 位移 {on['max_disp']:.3f}", GOOD),
    ('穿模增量下降', f'{cut:.1f}%', '23 件几何 / rest pose 零偏差', ACC),
]
for k, (t, v, s, col) in enumerate(cards):
    x = 40 + k * 335
    card(x, 130, 315, 138, '')
    d.text((x + 20, 142), t, fill=SUB, font=f_s)
    d.text((x + 20, 170), v, fill=col, font=f_t)
    d.text((x + 20, 224), s, fill=SUB, font=f_s)

# --- 层级解耦示意 ---
Y = 300
card(40, Y, 1320, 250, '结构逻辑修正：抬肩不再带动整条腿')
old = ['CORE_Torso', 'L_Shoulder', 'L_ChestPanel', 'L_WaistSide', 'L_Hip', 'L_Leg', 'L_Foot']
new = [('CORE_Torso', 0), ('L_Shoulder', 1), ('L_ChestPanel', 2),
       ('L_WaistSide', 1), ('L_Hip', 2), ('L_Leg', 3), ('L_Foot', 4)]
d.text((66, Y + 52), 'v2 / v3：单链串联', fill=BAD, font=f_n)
for k, n in enumerate(old):
    x = 66 + k * 178
    d.rounded_rectangle((x, Y + 86, x + 158, Y + 126), radius=7, fill=(56, 44, 48))
    d.text((x + 8, Y + 94), n.replace('L_', ''), fill=(240, 190, 190), font=f_s)
    if k:
        d.line((x - 20, Y + 106, x - 2, Y + 106), fill=BAD, width=2)
d.text((66, Y + 140), '→ 肩旋转会连带腰、髋、腿、脚一起位移（渲染图里整条腿飞出）',
       fill=SUB, font=f_s)
d.text((66, Y + 176), 'v4：躯干下三条并列链（肩链 / 腰腿链 / 翼），互不带动',
       fill=GOOD, font=f_n)
d.text((66, Y + 206),
       '改动：L_WaistSide、R_WaistSide 父级改为 CORE_Torso；R_ChestPin 父级改为 R_ChestPanel。'
       '骨骼 head/tail/roll 与 rest 变形偏差 0.0', fill=SUB, font=f_s)
d.text((66, Y + 230),
       f"实测抬左肩 60°：v2 左腿链平均位移 {D['leg_chain_mean_v2']:.3f}"
       f"（L_Foot {D['v2']['L_Foot']:.3f}）→ v4 {D['leg_chain_mean_v4']:.6f}",
       fill=GOOD, font=f_s)

# --- 柱状图 ---
Y = 578
card(40, Y, 700, 340, '同一 60° 前后摆臂 · 互穿点数')
items = [
    ('rest 基线', base, SUB),
    ('约束关闭', off['inside'], BAD),
    ('约束开启', on['inside'], GOOD),
    ('combo 约束开', st['combo_70_constraints_on']['inside'], ACC),
]
mx = max(v for _, v, _ in items) * 1.15
x0, y0, bh = 80, Y + 300, 200
for k, (lab, v, col) in enumerate(items):
    x = x0 + k * 160
    h = int(bh * v / mx)
    d.rounded_rectangle((x, y0 - h, x + 96, y0), radius=5, fill=col)
    d.text((x - 4, y0 - h - 28), str(v), fill=col, font=f_n)
    d.text((x - 6, y0 + 10), lab, fill=SUB, font=f_s)
d.line((x0 - 10, y0, x0 + 640, y0), fill=(90, 98, 116), width=2)

# --- 约束标定 ---
card(760, Y, 600, 340, '约束标定（正负双向扫描）')
lines = [
    '扫描量：23 骨 × 3 轴 × 2 方向（X/Z 各 7 档、Y 3 档）',
    f"阈值：互穿增量 > {THR5}（rest 的 5%）即判越限",
    f"完全锁死的轴：{LOCK5} / 69（严格档）",
    f"宽松档（15% 容差）：{LOCK15} / 69 锁死",
    f"典型非对称限制：{EX[1]} {EX[2]} +{EX[3]}° / -{EX[4]}°",
    '约束类型：LIMIT_ROTATION，LOCAL 空间，可整体 mute',
]
for k, t in enumerate(lines):
    d.text((782, Y + 56 + k * 40), t, fill=SUB if k else TXT, font=f_n)

# --- 候选代价表 ---
Y = 940
card(40, Y, 1320, 470, '补齐 / 对称化候选：量化代价，默认全部隐藏')
rows = []
for r in C['singleton']:
    mx_in = max([h.get('inside', 0) for h in r['collisions']] or [0])
    near = r['nearest_existing'][0]
    rows.append((f"镜像 {r['name']}", f"嵌入 {mx_in}",
                 f"最像 {near['name']}  d={near['two_way_dist']:.4f}",
                 GOOD if mx_in == 0 else (WARN if mx_in < 50 else BAD)))
for r in C['sym_replace']:
    best = min(r['options'], key=lambda o: o['interpenetration_with_others'])
    rows.append((f"对称替换 {r['pair'][0]:02d}↔{r['pair'][1]:02d}",
                 f"互穿 {best['interpenetration_with_others']}",
                 f"残差 {r['original_mirror_norm']:.4f} → {best['two_way_dist_to_original']:.4f}",
                 GOOD if best['interpenetration_with_others'] == 0 else WARN))
d.text((66, Y + 52), '候选', fill=SUB, font=f_s)
d.text((400, Y + 52), '碰撞代价', fill=SUB, font=f_s)
d.text((620, Y + 52), '几何收益 / 风险', fill=SUB, font=f_s)
for k, (a, b, c, col) in enumerate(rows):
    y = Y + 84 + k * 52
    d.line((66, y - 6, 1330, y - 6), fill=(48, 54, 68), width=1)
    d.text((66, y), a, fill=TXT, font=f_n)
    d.text((400, y), b, fill=col, font=f_n)
    d.text((620, y), c, fill=SUB, font=f_n)
d.text((66, Y + 84 + len(rows) * 52 + 4),
       '注意：part_22 镜像与 L_WaistSide 距离仅 0.0077、part_04 镜像嵌入 272 点 —— '
       '这两件更像源模型拆分时与对侧粘连，不是真缺件，不宜直接补齐。',
       fill=WARN, font=f_s)

# --- 踩坑 ---
Y = 1434
card(40, Y, 1320, 300, '本轮反思：五个差点误判的地方')
pits = [
    ('姿势名被当关节族', '20 个「姿势」全是空转，位移 0；加位移断言 + 固定顶点采样后才发现。'),
    ('采样噪声淹没问题', '每轮重新随机采样带来 ±5% 波动；改成跨姿势复用同一批顶点。'),
    ('左右骨同号角度', '局部轴在世界空间同向，镜像动作须符号取反；否则一侧撞进去一侧拉开。'),
    ('matrix_basis 不是约束判据', 'LIMIT_ROTATION 在求值后段生效；用顶点位移验证 60° 被精确钳到 10°。'),
    ('signed_distance 符号陷阱', '近共面处它会把外部点判成内部；全程只用奇偶射线（延续 L11 教训）。'),
]
for k, (t, s) in enumerate(pits):
    y = Y + 54 + k * 46
    d.text((66, y), f'{k+1}. {t}', fill=WARN, font=f_n)
    d.text((360, y), s, fill=SUB, font=f_s)

d.text((44, 1752),
       '结论：v4 只改骨架组织与约束，未增任何新细节；rest 固有 18 对互穿仍待人工决定装配方案。',
       fill=TXT, font=f_n)
d.text((44, 1786),
       '候选全部默认隐藏，可在 Blender 的 07_CANDIDATES Collection 逐个启用；'
       '约束可整体 mute 切换自由摆姿模式。',
       fill=SUB, font=f_s)
im.save(os.path.join(HERE, 'v4结构优化信息图.png'))
print('SAVED v4结构优化信息图.png', im.size)
