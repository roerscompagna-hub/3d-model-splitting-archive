"""生成「打开即所见」的 Blender 展示工程，并供 GUI 直接打开。

用法（后台）：
  blender.exe -b parts_rigged.blend --python open_in_blender.py

不改动原工程 parts_rigged.blend，另存为 parts_showcase.blend。
"""
import math
import os

import bpy
from mathutils import Euler, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "parts_rigged.blend")
DST = os.path.join(HERE, "parts_showcase.blend")

# ---- 1. 统计全部网格的世界包围盒，作为视图对准依据 ----
lo = Vector((1e30, 1e30, 1e30))
hi = Vector((-1e30, -1e30, -1e30))
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
for o in meshes:
    for corner in o.bound_box:
        p = o.matrix_world @ Vector(corner)
        for k in range(3):
            lo[k] = min(lo[k], p[k])
            hi[k] = max(hi[k], p[k])
center = (lo + hi) * 0.5
diag = (hi - lo).length
print("BBOX", tuple(round(v, 5) for v in lo), tuple(round(v, 5) for v in hi),
      "center", tuple(round(v, 5) for v in center), "diag", round(diag, 5))

# ---- 2. 设置所有工作区的 3D 视口：实体 + 材质分色 + 干净背景 ----
# 用 SOLID 而非 MATERIAL，是为了 174 万面打开时不卡顿（无需 Eevee 着色器编译）。
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type != "VIEW_3D":
            continue
        sp = area.spaces.active
        sh = sp.shading
        sh.type = "SOLID"
        sh.color_type = "MATERIAL"      # 23 件分色直接可见
        sh.light = "STUDIO"
        sh.show_shadows = True
        sh.show_cavity = False          # 不开 cavity，避免人为强调棱角
        sh.show_specular_highlight = True
        sh.background_type = "THEME"
        sp.overlay.show_overlays = True
        sp.overlay.show_floor = False
        sp.overlay.show_axis_x = False
        sp.overlay.show_axis_y = False
        sp.overlay.show_cursor = False
        sp.overlay.show_relationship_lines = False
        sp.overlay.show_extras = False   # 隐藏相机/灯光线框，画面只留模型
        r3d = sp.region_3d
        r3d.view_perspective = "PERSP"
        r3d.view_location = center
        r3d.view_distance = diag * 1.25
        r3d.view_rotation = Euler(
            (math.radians(68), 0.0, math.radians(38)), "XYZ"
        ).to_quaternion()
        sp.clip_end = max(1000.0, diag * 50)

# ---- 3. 骨架：保留但不抢画面；姿态模式可随时切 ----
for arm in [o for o in bpy.data.objects if o.type == "ARMATURE"]:
    arm.show_in_front = False
    arm.display_type = "WIRE"
    arm.data.display_type = "STICK"
    arm.hide_set(False)

# ---- 4. 取消全选，打开时不出现橙色描边；活动物体设为主件 ----
bpy.ops.object.select_all(action="DESELECT")
if meshes:
    biggest = max(meshes, key=lambda o: len(o.data.polygons))
    bpy.context.view_layer.objects.active = biggest

# ---- 5. 保存为新工程 ----
bpy.ops.wm.save_as_mainfile(filepath=DST, compress=True)
print("SAVED", DST, "objects", len(bpy.data.objects),
      "meshes", len(meshes), "faces",
      sum(len(o.data.polygons) for o in meshes))
