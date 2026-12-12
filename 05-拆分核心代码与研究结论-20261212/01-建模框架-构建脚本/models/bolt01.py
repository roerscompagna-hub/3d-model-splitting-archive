"""BOLT-01 —— 彩色模型拆解基准件（Q 版小机器人，120mm 高，11 件 7 色）

拆解层级：
  BOLT01
  ├─ 头 HEAD（白）
  │   ├─ 面罩 VISOR（深灰）
  │   │   ├─ 左眼 EYE_L（青）
  │   │   └─ 右眼 EYE_R（青）
  │   └─ 天线 ANTENNA（橙红）
  ├─ 躯干 TORSO（蓝）
  │   └─ 胸核 CHEST（黄）
  ├─ 左臂 ARM_L / 右臂 ARM_R（白）
  └─ 左腿 LEG_L / 右腿 LEG_R（深蓝灰）

配合界面（全部免胶）：
  竖直销 + 锥顶孔：销长在下方零件顶面朝上，上方零件底部开孔，
                  孔底 45° 锥顶 → 两件打印姿态都是平底、无悬垂。
  横向装饰件：压配（单边 0.1），面罩嵌头槽、眼片嵌面罩、胸核嵌躯干。
"""
from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from build123d import Box, Cylinder, Sphere, Cone, Pos, Rot, Axis, fillet
from cpkit import Model, Part

# ------------------------------------------------------------------ 参数表
P = dict(
    T_W=44.0, T_D=28.0, T_H=34.0, T_Z0=30.0, T_R=4.0,
    SH_W=14.0, SH_D=20.0, SH_H=14.0,             # 肩块（臂的挂点）
    H_W=40.0, H_D=30.0, H_H=30.0, H_R=5.0,
    LEG_X=11.0, FOOT_W=18.0, FOOT_D=22.0, FOOT_H=7.0,
    LEG_D=15.0, LEG_PIN_D=10.0, LEG_PIN_L=7.5,
    ARM_X=29.0, ARM_D=13.0, ARM_Z0=28.0, ARM_TOP=50.0,   # ARM_Z0 = 拳头球心
    ARM_PIN_D=7.0, ARM_PIN_L=7.0,
    ANT_D=9.0, ANT_BASE_H=9.0, ROD_D=3.2, ROD_H=10.0, BALL_D=8.0,
    ANT_PIN_D=3.0, ANT_PIN_L=6.0,
    VIS_W=25.8, VIS_H=14.8, VIS_T=2.4, VIS_R=2.8, VIS_Z=81.0,
    RECESS=1.8,                                   # 面罩槽深
    EYE_D=7.0, EYE_T=1.5, EYE_X=7.0,
    CHEST_D=12.8, CHEST_T=2.0, CHEST_Z=46.0,
    CL=0.2,                                       # 销孔单边间隙
)


def hole_up(d, pin_len, x, y, z0, cl=P['CL']):
    """开口朝下、向上挖的孔：圆柱段比销长 0.6，末端 45° 锥顶（自支撑）。"""
    dd = d + 2 * cl
    cyl = pin_len + 0.6
    body = Pos(x, y, z0 + cyl / 2) * Cylinder(dd / 2, cyl)
    tip = Pos(x, y, z0 + cyl + dd / 4) * Cone(dd / 2, 0, dd / 2)
    return body + tip


def disc_y(d, t, x, z, y_center):
    return Pos(x, y_center, z) * Rot(90, 0, 0) * Cylinder(d / 2, t)


def rrect_y(w, t, h, r):
    b = Box(w, t, h)
    return fillet(b.edges().filter_by(Axis.Y), radius=min(r, min(w, h) / 2 - 1e-3))


def rbox(w, d, h, r):
    b = Box(w, d, h)
    return fillet(b.edges(), radius=min(r, min(w, d, h) / 2 - 1e-3))


def build() -> Model:
    m = Model('BOLT01', 'BOLT-01 小机器人（彩色拆解基准件）', params=P)

    tz0, tz1 = P['T_Z0'], P['T_Z0'] + P['T_H']        # 30 / 64
    hz0, hz1 = tz1, tz1 + P['H_H']                    # 64 / 94
    y_t = -P['T_D'] / 2                               # 躯干正面 -14
    y_h = -P['H_D'] / 2                               # 头部正面 -15
    y_sh = y_h + P['RECESS']                          # 面罩槽底 -13.2
    y_vf = y_sh - P['VIS_T']                          # 面罩前面 -15.6

    # ---------------------------------------------------------------- 躯干
    torso = Pos(0, 0, tz0 + P['T_H'] / 2) * rbox(P['T_W'], P['T_D'], P['T_H'], P['T_R'])
    for sx in (-1, 1):
        torso = torso + Pos(sx * (P['T_W'] / 2 + P['SH_W'] / 2 - 0.3), 0,
                            tz1 - P['SH_H'] / 2) * rbox(P['SH_W'], P['SH_D'], P['SH_H'], 2.0)
    for sx in (-1, 1):     # 腿孔（底面开口向下）
        torso = torso - hole_up(P['LEG_PIN_D'], P['LEG_PIN_L'], sx * P['LEG_X'], 0, tz0)
    for sx in (-1, 1):     # 肩孔（肩块底面开口向下）
        torso = torso - hole_up(P['ARM_PIN_D'], P['ARM_PIN_L'], sx * P['ARM_X'], 0,
                                tz1 - P['SH_H'])
    torso = torso - disc_y(P['CHEST_D'] + 0.2, 1.8, 0, P['CHEST_Z'], y_t + 0.3)
    torso = torso + Pos(0, 0, tz1 - 1 + 4.0) * Cylinder(P['LEG_PIN_D'] / 2, 8.0)   # 颈销

    m.add(Part('BOLT01-TORSO', '躯干', 'torso', '#2E6FB7', 'PLA 蓝', torso,
               print_note='底面朝下平放（腿孔/肩孔开口向下，锥顶自支撑）',
               joint='顶部颈销→头；底部两孔←腿销；肩块两孔←臂销；正面槽←胸核'))

    # ---------------------------------------------------------------- 头
    head = Pos(0, 0, hz0 + P['H_H'] / 2) * rbox(P['H_W'], P['H_D'], P['H_H'], P['H_R'])
    head = head - hole_up(P['LEG_PIN_D'], 7.0, 0, 0, hz0)
    head = head - Pos(0, y_h + P['RECESS'] / 2, P['VIS_Z']) * rrect_y(
        P['VIS_W'] + 0.4, P['RECESS'] + 0.2, P['VIS_H'] + 0.4, P['VIS_R'] + 0.2)
    head = head + Pos(0, 0, hz1 - 1 + (P['ANT_PIN_L'] + 1) / 2) * Cylinder(
        P['ANT_PIN_D'] / 2, P['ANT_PIN_L'] + 1)

    m.add(Part('BOLT01-HEAD', '头', 'head', '#EFF2F6', 'PLA 白', head,
               print_note='底面朝下平放（颈孔锥顶自支撑），天线销朝上',
               joint='底部孔←躯干颈销；顶面销→天线；正面槽←面罩'))

    # ---------------------------------------------------------------- 面罩
    visor = Pos(0, y_vf + P['VIS_T'] / 2, P['VIS_Z']) * rrect_y(
        P['VIS_W'], P['VIS_T'], P['VIS_H'], P['VIS_R'])
    for sx in (-1, 1):     # 眼眶（从前面向内 1.0）
        visor = visor - disc_y(P['EYE_D'] + 0.2, 1.0, sx * P['EYE_X'], P['VIS_Z'],
                               y_vf + 0.5)
    m.add(Part('BOLT01-VISOR', '面罩', 'detail', '#2B3038', 'PLA 深灰', visor,
               print_note='平放（2.4mm 薄片，正面朝上）',
               joint='压配进头部面罩槽（单边 0.1），眼眶承眼片'))

    # ---------------------------------------------------------------- 眼睛
    for sx, tag in ((-1, 'L'), (1, 'R')):
        eye = disc_y(P['EYE_D'], P['EYE_T'], sx * P['EYE_X'], P['VIS_Z'],
                     y_vf - P['EYE_T'] / 2 + 0.6)
        m.add(Part(f'BOLT01-EYE_{tag}', f'{"左" if tag == "L" else "右"}眼', 'detail',
                   '#35D6C4', 'PETG 半透青', eye,
                   print_note='平放（φ7 圆片）',
                   joint='压配进面罩眼眶，外凸 0.6'))

    # ---------------------------------------------------------------- 胸核
    chest = disc_y(P['CHEST_D'], P['CHEST_T'], 0, P['CHEST_Z'],
                   y_t - P['CHEST_T'] / 2 + 0.8)
    m.add(Part('BOLT01-CHEST', '胸核', 'detail', '#F3B23C', 'PLA 黄', chest,
               print_note='平放（φ12.8 圆片）',
               joint='压配进躯干胸部凹槽，外凸 0.8'))

    # ---------------------------------------------------------------- 双臂
    for sx, tag in ((-1, 'L'), (1, 'R')):
        x = sx * P['ARM_X']
        arm = Pos(x, 0, (P['ARM_Z0'] + P['ARM_TOP']) / 2) * Cylinder(
            P['ARM_D'] / 2, P['ARM_TOP'] - P['ARM_Z0'])
        arm = arm + Pos(x, 0, P['ARM_Z0']) * Sphere(P['ARM_D'] / 2 + 1.0)
        fist_bottom = P['ARM_Z0'] - (P['ARM_D'] / 2 + 1.0) + 1.5     # 拳头切平处
        arm = arm - Pos(x, 0, fist_bottom - 20) * Box(60, 60, 40)
        arm = arm + Pos(x, 0, P['ARM_TOP'] - 1 + (P['ARM_PIN_L'] + 1) / 2) * Cylinder(
            P['ARM_PIN_D'] / 2, P['ARM_PIN_L'] + 1)
        m.add(Part(f'BOLT01-ARM_{tag}', f'{"左" if tag == "L" else "右"}臂', 'arm',
                   '#EFF2F6', 'PLA 白', arm,
                   print_note='竖直站立（销朝上，拳底切平面）',
                   joint='顶部销→躯干肩块孔'))

    # ---------------------------------------------------------------- 双腿
    for sx, tag in ((-1, 'L'), (1, 'R')):
        x = sx * P['LEG_X']
        foot = Pos(x, 0, P['FOOT_H'] / 2) * rbox(P['FOOT_W'], P['FOOT_D'], P['FOOT_H'], 2.5)
        shaft = Pos(x, 0, (P['FOOT_H'] - 1 + P['T_Z0']) / 2) * Cylinder(
            P['LEG_D'] / 2, P['T_Z0'] - P['FOOT_H'] + 1)
        pin = Pos(x, 0, P['T_Z0'] - 1 + (P['LEG_PIN_L'] + 1) / 2) * Cylinder(
            P['LEG_PIN_D'] / 2, P['LEG_PIN_L'] + 1)
        m.add(Part(f'BOLT01-LEG_{tag}', f'{"左" if tag == "L" else "右"}腿', 'leg',
                   '#3E4A5C', 'PLA 深蓝灰', foot + shaft + pin,
                   print_note='脚底朝下平放，销朝上',
                   joint='顶部销→躯干底部孔'))

    # ---------------------------------------------------------------- 天线
    base = Pos(0, 0, hz1 + P['ANT_BASE_H'] / 2) * Cylinder(P['ANT_D'] / 2, P['ANT_BASE_H'])
    rod = Pos(0, 0, hz1 + P['ANT_BASE_H'] - 1 + (P['ROD_H'] + 1) / 2) * Cylinder(
        P['ROD_D'] / 2, P['ROD_H'] + 1)
    ball = Pos(0, 0, hz1 + P['ANT_BASE_H'] + P['ROD_H'] + P['BALL_D'] / 2 - 1.0) * \
        Sphere(P['BALL_D'] / 2)
    ant = base + rod + ball
    ant = ant - hole_up(P['ANT_PIN_D'], P['ANT_PIN_L'], 0, 0, hz1)
    m.add(Part('BOLT01-ANTENNA', '天线', 'detail', '#E4572E', 'PLA 橙红', ant,
               print_note='底座朝下平放（细高件，0.12 层高 + 裙边）',
               joint='底部孔←头顶销'))

    return m
