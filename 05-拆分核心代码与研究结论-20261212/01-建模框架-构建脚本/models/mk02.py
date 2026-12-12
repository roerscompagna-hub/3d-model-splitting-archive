"""MK-02「哨兵」—— 复杂多色可拆解机甲的基准件

设计目标（不是"做个好看的手办"，是**验证分色方法论**）：
  1. 37 件 / 9 色 —— 复杂度足够暴露分色错误
  2. 五种分色手法全部用上：
       A 竖直分件链   BASE→FOOT→ANKLE→SHIN→KNEE→THIGH→HIP→WAIST→TORSO→NECK→HEAD→ANT
       B 壳层嵌套     PAULDRON 是罩，罩住 UPPERARM 上端（底部留开口）
       C 表面嵌件     VISOR / EYE 嵌进头盔前脸凹槽
       D 同心套筒     CHEST_RING → CHEST_MID → CHEST_CORE 三层，强制由内向外拆
       E 左右拼合     HELM_L / HELM_R 沿 X 合拢，中央留 0.15 缝
  3. 接缝一律落在造型转折处（腰线、膝线、装甲边），且留 0.15mm 装配间隙
     —— 既满足彩色分区间隙工艺要求，也让体素判据不产生共格冲突
  4. 每处连接都有物理锚定：竖直销 + 45° 锥顶孔（自支撑），或横向销

配合约定：每个销插 3.5~4.5mm，孔深 = 销长 + 0.9（留锥尖空间）。
坐标：Z 向上，-Y 为正面，X 左右对称。
"""
from __future__ import annotations

from build123d import Box, Cylinder, Cone, Sphere, Pos, Rot

from cpkit import Part, Model, rbox

MID = 'MK02'
TITLE = '哨兵 MK-02'
GAP = 0.15          # 装配间隙（色界 + 拆装共用）
CLEAR = 0.2         # 销孔径向间隙

PAL = {
    'white':  '#EFF2F6',   # 主装甲
    'navy':   '#1E2A38',   # 结构件
    'gun':    '#3E4A5C',   # 关节 / 机械
    'orange': '#E4572E',   # 警示环
    'gold':   '#F3B23C',   # 饰带 / 核心外环
    'cyan':   '#35D6C4',   # 发光件
    'black':  '#10161F',   # 面罩玻璃
    'silver': '#B8C2CC',   # 推进器
}


# ---------------------------------------------------------------- 几何助手


def cyl(d, z0, z1, x=0.0, y=0.0):
    return Pos(x, y, (z0 + z1) / 2) * Cylinder(d / 2, z1 - z0)


def ycyl(d, y0, y1, x=0.0, z=0.0):
    """轴沿 Y 的圆柱（面罩、胸核等前后向件）。"""
    return Pos(x, (y0 + y1) / 2, z) * Rot(90, 0, 0) * Cylinder(d / 2, y1 - y0)


def xcyl(d, a, b, y=0.0, z=0.0):
    """轴沿 X 的圆柱；自动排序两端，避免负长度。"""
    lo, hi = min(a, b), max(a, b)
    return Pos((lo + hi) / 2, y, z) * Rot(0, 90, 0) * Cylinder(d / 2, hi - lo)


def ring(od, idia, z0, z1, x=0.0, y=0.0):
    return cyl(od, z0, z1, x, y) - cyl(idia, z0 - 1, z1 + 1, x, y)


def yring(od, idia, y0, y1, x=0.0, z=0.0):
    lo, hi = min(y0, y1), max(y0, y1)
    return ycyl(od, lo, hi, x, z) - ycyl(idia, lo - 1, hi + 1, x, z)


def pin(d, z_top, length, x=0.0, y=0.0):
    """向下的销：做在上方零件的底面，z_top 是配合面。

    顶端多伸 1mm 进本体，否则销与本体的接触是「面接触」，布尔并集后
    会得到两个不相连的实体（solid=2），Model.add 会直接拒绝。
    """
    return cyl(d, z_top - length, z_top + 1.0, x, y)


def hole(d, z_top, depth, x=0.0, y=0.0):
    """从配合面向下挖的孔：直孔 + 45° 锥底（自支撑）。"""
    dd = d + 2 * CLEAR
    return (cyl(dd, z_top - depth, z_top + 0.5, x, y)
            + Pos(x, y, z_top - depth - dd / 4) * Rot(180, 0, 0) * Cone(dd / 2, 0, dd / 2))


def hole_up(d, z_bot, depth, x=0.0, y=0.0):
    """从配合面向上挖的孔（做在上方零件底面，接收下方销）。"""
    dd = d + 2 * CLEAR
    return (cyl(dd, z_bot - 0.5, z_bot + depth, x, y)
            + Pos(x, y, z_bot + depth + dd / 4) * Cone(dd / 2, 0, dd / 2))


# ---------------------------------------------------------------- 建模


def build() -> Model:
    m = Model(mid=MID, name=TITLE)

    def add(pid, name, group, color, solid, note='', joint=''):
        m.add(Part(pid=pid, name=name, group=group, color=PAL[color],
                   material=color, solid=solid, print_note=note, joint=joint))

    # ============================================================ 底座
    base = cyl(78, 0, 6) - cyl(12, -1, 7)
    for sx in (-1, 1):
        base = base - hole(7, 6.0, 4.0, sx * 23, -2)
    add('BASE', '底座', 'base', 'navy', base,
        note='平底朝下，零支撑', joint='承接左右 FOOT 竖销')

    # ============================================================ 腿链（左右对称）
    for side, sx in (('L', -1), ('R', 1)):
        X, Y = sx * 23.0, -2.0

        # 脚 6.15~18.15
        foot = Pos(X, Y, 12.15) * rbox(30, 36, 12, r=3)
        foot = foot + pin(7, 6.15, 3.5, X, Y)
        foot = foot - hole(7, 18.15, 4.4, X, Y)
        add(f'FOOT_{side}', f'脚 {side}', 'leg', 'navy', foot,
            note='底面朝下', joint='下销入 BASE；上孔接 ANKLE')

        # 踝环 18.3~23.3（Z 向色带件）
        ankle = cyl(21, 18.3, 23.3, X, Y)
        ankle = ankle - cyl(17.2, 22.4, 23.4, X, Y)      # 顶面环形浅槽，视觉上分两段
        ankle = ankle + pin(7, 18.3, 3.0, X, Y)
        ankle = ankle - hole(7, 23.3, 3.2, X, Y)
        add(f'ANKLE_{side}', f'踝环 {side}', 'leg', 'orange', ankle,
            note='平放，环轴竖直', joint='上下各一竖销')

        # 小腿 23.45~55.45（锥柱）
        shin = Pos(X, Y, 39.45) * Cone(7.5, 6.5, 32.0)
        shin = shin + pin(7, 23.45, 3.5, X, Y)
        shin = shin - hole(7, 55.45, 4.4, X, Y)
        add(f'SHIN_{side}', f'小腿 {side}', 'leg', 'white', shin,
            note='锥头朝上直立', joint='上下各一竖销')

        # 膝甲 55.6~66.6（横向膨出，接缝藏在这里）
        knee = Pos(X, Y + 1.0, 61.1) * rbox(20, 22, 11, r=3.5)
        knee = knee + pin(7, 55.6, 3.5, X, Y)
        knee = knee - hole(7, 66.6, 4.4, X, Y)
        add(f'KNEE_{side}', f'膝甲 {side}', 'leg', 'orange', knee,
            note='平底朝下', joint='上下各一竖销')

        # 大腿 66.75~88.75
        thigh = cyl(16, 66.75, 88.75, X, 0)
        thigh = thigh + pin(7, 66.75, 4.0, X, Y + 0)      # 向下插 KNEE
        thigh = thigh - hole(7, 88.75, 4.9, X, 0)         # 向上接 HIP 销
        add(f'THIGH_{side}', f'大腿 {side}', 'leg', 'white', thigh,
            note='直立', joint='下销入 KNEE；顶孔接 HIP')

    # ============================================================ 髋 / 腰
    hip = Pos(0, 0, 93.4) * rbox(56, 24, 9, r=3)
    for sx in (-1, 1):
        hip = hip + pin(7, 88.9, 4.5, sx * 23, 0)
    hip = hip - hole(8, 97.9, 4.9)
    add('HIP', '髋横梁', 'waist', 'navy', hip,
        note='平底朝下', joint='向下双销入大腿；顶孔接腰环销')

    waist = cyl(36, 98.05, 107.05)
    waist = waist - cyl(30, 106.4, 107.6)                   # 顶面浅凹，藏接缝
    waist = waist + pin(8, 98.05, 4.0)
    waist = waist - hole(6, 107.05, 4.9, 0, 9)              # 给后背
    waist = waist - hole(6, 107.05, 4.9, 0, -3)             # 给前胸
    add('WAIST', '腰环', 'waist', 'gold', waist,
        note='平底朝下', joint='下销入 HIP；顶面两孔给躯干')

    # ============================================================ 躯干
    tz0, tz1 = 107.2, 143.2
    tcz = (tz0 + tz1) / 2

    back = Pos(0, 9.35, tcz) * rbox(50, 20, 36, r=3)
    back = back + pin(6, tz0, 4.0, 0, 9)
    back = back + cyl(12, 142.5, 150.35)                          # 颈柱（横跨前后缝）
    back = back + cyl(8, 148.0, 153.5)                            # 颈销，插进头
    for sx in (-1, 1):
        back = back - xcyl(9.4, sx * 22.0, sx * 25.6, 0, 126)      # 肩销孔
    back = back - Pos(0, 19.35, 124) * Box(26, 6.0, 22)           # 背包扣槽
    add('TORSO_BACK', '躯干后', 'torso', 'white', back,
        note='背面朝下', joint='下销入 WAIST；顶颈孔 / 侧肩孔 / 背扣槽')

    front = Pos(0, -7.975, tcz) * rbox(42, 14.35, 36, r=3)
    front = front - ycyl(23.0, -15.25, -7.6, 0, 118)                # 胸核沉孔
    front = front - cyl(12.4, 142.0, 144.2)                       # 顶部半圆槽，避让颈柱
    front = front + pin(6, tz0, 4.0, 0, -3)
    add('TORSO_FRONT', '躯干前', 'torso', 'white', front,
        note='正面朝下', joint='下销入 WAIST；胸核沉孔')

    # ---- 同心套筒胸核：三层，强制由内向外拆
    cz = 118.0
    add('CHEST_RING', '胸核外环', 'detail', 'gold',
        yring(21.7, 14.7, -14.5, -8.0, 0, cz),
        note='轴水平，正面朝下', joint='嵌入前胸沉孔；须待 MID 抽出后')
    add('CHEST_MID', '胸核中层', 'detail', 'orange',
        yring(14.5, 8.0, -15.2, -11.0, 0, cz),
        note='轴水平', joint='套在 RING 内孔；须待 CORE 抽出后')
    add('CHEST_CORE', '胸核芯', 'detail', 'cyan',
        ycyl(7.8, -16.4, -13.6, 0, cz),
        note='轴水平，最凸出', joint='最先抽出')

    # ============================================================ 背包 / 推进器
    pack = Pos(0, 26.35, 124) * rbox(38, 14, 28, r=3)
    pack = pack + Pos(0, 18.75, 124) * Box(24, 4.5, 20)           # 插入背扣槽的凸榫（向前伸出本体）
    for sx in (-1, 1):
        pack = pack - hole(6, 138.0, 4.4, sx * 13, 27)
    add('BACKPACK', '背包', 'torso', 'navy', pack,
        note='背面朝下', joint='凸榫扣入背槽；顶孔接推进器')

    for side, sx in (('L', -1), ('R', 1)):
        th = cyl(10, 138.15, 164, sx * 13, 27)
        th = th + pin(6, 138.15, 3.5, sx * 13, 27)
        th = th - cyl(7, 163.5, 165, sx * 13, 27)                 # 喷口内凹
        add(f'THRUSTER_{side}', f'推进器 {side}', 'torso', 'silver', th,
            note='竖直', joint='下销入 BACKPACK')

    # ============================================================ 肩 / 臂
    for side, sx in (('L', -1), ('R', 1)):
        X = sx * 38.0

        pdr = Pos(X, 0, 129) * rbox(22, 26, 22, r=3.5)
        pdr = pdr - Pos(X, 0, 124.4) * Box(14, 18, 19.2)          # 内腔，底部开口
        pdr = pdr + xcyl(9, sx * 22.4, X - sx * 9.0, 0, 126)      # 横销入躯干
        add(f'PAULDRON_{side}', f'肩甲 {side}', 'arm', 'white', pdr,
            note='罩口朝下打印', joint='横销入躯干；罩住 UPPERARM 上端')

        ua = cyl(12.5, 104, 132, X, 0)
        ua = ua - hole(7, 132, 5.0, X, 0)                         # 顶孔（备用）
        ua = ua + pin(6.6, 104, 4.0, X, 0)                        # 向下插前臂
        add(f'UPPERARM_{side}', f'上臂 {side}', 'arm', 'gun', ua,
            note='竖直', joint='上端套进肩甲内腔；下销入前臂')

        fa = cyl(11.5, 82, 104, X, 0)
        fa = fa - hole(6.6, 104, 4.9, X, 0)                       # 接上臂销
        fa = fa + pin(6, 82, 5.0, X, 0)                           # 插进手掌顶面孔
        add(f'FOREARM_{side}', f'前臂 {side}', 'arm', 'white', fa,
            note='竖直', joint='顶孔接上臂；长销入手')

        hand = Pos(X, 0, 75.9) * rbox(12, 14, 12, r=3)
        hand = hand - hole(6.6, 81.9, 5.0, X, 0)
        add(f'HAND_{side}', f'手 {side}', 'arm', 'navy', hand,
            note='平底朝下', joint='顶孔接前臂长销')

    # ============================================================ 颈 / 头
    add('NECK', '颈环', 'head', 'gun', ring(18, 12.6, 145.5, 150.3),
        note='平放，环轴竖直', joint='套在躯干颈柱外，沿 +Z 抽出')

    head = Pos(0, 0, 165.5) * rbox(36, 32, 30, r=6)
    head = head - Pos(0, -13.2, 166) * Box(28, 5.7, 18)           # 面罩槽
    head = head - hole_up(8.4, 150.5, 3.2)                        # 颈销孔
    head = head - hole(5.0, 180.5, 3.2, 0, 3)                     # 天线孔
    hw = GAP / 2
    add('HELM_L', '头盔左', 'head', 'white',
        head & (Pos(-(18 + hw), 0, 165.5) * Box(36, 90, 90)),
        note='侧躺打印', joint='沿 +X 合拢；中央 0.15 缝')
    add('HELM_R', '头盔右', 'head', 'white',
        head & (Pos(+(18 + hw), 0, 165.5) * Box(36, 90, 90)),
        note='侧躺打印', joint='沿 -X 合拢')

    visor = Pos(0, -13.55, 166) * rbox(27.6, 5.9, 17.6, r=2.5)
    for sx in (-1, 1):
        visor = visor - ycyl(5.8, -16.8, -15.8, sx * 6.5, 166)
    add('VISOR', '面罩', 'head', 'black', visor,
        note='正面朝下', joint='嵌进头盔前脸槽，沿 -Y 抽出')

    for side, sx in (('L', -1), ('R', 1)):
        add(f'EYE_{side}', f'眼 {side}', 'head', 'cyan',
            ycyl(5.5, -17.1, -15.9, sx * 6.5, 166),
            note='轴水平', joint='嵌进面罩沉孔，先于面罩抽出')

    add('ANT_ROD', '天线杆', 'head', 'gun',
        cyl(5.0, 177.6, 192.65, 0, 3) - hole(3.2, 192.65, 4.0, 0, 3),
        note='竖直', joint='下端插头顶孔')

    tip = Pos(0, 3, 197.15) * Sphere(4.5) + cyl(3.0, 189.5, 193.2, 0, 3)
    add('ANT_TIP', '天线球', 'head', 'cyan', tip,
        note='球面朝上', joint='销插天线杆顶孔')

    m.params = dict(
        total_height=201.65, gap=GAP, pin_clearance=CLEAR,
        design='竖直分件链 + 壳层嵌套 + 表面嵌件 + 同心套筒 + 左右拼合',
    )
    return m
