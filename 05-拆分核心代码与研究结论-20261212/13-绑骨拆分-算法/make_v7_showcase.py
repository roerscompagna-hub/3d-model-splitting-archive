"""L16 收尾：从 parts_v7.blend 派生「打开即所见」的展示工程 + 确认渲染。

相对旧 parts_showcase.blend 的两点改进：
  1. 基于 22 件的 v7（球已并入 L_Leg），不是旧的 23 件版本；
  2. 修掉旧工程「相机取景偏紧、上下裁切」的已知缺陷 —— 正交相机按可见主体
     bbox 对角重新框全，1280x960 纵向留 16% 余量。

用法：blender.exe -b --python make_v7_showcase.py
输出：parts_v7_showcase.blend（压缩）、v7_showcase_view.png
不改动 parts_v7.blend；不启动 GUI。
"""
import json
import math
import os

import bpy
import numpy as np
from mathutils import Euler, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "parts_v7.blend")
DST = os.path.join(HERE, "parts_v7_showcase.blend")
bpy.ops.wm.open_mainfile(filepath=SRC)

report = {}

# ---- 1. 可见主体 bbox（排除默认隐藏的候选）----
mains = [o for o in bpy.data.objects if o.type == "MESH"
         and not o.name.startswith(("MIRROR_", "SYMREPLACE_", "DETAIL_RIB_"))]
bbs = np.array([tuple(o.matrix_world @ Vector(c)) for o in mains for c in o.bound_box])
lo, hi = bbs.min(0), bbs.max(0)
center = Vector((lo + hi) * 0.5)
diag = float(np.linalg.norm(hi - lo))
report["visible_main_meshes"] = len(mains)
report["bbox_lo"] = lo.round(7).tolist()
report["bbox_hi"] = hi.round(7).tolist()
report["center"] = [round(float(v), 7) for v in center]
report["diag"] = round(diag, 7)

# ---- 2. 所有 3D 视口：SOLID + 材质分色 + 框全；保留 L15 的骨骼 Overlay 设置 ----
vp_count = 0
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type != "VIEW_3D":
            continue
        sp = area.spaces.active
        sh = sp.shading
        sh.type = "SOLID"
        sh.color_type = "MATERIAL"
        sh.light = "STUDIO"
        sh.show_shadows = True
        sh.show_cavity = False
        sh.show_specular_highlight = True
        sh.background_type = "THEME"
        sp.overlay.show_overlays = True
        sp.overlay.show_floor = False
        sp.overlay.show_axis_x = False
        sp.overlay.show_axis_y = False
        sp.overlay.show_cursor = False
        sp.overlay.show_relationship_lines = False
        sp.overlay.show_extras = False
        # 关键：不覆盖 L15 的 show_bones=False（避免黑竖线/蓝箭头回来）
        r3d = sp.region_3d
        r3d.view_perspective = "PERSP"
        r3d.view_location = center
        r3d.view_distance = diag * 1.35
        r3d.view_rotation = Euler((math.radians(68), 0.0, math.radians(38)), "XYZ").to_quaternion()
        sp.clip_end = max(1000.0, diag * 50)
        vp_count += 1
report["viewports_configured"] = vp_count
report["bone_overlay_kept_off"] = sum(
    1 for sc in bpy.data.screens for ar in sc.areas
    if ar.type == "VIEW_3D" and not ar.spaces.active.overlay.show_bones)

# ---- 3. 相机：正交框全，修掉旧工程上下裁切 ----
cam = bpy.context.scene.camera
assert cam is not None, "v7 工程缺少相机"
cam_dir = Vector((0.55, -0.75, 0.45)).normalized()
cam.data.type = "ORTHO"
cam.data.ortho_scale = diag * 1.55     # 1280x960 纵向可见 = 1.16*diag > diag
cam.location = center + cam_dir * (diag * 3.0)
cam.rotation_euler = (-cam_dir).to_track_quat("-Z", "Y").to_euler()
bpy.context.view_layer.update()
report["camera_ortho_scale"] = round(float(cam.data.ortho_scale), 7)
report["camera_vertical_visible"] = round(float(cam.data.ortho_scale) * 960 / 1280, 7)
assert report["camera_vertical_visible"] > diag, "相机纵向仍会裁切"

# ---- 4. 打开时不出现橙色描边；活动对象设为合并件 L_Leg ----
bpy.ops.object.select_all(action="DESELECT")
bpy.context.view_layer.objects.active = bpy.data.objects["L_Leg"]
report["active_object"] = bpy.context.view_layer.objects.active.name
report["selected_objects"] = [o.name for o in bpy.context.selected_objects]

# ---- 5. 语义说明 ----
bpy.context.scene["L16_showcase_note"] = (
    "22 件主推展示工程（L16）：L_JointPin 已并入 L_Leg，主体 23→22 件；"
    "球几何与灰金属材质保留在 L_Leg 的第 2 材质槽。"
    "视口 SOLID+材质分色、骨骼 Overlay 关、相机正交框全。"
)
report["main_mesh_count"] = len(mains)
report["object_count"] = len(bpy.data.objects)
report["material_slots_L_Leg"] = [m.name if m else None
                                  for m in bpy.data.objects["L_Leg"].data.materials]

# ---- 6. 保存（压缩），再从这份新工程直接渲染作证 ----
bpy.ops.wm.save_as_mainfile(filepath=DST, compress=True)
report["saved"] = DST
report["size_bytes"] = os.path.getsize(DST)

s = bpy.context.scene
s.render.engine = "BLENDER_EEVEE_NEXT"
s.view_settings.view_transform = "Standard"
try:
    s.view_settings.look = "Medium High Contrast"
except Exception:
    pass
s.view_settings.exposure = 0.0
s.view_settings.gamma = 1.0
for o in bpy.data.objects:
    if o.type == "LIGHT":
        o.data.energy *= 0.10
w = s.world
if w is None:
    w = bpy.data.worlds.new("L16_World")
    s.world = w
w.use_nodes = True
bg = w.node_tree.nodes.get("Background")
if bg:
    bg.inputs["Color"].default_value = (0.10, 0.11, 0.14, 1.0)
    bg.inputs["Strength"].default_value = 0.55
for o in bpy.data.objects:
    if o.name.startswith(("MIRROR_", "SYMREPLACE_")):
        o.hide_render = True
ng = bpy.data.node_groups.get("NG_L14_EdgeSoft")
if ng:
    ng.nodes["SOFT_STRENGTH"].outputs[0].default_value = 1.0
    ng.update_tag()
s.render.resolution_x = 1280
s.render.resolution_y = 960
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.film_transparent = False
png = os.path.join(HERE, "v7_showcase_view.png")
s.render.filepath = png
bpy.ops.render.render(write_still=True)
report["render"] = png
report["render_size_bytes"] = os.path.getsize(png)

json.dump(report, open(os.path.join(HERE, "v7_showcase_report.json"), "w",
                       encoding="utf-8"), ensure_ascii=False, indent=2)
for k, v in report.items():
    print("SHOWCASE", k, "=", v, flush=True)
print("DONE", flush=True)
