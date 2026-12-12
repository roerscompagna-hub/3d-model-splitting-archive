"""修复源模型里「装甲件嵌入躯干」造成的实体互穿 / Z-fighting。

做法：把主体件沿法线外扩 CLEARANCE 作为切割体，从外挂件里做 Boolean DIFFERENCE，
      切掉原本藏在主体内部的几何，留出均匀装配间隙。
      只改这两件，其余 21 件与骨架层级原样保留；原工程不覆盖，另存 parts_fixed.blend。

blender.exe -b parts_showcase.blend --python fix_clash.py
"""
import json
import math
import os

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
CLEARANCE = 0.0006          # 文件原始坐标单位；约为装配间隙中位数 0.000288 的 2 倍

# (外挂件, 主体件)：从外挂件里减去主体件的膨胀壳
PAIRS = [(2, 13), (5, 10)]
FOCUS = (2, 13)

scene = bpy.context.scene
meshes = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
cam = scene.camera
print("meshes", len(meshes), "camera", cam.name, flush=True)

# ---------------- 渲染设置 ----------------
scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.render.resolution_x = 900
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
try:
    scene.eevee.taa_render_samples = 48
except Exception:
    pass
cam.data.type = "ORTHO"
direction = Vector((1.0, -1.25, 0.42)).normalized()


def focus_camera(names, padding=1.15):
    pts = [meshes[n].matrix_world @ Vector(c) for n in names for c in meshes[n].bound_box]
    lo = Vector((min(p[k] for p in pts) for k in range(3)))
    hi = Vector((max(p[k] for p in pts) for k in range(3)))
    center = (lo + hi) * 0.5
    diag = (hi - lo).length
    cam.location = center + direction * diag * 2.0
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = diag * padding
    cam.data.clip_end = max(100.0, diag * 20)


def render(tag, only=None):
    if only is None:
        for o in meshes.values():
            o.hide_render = False
    else:
        for n, o in meshes.items():
            o.hide_render = n not in only
    scene.render.filepath = os.path.join(HERE, f"clash_{tag}.png")
    bpy.ops.render.render(write_still=True)
    print("RENDER", tag, flush=True)


def stats(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    vol = abs(bm.calc_volume(signed=True))
    n = dict(faces=len(obj.data.polygons), verts=len(obj.data.vertices),
             boundary_edges=boundary, nonmanifold_edges=nonmanifold, volume=vol)
    bm.free()
    return n


report = {"clearance": CLEARANCE, "pairs": [], "renders": []}

# ---------------- 修复前 ----------------
focus_camera([f"part_{FOCUS[0]:02d}", f"part_{FOCUS[1]:02d}"], padding=1.05)
render("before_pair", only={f"part_{FOCUS[0]:02d}", f"part_{FOCUS[1]:02d}"})
render("before_full")
report["renders"] += ["clash_before_pair.png", "clash_before_full.png"]

# ---------------- 逐对布尔修复 ----------------
for outer, inner in PAIRS:
    no, ni = f"part_{outer:02d}", f"part_{inner:02d}"
    target, body = meshes[no], meshes[ni]
    before = stats(target)
    print("PAIR", no, "<-", ni, "before", before, flush=True)

    cutter = body.copy()
    cutter.data = body.data.copy()
    cutter.name = f"Cutter_{inner:02d}"
    scene.collection.objects.link(cutter)
    # 沿顶点法线外扩，生成一个带间隙的切割体
    bm = bmesh.new()
    bm.from_mesh(cutter.data)
    bm.normal_update()
    for v in bm.verts:
        v.co = v.co + v.normal * CLEARANCE
    bm.to_mesh(cutter.data)
    bm.free()
    cutter.data.update()

    mod = target.modifiers.new(name="ClashClearance", type="BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    bpy.context.view_layer.objects.active = target
    target.select_set(True)
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
        applied = True
    except Exception as e:
        applied = False
        print("BOOLEAN_FAIL", no, type(e).__name__, str(e)[:200], flush=True)
    bpy.data.objects.remove(cutter, do_unlink=True)

    # Boolean 新增顶点重新赋 100% 刚性权重，保持绑骨语义
    if applied:
        vg = target.vertex_groups.get(f"J_{outer:02d}")
        if vg is None and target.vertex_groups:
            vg = target.vertex_groups[0]
        if vg is not None:
            vg.add(list(range(len(target.data.vertices))), 1.0, "REPLACE")

    after = stats(target)
    report["pairs"].append(dict(outer=no, inner=ni, applied=applied,
                                before=before, after=after,
                                face_delta=after["faces"] - before["faces"],
                                volume_delta=after["volume"] - before["volume"]))
    print("AFTER", no, after, "applied", applied, flush=True)

# ---------------- 修复后 ----------------
render("after_pair", only={f"part_{FOCUS[0]:02d}", f"part_{FOCUS[1]:02d}"})
render("after_full")
report["renders"] += ["clash_after_pair.png", "clash_after_full.png"]

for o in meshes.values():
    o.hide_render = False

# ---------------- 另存（不覆盖原工程） ----------------
dst = os.path.join(HERE, "parts_fixed.blend")
bpy.ops.wm.save_as_mainfile(filepath=dst, compress=True)
with open(os.path.join(HERE, "clash_fix_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print("SAVED", dst, flush=True)
