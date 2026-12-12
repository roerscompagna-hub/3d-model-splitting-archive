#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 扩展：用非共面曲面切割体对 500k 高模做布尔，输出独立的两件。

cutter 是「膜上方」实体（底面为 Delaunay 高度场膜），
INTERSECT = 膜上方件（头），DIFFERENCE = 膜下方件（身体+底座）。
输出全部带 curved 前缀，绝不覆盖 L19 已成功的平面切割产物。
"""
import json
import os
import struct
import time

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__)) or os.getcwd()
SRC = (r"<LOCAL_PATH>\微信\xwechat_files\<WXID>"
       r"\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl")
CUTTER = os.environ.get("L19_CUTTER_STL",
                        os.path.join(HERE, "L19_curved_cutter_v2.stl"))
SCALE = 100.0

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.wm.stl_import(filepath=SRC)
base = next(o for o in bpy.context.scene.objects if o.type == "MESH")
base.name = "L19_源壳"
base.scale = (SCALE,) * 3
bpy.context.view_layer.objects.active = base
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

bpy.ops.wm.stl_import(filepath=CUTTER)
cut_obj = next(o for o in bpy.context.scene.objects
               if o.type == "MESH" and o.name != base.name)
cut_obj.name = "L19_曲面切割体"
V0, F0 = len(base.data.vertices), len(base.data.polygons)
print("SRC", V0, F0, "CUTTER", len(cut_obj.data.vertices),
      len(cut_obj.data.polygons), flush=True)


def clone(tag):
    o = base.copy()
    o.data = base.data.copy()
    bpy.context.scene.collection.objects.link(o)
    o.name = tag
    return o


def apply_bool(o, op):
    m = o.modifiers.new("L19_曲面布尔", "BOOLEAN")
    m.operation, m.solver, m.object = op, "EXACT", cut_obj
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=m.name)


def tri_and_export(o, path):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.triangulate(bm, faces=list(bm.faces),
                          quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    nv = len(o.data.vertices)
    v = np.empty((nv, 3), np.float64)
    o.data.vertices.foreach_get("co", v.reshape(-1))
    M = np.array(o.matrix_world)
    v = v @ M[:3, :3].T + M[:3, 3]
    f = np.asarray([p.vertices[:] for p in o.data.polygons], np.int64)
    t = v[f].astype(np.float32)
    nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    ln = np.linalg.norm(nr, axis=1)
    ln[ln == 0] = 1.0
    nr /= ln[:, None]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec = np.zeros(len(f), dtype=dt)
    rec["n"], rec["v"] = nr, t
    hdr = (o.name.encode("ascii", "replace") + b" " * 80)[:80]
    with open(path, "wb") as fh:
        fh.write(hdr)
        fh.write(struct.pack("<I", len(f)))
        fh.write(rec.tobytes())
    return dict(vertices=int(nv), faces=int(len(f)), bytes=os.path.getsize(path),
                bounds_min=v.min(0).round(4).tolist(),
                bounds_max=v.max(0).round(4).tolist())


t0 = time.time()
res = {}
for tag, op in (("A", "INTERSECT"), ("B", "DIFFERENCE")):
    o = clone(f"L19_curved_part_{tag}")
    t = time.time()
    apply_bool(o, op)
    el = time.time() - t
    p = os.path.join(HERE, f"L19_curved_part_{tag}.stl")
    res[tag] = dict(operation=op, elapsed_s=round(el, 2), stl=p,
                    **tri_and_export(o, p))
    print("BOOL", tag, op, round(el, 1), "s", res[tag]["faces"], "faces", flush=True)

bpy.data.objects.remove(cut_obj, do_unlink=True)
bpy.data.objects.remove(base, do_unlink=True)

# 分色渲染（贴合 + 爆炸）
def mat(name, rgba):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Metallic"].default_value = 0.1
    return m

objs = {t: next(o for o in bpy.context.scene.objects if o.name == f"L19_curved_part_{t}")
        for t in "AB"}
objs["A"].data.materials.clear()
objs["A"].data.materials.append(mat("L19_c_A", (0.92, 0.48, 0.22, 1.0)))
objs["B"].data.materials.clear()
objs["B"].data.materials.append(mat("L19_c_B", (0.24, 0.58, 0.82, 1.0)))
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE_NEXT"
try:
    sc.view_settings.view_transform = "Standard"
except Exception:
    pass
sc.render.resolution_x = sc.render.resolution_y = 1000
sc.render.image_settings.file_format = "PNG"
w = bpy.data.worlds.new("L19c_W") if not bpy.data.worlds else bpy.data.worlds[0]
sc.world = w
w.use_nodes = True
next(x for x in w.node_tree.nodes if x.type == "BACKGROUND").inputs[
    "Color"].default_value = (0.105, 0.120, 0.150, 1.0)
bb = [o.matrix_world @ Vector(c) for o in objs.values() for c in o.bound_box]
lo = Vector([min(p[i] for p in bb) for i in range(3)])
hi = Vector([max(p[i] for p in bb) for i in range(3)])
center, diag = (lo + hi) / 2, (hi - lo).length
sd = bpy.data.lights.new("L19c_Sun", "SUN")
sd.energy = 2.6
sun = bpy.data.objects.new("L19c_Sun", sd)
sc.collection.objects.link(sun)
sun.location = center + Vector((diag, -diag, diag * 1.5))
sun.rotation_euler = (center - sun.location).to_track_quat("-Z", "Y").to_euler()
cd = bpy.data.cameras.new("L19c_Cam")
cd.type = "ORTHO"
cd.ortho_scale = diag * 1.4
cam = bpy.data.objects.new("L19c_Cam", cd)
sc.collection.objects.link(cam)
sc.camera = cam
cam.location = center + Vector((1, -1.35, .85)).normalized() * diag * 2.6
cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
for tag, path in (("joined", os.path.join(HERE, "L19_曲面切割贴合.png")),
                  ("exploded", os.path.join(HERE, "L19_曲面切割爆炸.png"))):
    for o in objs.values():
        o.location = (0, 0, 0)
    if tag == "exploded":
        objs["A"].location = Vector((0, 0, 14))
        objs["B"].location = Vector((0, 0, -14))
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDER", tag, os.path.getsize(path), flush=True)

rep = dict(source=SRC, cutter=CUTTER, scale=SCALE, source_faces=F0,
           curved_seam_rms_mm=json.load(open(os.path.join(
               HERE, "l19_curved_v2_report.json"), encoding="utf-8"))["coplanar_rms_mm"],
           parts=res,
           rendered=dict(joined=os.path.join(HERE, "L19_曲面切割贴合.png"),
                         exploded=os.path.join(HERE, "L19_曲面切割爆炸.png")),
           elapsed_s=round(time.time() - t0, 1),
           note="独立输出，不覆盖平面切割产物；水密/体积守恒由独立复验脚本判定")
json.dump(rep, open(os.path.join(HERE, "l19_curved_cut_report.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print("DONE", rep["elapsed_s"], "s", flush=True)
