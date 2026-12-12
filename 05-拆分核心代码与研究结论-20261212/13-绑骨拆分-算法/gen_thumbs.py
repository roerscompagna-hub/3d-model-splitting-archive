"""为 23 件各渲染一张统一视角缩略图，供「截图零件 -> part_XX」对照。

blender.exe -b parts_showcase.blend --python gen_thumbs.py
"""
import math
import os

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "thumbs")
os.makedirs(OUT, exist_ok=True)

scene = bpy.context.scene
meshes = sorted([o for o in bpy.data.objects if o.type == "MESH"],
                key=lambda o: o.name)
print("meshes", len(meshes), flush=True)

# 统一斜视角 + 平行光，消除原场景灯光位置差异
direction = Vector((0.85, -1.0, 0.62)).normalized()
for o in bpy.data.objects:
    if o.type == "LIGHT":
        o.hide_render = True
bpy.ops.object.light_add(type="SUN", location=(0, 0, 0))
sun = bpy.context.object
sun.name = "ThumbSun"
sun.data.energy = 2.2
sun.data.angle = math.radians(18)
sun.rotation_euler = (math.radians(38), math.radians(-18), math.radians(28))

world = scene.world or bpy.data.worlds.new("ThumbWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.10, 0.12, 0.17, 1.0)
bg.inputs[1].default_value = 1.0

cam = scene.camera
cam.data.type = "ORTHO"
cam.data.lens = 50

scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.render.resolution_x = 360
scene.render.resolution_y = 360
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
try:
    scene.eevee.taa_render_samples = 16
except Exception:
    pass

for m in meshes:
    m.hide_render = True
for arm in [o for o in bpy.data.objects if o.type == "ARMATURE"]:
    arm.hide_render = True

for idx, obj in enumerate(meshes):
    obj.hide_render = False
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    lo = Vector((min(p[k] for p in corners) for k in range(3)))
    hi = Vector((max(p[k] for p in corners) for k in range(3)))
    center = (lo + hi) * 0.5
    diag = (hi - lo).length
    cam.location = center + direction * (diag * 2.2)
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = diag * 1.32
    scene.render.filepath = os.path.join(OUT, f"part_{idx:02d}.png")
    bpy.ops.render.render(write_still=True)
    obj.hide_render = True
    print("THUMB", idx, obj.name, flush=True)

print("DONE", len(meshes), flush=True)
