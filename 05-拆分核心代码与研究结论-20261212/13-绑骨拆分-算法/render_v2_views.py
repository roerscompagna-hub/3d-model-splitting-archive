"""v2 结构可视化渲染：Workbench + 材质色（不受灯光/节点影响），相机拉宽取景。

blender.exe -b parts_v2.blend --python render_v2_views.py
"""
import os

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
s = bpy.context.scene
cam = s.camera
meshes_all = [o for o in bpy.data.objects if o.type == "MESH"]
pts = [o.matrix_world @ Vector(c) for o in meshes_all for c in o.bound_box]
lo = Vector((min(p[k] for p in pts) for k in range(3)))
hi = Vector((max(p[k] for p in pts) for k in range(3)))
center = (lo + hi) * 0.5
diag = (hi - lo).length
direction = Vector((0.62, -1.0, 0.38)).normalized()
cam.data.type = "ORTHO"
cam.data.ortho_scale = diag * 1.22
cam.location = center + direction * diag * 2.2
cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.clip_end = max(100.0, diag * 20)
print("CAM ortho", round(cam.data.ortho_scale, 4), "diag", round(diag, 4),
      flush=True)

s.render.engine = "BLENDER_WORKBENCH"
sh = s.display.shading
sh.light = "STUDIO"
sh.color_type = "MATERIAL"
sh.show_shadows = True
sh.show_cavity = True
sh.cavity_type = "BOTH"
sh.cavity_ridge_factor = 0.6
sh.cavity_valley_factor = 0.6
sh.show_specular_highlight = False
sh.background_type = "VIEWPORT"
sh.background_color = (0.10, 0.11, 0.15)
s.render.resolution_x = 1200
s.render.resolution_y = 1100
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.film_transparent = False

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
for o in meshes:
    o.hide_render = False
s.render.filepath = os.path.join(HERE, "structure_v2_groups.png")
bpy.ops.render.render(write_still=True)
print("RENDER groups OK", flush=True)

singles = {"R_ShoulderDetail", "R_FootDetail", "L_JointPin", "R_ChestPin"}
for o in meshes:
    o.hide_render = o.name not in singles
s.render.filepath = os.path.join(HERE, "structure_v2_singletons.png")
bpy.ops.render.render(write_still=True)
for o in meshes:
    o.hide_render = False
print("RENDER singletons OK", flush=True)
