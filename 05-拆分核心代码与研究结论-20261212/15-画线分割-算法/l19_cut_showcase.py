#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19：把切割后的 2 个封闭件做成「打开即所见」的 Blender 展示工程。

两件分别独立对象、可单独选中/隐藏、分色；贴合状态 + 轻微爆炸各渲一张。
"""
import json
import math
import os

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__)) or os.getcwd()
OUT = os.path.join(HERE, "L19_cut_showcase.blend")

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

parts = {}
for tag, name, rgba in (("A", "L19_头部_上半", (0.92, 0.48, 0.22, 1.0)),
                        ("B", "L19_身体底座_下半", (0.24, 0.58, 0.82, 1.0))):
    p = os.path.join(HERE, f"L19_cut_part_{tag}.stl")
    bpy.ops.wm.stl_import(filepath=p)
    o = next(x for x in bpy.context.selected_objects if x.type == "MESH")
    o.name = name
    m = bpy.data.materials.new(name + "_材质")
    m.use_nodes = True
    b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Metallic"].default_value = 0.1
    b.inputs["Roughness"].default_value = 0.55
    o.data.materials.clear()
    o.data.materials.append(m)
    parts[tag] = o

sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE_NEXT"
try:
    sc.view_settings.view_transform = "Standard"
except Exception:
    pass
sc.render.resolution_x = sc.render.resolution_y = 1100
sc.render.image_settings.file_format = "PNG"

w = bpy.data.worlds.new("L19_ShowWorld") if not bpy.data.worlds else bpy.data.worlds[0]
sc.world = w
w.use_nodes = True
bg = next(x for x in w.node_tree.nodes if x.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.105, 0.120, 0.150, 1.0)
bg.inputs["Strength"].default_value = 1.2

bb = [o.matrix_world @ Vector(c) for o in parts.values() for c in o.bound_box]
lo = Vector([min(p[i] for p in bb) for i in range(3)])
hi = Vector([max(p[i] for p in bb) for i in range(3)])
center = (lo + hi) / 2
diag = (hi - lo).length

sun_d = bpy.data.lights.new("L19_ShowSun", "SUN")
sun_d.energy = 2.6
sun = bpy.data.objects.new("L19_ShowSun", sun_d)
sc.collection.objects.link(sun)
sun.location = center + Vector((diag, -diag, diag * 1.5))
sun.rotation_euler = (center - sun.location).to_track_quat("-Z", "Y").to_euler()
for nm, loc, en in (("Fill", (center.x - diag, center.y + diag * .4, center.z), 120000),
                    ("Rim", (center.x, center.y + diag, center.z + diag), 140000)):
    ld = bpy.data.lights.new("L19_" + nm, "AREA")
    ld.energy, ld.shape, ld.size = en, "DISK", diag * 0.9
    o = bpy.data.objects.new("L19_" + nm, ld)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (center - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

cd = bpy.data.cameras.new("L19_ShowCam")
cd.type = "ORTHO"
cd.ortho_scale = diag * 1.35
cam = bpy.data.objects.new("L19_ShowCam", cd)
sc.collection.objects.link(cam)
sc.camera = cam
cam.location = center + Vector((1.0, -1.35, 0.85)).normalized() * diag * 2.6
cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()

cut = json.load(open(os.path.join(HERE, "l19_cut_report.json"), encoding="utf-8"))
n = Vector(cut["plane_fit"]["n"]).normalized()

for tag, path in (("joined", os.path.join(HERE, "L19_showcase_2件贴合.png")),
                  ("exploded", os.path.join(HERE, "L19_showcase_2件爆炸.png"))):
    for o in parts.values():
        o.location = (0, 0, 0)
    if tag == "exploded":
        parts["A"].location = n * 14.0
        parts["B"].location = -n * 14.0
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDER", tag, os.path.getsize(path), flush=True)

# 保存为贴合状态，两件均可单独选中
for o in parts.values():
    o.location = (0, 0, 0)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            sp = area.spaces.active
            sp.shading.type = "SOLID"
            sp.shading.color_type = "MATERIAL"
            sp.overlay.show_extras = False
            sp.overlay.show_relationship_lines = False
            sp.region_3d.view_location = center
            sp.region_3d.view_distance = diag * 1.9
bpy.context.view_layer.objects.active = parts["A"]
for o in bpy.context.selected_objects:
    o.select_set(False)
parts["A"].select_set(True)
bpy.ops.wm.save_as_mainfile(filepath=OUT)

rep = dict(blend=OUT, blend_bytes=os.path.getsize(OUT),
           objects={t: dict(name=o.name, faces=len(o.data.polygons),
                            vertices=len(o.data.vertices))
                    for t, o in parts.items()},
           diag=round(diag, 4), ortho_scale=round(cd.ortho_scale, 4),
           joined=os.path.join(HERE, "L19_showcase_2件贴合.png"),
           exploded=os.path.join(HERE, "L19_showcase_2件爆炸.png"),
           note="两件独立对象，选中状态保存为上半件；未做布尔/合并/删面")
json.dump(rep, open(os.path.join(HERE, "l19_cut_showcase_report.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print("DONE", json.dumps(rep, ensure_ascii=False)[:500], flush=True)
