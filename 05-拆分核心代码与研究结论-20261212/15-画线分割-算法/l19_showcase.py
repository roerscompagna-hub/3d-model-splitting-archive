#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 A 步：把新 STL 导入 Blender，做「打开即所见」展示工程 + 四视角可见渲染。

不改几何拓扑；仅做 ×100 单位变换（归一化口径 -> 毫米口径，与画线器一致）。
Blender 4.4.3 后台运行：-b --python l19_showcase.py
"""
import json
import math
import os

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__)) or os.getcwd()
SRC = (r"<LOCAL_PATH>\微信\xwechat_files\<WXID>"
       r"\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl")
OUT_BLEND = os.path.join(HERE, "new_model_showcase.blend")
SCALE = 100.0

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for block in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
    for x in list(block):
        if x.users == 0:
            block.remove(x)

bpy.ops.wm.stl_import(filepath=SRC)
obj = next(o for o in bpy.context.scene.objects if o.type == "MESH")
obj.name = "NEW_MODEL_500k"
obj.scale = (SCALE,) * 3
bpy.context.view_layer.objects.active = obj
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

V = len(obj.data.vertices)
F = len(obj.data.polygons)
bb = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
lo = [min(p[i] for p in bb) for i in range(3)]
hi = [max(p[i] for p in bb) for i in range(3)]
center = Vector([(lo[i] + hi[i]) / 2 for i in range(3)])
ext = [hi[i] - lo[i] for i in range(3)]
diag = math.sqrt(sum(e * e for e in ext))
print("MODEL", V, F, "bounds", lo, hi, "diag", round(diag, 4), flush=True)

# 材质：按 node.type 查找 Principled，避开中文节点名
mat = bpy.data.materials.new("NEW_MODEL_中性钛灰")
mat.use_nodes = True
nt = mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
bsdf.inputs["Base Color"].default_value = (0.58, 0.70, 0.82, 1.0)
bsdf.inputs["Metallic"].default_value = 0.12
bsdf.inputs["Roughness"].default_value = 0.55
obj.data.materials.clear()
obj.data.materials.append(mat)

# 世界 / 色彩管理
world = bpy.data.worlds.new("L19_World") if not bpy.data.worlds else bpy.data.worlds[0]
bpy.context.scene.world = world
world.use_nodes = True
bgn = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
if bgn:
    bgn.inputs["Color"].default_value = (0.105, 0.120, 0.150, 1.0)
    bgn.inputs["Strength"].default_value = 1.2
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE_NEXT"
try:
    sc.view_settings.view_transform = "Standard"
except Exception:
    pass
sc.render.resolution_x, sc.render.resolution_y = 1100, 1100
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "PNG"
sc.render.film_transparent = False

# 三点光
def add_light(name, loc, energy, size):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy, ld.shape, ld.size = energy, "DISK", size
    o = bpy.data.objects.new(name, ld)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(center) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o

# 主光用 SUN（无距离衰减），保证 100 mm 尺度物体照度稳定；AREA 只做补光
sun_d = bpy.data.lights.new("L19_Sun", "SUN")
sun_d.energy = 2.6
sun_d.angle = math.radians(18)
sun = bpy.data.objects.new("L19_Sun", sun_d)
sc.collection.objects.link(sun)
sun.location = center + Vector((diag, -diag, diag * 1.5))
sun.rotation_euler = (center - sun.location).to_track_quat("-Z", "Y").to_euler()

add_light("L19_Key", (center.x + diag * 0.9, center.y - diag * 0.9, center.z + diag * 0.8),
          180000, diag * 0.8)
add_light("L19_Fill", (center.x - diag * 1.0, center.y + diag * 0.4, center.z + diag * 0.25),
          110000, diag * 0.9)
add_light("L19_Rim", (center.x, center.y + diag * 0.9, center.z + diag * 0.9),
          130000, diag * 0.7)

# 正交相机：留 18% 余量，杜绝裁切
cam_d = bpy.data.cameras.new("L19_Cam")
cam_d.type = "ORTHO"
cam_d.ortho_scale = diag * 1.30
cam = bpy.data.objects.new("L19_Cam", cam_d)
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.lens = 50
cam.data.clip_start = 0.1
cam.data.clip_end = diag * 20

views = {
    "iso": Vector((1.0, -1.35, 0.85)),
    "front": Vector((0.0, -1.0, 0.0)),
    "side": Vector((1.0, 0.0, 0.0)),
    "top": Vector((0.0, 0.0, 1.0)),
}
rendered = {}
for tag, direction in views.items():
    cam.location = center + direction.normalized() * diag * 2.6
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    path = os.path.join(HERE, f"new_model_{tag}.png")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    rendered[tag] = dict(path=path, bytes=os.path.getsize(path))
    print("RENDER", tag, rendered[tag]["bytes"], flush=True)

# 保存前把相机复位到等轴测，视口设置成打开即所见
cam.location = center + views["iso"].normalized() * diag * 2.6
cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            sp = area.spaces.active
            sp.shading.type = "SOLID"
            sp.shading.color_type = "MATERIAL"
            sp.overlay.show_bones = False
            sp.overlay.show_extras = False
            sp.overlay.show_relationship_lines = False
            sp.region_3d.view_location = center
            sp.region_3d.view_distance = diag * 1.9

bpy.context.view_layer.objects.active = obj
obj.select_set(True)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)

rep = dict(
    source=SRC, scale=SCALE, object=obj.name,
    vertices=V, faces=F, bounds_min=[round(x, 4) for x in lo],
    bounds_max=[round(x, 4) for x in hi], extents=[round(x, 4) for x in ext],
    diag=round(diag, 4), ortho_scale=round(cam_d.ortho_scale, 4),
    vertical_visible=round(cam_d.ortho_scale / (1100 / 1100), 4),
    views=rendered, engine=sc.render.engine,
    blend=OUT_BLEND, blend_bytes=os.path.getsize(OUT_BLEND),
    note="仅 ×100 单位变换 + 材质/灯光/相机；未改拓扑、未切割、未分件。")
json.dump(rep, open(os.path.join(HERE, "l19_showcase_report.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print("DONE", json.dumps(rep, ensure_ascii=False)[:600], flush=True)
