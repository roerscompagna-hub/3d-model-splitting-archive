#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 B2：由画线器产物 demo_seam_slanted.json 的拟合平面驱动，
把 500k 面单一水密壳真切割成 2 个独立封闭实体。

不做水平切割（用户已否定）；平面倾斜 9.65°，来自闭环点 PCA 拟合。
用半空间布尔（INTERSECT / DIFFERENCE, EXACT），得到天然水密的两块。
"""
import json
import math
import os
import struct
import time

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__)) or os.getcwd()
SRC = (r"<LOCAL_PATH>\微信\xwechat_files\<WXID>"
       r"\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl")
SEAM = os.environ.get("L19_SEAM_JSON",
                      os.path.join(HERE, "demo_seam_slanted.json"))
SCALE = 100.0
BOX = 800.0

seam = json.load(open(SEAM, encoding="utf-8"))
pf = seam["plane_fit"]
n = Vector(pf["n"]).normalized()
c = Vector(pf["c"])
print("SEAM PLANE n", list(n), "c", list(c), "tilt", pf["tilt_deg"], flush=True)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

bpy.ops.wm.stl_import(filepath=SRC)
base = next(o for o in bpy.context.scene.objects if o.type == "MESH")
base.name = "L19_源壳_500k"
base.scale = (SCALE,) * 3
bpy.context.view_layer.objects.active = base
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
V0, F0 = len(base.data.vertices), len(base.data.polygons)

# 半空间切割体：局部 -Z 面恰好落在拟合平面上
bpy.ops.mesh.primitive_cube_add(size=BOX, location=c + n * (BOX / 2))
box = bpy.context.object
box.name = "L19_半空间切割体"
box.rotation_mode = "QUATERNION"
box.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(n)


def clone(tag):
    o = base.copy()
    o.data = base.data.copy()
    bpy.context.scene.collection.objects.link(o)
    o.name = tag
    return o


def apply_bool(o, operation):
    m = o.modifiers.new("L19_斜平面布尔", "BOOLEAN")
    m.operation = operation
    m.solver = "EXACT"
    m.object = box
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=m.name)


t0 = time.time()
upper = clone("L19_Part_A_上半")
t = time.time()
apply_bool(upper, "INTERSECT")
tA = time.time() - t
print("BOOL INTERSECT", round(tA, 1), "s faces", len(upper.data.polygons), flush=True)

lower = clone("L19_Part_B_下半")
t = time.time()
apply_bool(lower, "DIFFERENCE")
tB = time.time() - t
print("BOOL DIFFERENCE", round(tB, 1), "s faces", len(lower.data.polygons), flush=True)

# 移除切割体与源壳，只留两件
bpy.data.objects.remove(box, do_unlink=True)
bpy.data.objects.remove(base, do_unlink=True)


def triangulate_o(o):
    """布尔切面是 ngon，必须先三角化；否则导出 STL 丢面、壳不封闭。"""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.triangulate(bm, faces=list(bm.faces),
                          quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def mesh_arrays(o):
    me = o.data
    nv = len(me.vertices)
    verts = np.empty((nv, 3), dtype=np.float64)
    me.vertices.foreach_get("co", verts.reshape(-1))
    M = np.array(o.matrix_world)
    verts = verts @ M[:3, :3].T + M[:3, 3]
    tris = [p.vertices for p in me.polygons if len(p.vertices) == 3]
    nquad = sum(1 for p in me.polygons if len(p.vertices) != 3)
    faces = np.asarray(tris, dtype=np.int64)
    return verts, faces, nquad


def write_stl(path, verts, faces, name):
    tri = verts[faces].astype(np.float32)
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    ln[ln == 0] = 1.0
    nrm = nrm / ln[:, None]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec = np.zeros(len(faces), dtype=dt)
    rec["n"], rec["v"] = nrm, tri
    header = (name.encode("ascii", "replace") + b" " * 80)[:80]
    assert len(header) == 80, "STL 二进制 header 必须严格 80 字节"
    with open(path, "wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(faces)))
        f.write(rec.tobytes())
    return os.path.getsize(path)


parts = {}
for tag, o in (("A", upper), ("B", lower)):
    before_polys = len(o.data.polygons)
    triangulate_o(o)
    verts, faces, nquad = mesh_arrays(o)
    path = os.path.join(HERE, f"L19_cut_part_{tag}.stl")
    size = write_stl(path, verts, faces, tag)
    bb = np.stack([verts.min(0), verts.max(0)])
    parts[tag] = dict(name=o.name, stl=path, bytes=size,
                      vertices=int(len(verts)), faces=int(len(faces)),
                      boolean_polygons=int(before_polys),
                      non_tri_polygons=int(nquad),
                      bounds_min=bb[0].round(4).tolist(),
                      bounds_max=bb[1].round(4).tolist())
    print("PART", tag, parts[tag], flush=True)

# 分色 + 爆炸渲染
def color_mat(name, rgba):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Metallic"].default_value = 0.1
    b.inputs["Roughness"].default_value = 0.55
    return m

upper.data.materials.clear()
upper.data.materials.append(color_mat("L19_A_暖橙", (0.92, 0.48, 0.22, 1.0)))
lower.data.materials.clear()
lower.data.materials.append(color_mat("L19_B_青蓝", (0.24, 0.58, 0.82, 1.0)))

sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE_NEXT"
try:
    sc.view_settings.view_transform = "Standard"
except Exception:
    pass
sc.render.resolution_x = sc.render.resolution_y = 1100
sc.render.image_settings.file_format = "PNG"
world = bpy.data.worlds.new("L19_Cut_World") if not bpy.data.worlds else bpy.data.worlds[0]
sc.world = world
world.use_nodes = True
bg = next(x for x in world.node_tree.nodes if x.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.105, 0.120, 0.150, 1.0)
bg.inputs["Strength"].default_value = 1.2

bb_all = np.array([np.array(parts[t]["bounds_min"]) for t in "AB"] +
                  [np.array(parts[t]["bounds_max"]) for t in "AB"])
lo, hi = bb_all.min(0), bb_all.max(0)
center = Vector((lo + hi) / 2)
diag = float(np.linalg.norm(hi - lo))

sun_d = bpy.data.lights.new("L19_Cut_Sun", "SUN")
sun_d.energy = 2.6
sun = bpy.data.objects.new("L19_Cut_Sun", sun_d)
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

cd = bpy.data.cameras.new("L19_Cut_Cam")
cd.type = "ORTHO"
cd.ortho_scale = diag * 1.42
cam = bpy.data.objects.new("L19_Cut_Cam", cd)
sc.collection.objects.link(cam)
sc.camera = cam
cam.location = center + Vector((1.0, -1.35, 0.85)).normalized() * diag * 2.6
cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()

upper.location = Vector((0, 0, 0))
lower.location = Vector((0, 0, 0))
sc.render.filepath = os.path.join(HERE, "L19_切割后贴合.png")
bpy.ops.render.render(write_still=True)

EXPLODE = 14.0
upper.location = n * EXPLODE
lower.location = -n * EXPLODE
sc.render.filepath = os.path.join(HERE, "L19_切割后爆炸.png")
bpy.ops.render.render(write_still=True)

rep = dict(
    source=SRC, seam=SEAM, scale=SCALE,
    plane_fit=pf, seam_stats=seam["stats"],
    plane_from="闭环点 PCA 最小二乘拟合，非预设常数",
    cutter=dict(size=BOX, normal=[float(x) for x in n],
                origin=[float(x) for x in c],
                note="局部 -Z 面落在拟合平面上，斜面 9.65°，非水平切割"),
    source_faces=F0, source_vertices=V0,
    boolean_times_s=dict(INTERSECT=round(tA, 2), DIFFERENCE=round(tB, 2)),
    parts=parts,
    rendered=dict(joined=os.path.join(HERE, "L19_切割后贴合.png"),
                  exploded=os.path.join(HERE, "L19_切割后爆炸.png"),
                  explode_mm=EXPLODE),
    elapsed_s=round(time.time() - t0, 1),
    note="半空间布尔产出天然封闭实体；水密/边界边/体积守恒由 l19_verify_cut.py 独立复验")
json.dump(rep, open(os.path.join(HERE, "l19_cut_report.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print("DONE", rep["elapsed_s"], "s", flush=True)
