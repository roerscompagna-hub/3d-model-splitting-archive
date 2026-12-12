"""Blender 4.4.3 后台脚本 · R1/R2 版
把 23 件 STL 变成 Blender 原生工程：光滑外壳 + 真骨架 + 刚性绑定 + 分色材质，
产出严格 flat/smooth 对照、装配/爆炸渲染、主 GLB、以及**闭合曲面 LOD**（供离线查看器）。

用法：
  blender.exe --background --factory-startup --python build_blend.py

R2 修正：flat 对照必须在 Shade Smooth / Weighted Normal **之前**渲染；
         上一版在 WN apply 之后才切 use_smooth=False，自定义法线覆盖了开关，
         导致两图只差 1.76% 像素，对照无效。
R1 修正：LOD 用 DECIMATE（闭合曲面，无抽面孔洞），不再用「抽面」制造碎片观感。
另修：把 23 个物体 parent 到 Armature，消除 glTF 导出警告。
"""
import bpy
import os
import json
import math
import time
from mathutils import Vector

BASE = r"<LOCAL_PATH>\13-绑骨拆分-23件刚性蒙皮"
MANIFEST = os.path.join(BASE, "manifest.json")
OUT_BLEND = os.path.join(BASE, "parts_rigged.blend")
OUT_GLB = os.path.join(BASE, "parts_blender_smooth.glb")
OUT_LOD = os.path.join(BASE, "parts_lod.glb")
REPORT = os.path.join(BASE, "blender_build_report.json")
RENDER = dict(flat=os.path.join(BASE, "blender_flat.png"),
              smooth=os.path.join(BASE, "blender_smooth.png"),
              exploded=os.path.join(BASE, "blender_exploded.png"))
LOD_RATIO = 0.06

T0 = time.time()
M = json.load(open(MANIFEST, encoding="utf-8"))
PARTS, BONES, NC = M["parts"], M["bones"], len(M["parts"])


def log(m):
    print("[%.1fs] %s" % (time.time() - T0, m), flush=True)


def srgb2lin(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def shoot(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    log("render -> " + os.path.basename(path))


# ---------------------------------------------------------------- 清场
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0
center = Vector((0.0, 0.0, 0.44))

# ---------------------------------------------------------------- 1 导入
log("导入 23 个 STL ...")
objects = []
for r in PARTS:
    before = set(bpy.data.objects)
    bpy.ops.wm.stl_import(filepath=os.path.join(BASE, r["file"]))
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    assert len(new) == 1
    ob = new[0]
    ob.name, ob.data.name = r["name"], r["name"] + "_mesh"
    assert len(ob.data.polygons) == r["faces"]
    objects.append(ob)
TOTAL_FACES = sum(len(o.data.polygons) for o in objects)
log("导入完成 %d 面" % TOTAL_FACES)

# ---------------------------------------------------------------- 2 相机 / 灯光 / 渲染设置（提前，供公平对照）
cam_data = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
cam.location = center + Vector((1.15, -1.45, 0.78))
cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
cam_data.type = "ORTHO"
cam_data.ortho_scale = 1.20
scene.camera = cam

world = bpy.data.worlds.new("StudioWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (0.72, 0.74, 0.78, 1.0)
bg.inputs["Strength"].default_value = 0.75


def area(name, loc, energy, size):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy, ld.shape, ld.size = energy, "DISK", size
    lo = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(lo)
    lo.location = center + Vector(loc)
    lo.rotation_euler = (center - lo.location).to_track_quat("-Z", "Y").to_euler()


area("Key", (1.0, -1.2, 1.6), 260, 1.1)
area("Fill", (-1.3, -0.7, 0.5), 130, 1.4)
area("Rim", (-0.4, 1.2, 1.0), 190, 0.9)

scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.render.resolution_x = scene.render.resolution_y = 1100
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
try:
    scene.eevee.taa_render_samples = 64
except AttributeError:
    pass
scene.view_settings.view_transform = "AgX"

# ---------------------------------------------------------------- 3 分色材质（flat / smooth 两图共用，公平）
log("23 个分色材质 ...")
for ob, r in zip(objects, PARTS):
    rgb = r["rgb"]
    mat = bpy.data.materials.new("M_" + r["name"])
    lin = [srgb2lin(c) for c in rgb]
    mat.diffuse_color = (*lin, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*lin, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.42
    ob.data.materials.append(mat)

# ---------------------------------------------------------------- 4 R2：严格 flat 对照（未做任何光滑处理）
flat_ratio = sum(1 for o in objects for p in o.data.polygons if not p.use_smooth) / TOTAL_FACES
log("flat 对照：use_smooth=False 占比 %.1f%%" % (flat_ratio * 100))
shoot(RENDER["flat"])

# ---------------------------------------------------------------- 5 光滑外壳
log("Shade Smooth + Weighted Normal ...")
for ob in objects:
    me = ob.data
    for p in me.polygons:
        p.use_smooth = True
    for nm in ("sharp_edge", "sharp_face"):
        a = me.attributes.get(nm)
        if a is not None:
            try:
                me.attributes.remove(a)
            except Exception:
                pass
    me.update()
    mod = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    mod.mode, mod.weight, mod.keep_sharp = "FACE_AREA", 50, True
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    ob.select_set(False)
smooth_ratio = sum(1 for o in objects for p in o.data.polygons if p.use_smooth) / TOTAL_FACES

dev_samples = []
for ob in objects[:5]:
    me = ob.data
    cn = me.corner_normals
    ds = []
    for pi in range(0, len(me.polygons), max(1, len(me.polygons) // 2000)):
        p = me.polygons[pi]
        for li in p.loop_indices:
            ds.append(math.degrees(math.acos(max(-1., min(1., cn[li].vector.dot(p.normal))))))
    dev_samples.append(dict(part=ob.name, mean_deg=round(sum(ds) / len(ds), 3),
                            max_deg=round(max(ds), 3)))
log("use_smooth 后 %.1f%%；角法线偏差 %s" % (smooth_ratio * 100, dev_samples[0]))

# ---------------------------------------------------------------- 6 骨架 + 刚性绑定 + parent
log("建 Armature 并绑定 ...")
arm_data = bpy.data.armatures.new("PartRig")
arm = bpy.data.objects.new("PartRig", arm_data)
scene.collection.objects.link(arm)
bpy.ops.object.select_all(action="DESELECT")
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
bc = {b["name"]: Vector(b["centroid"]) for b in BONES}
for b in BONES:
    eb = arm_data.edit_bones.new(b["name"])
    eb.head = bc[b["name"]]
    eb.tail = bc[b["name"]] + Vector((0, 0, 0.035))
    eb["part"] = b["part"]
for b in BONES:
    if b["parent"]:
        arm_data.edit_bones[b["name"]].parent = arm_data.edit_bones[b["parent"]]
        arm_data.edit_bones[b["name"]].use_connect = False
bpy.ops.object.mode_set(mode="OBJECT")
arm.show_in_front = True
arm_data.display_type = "OCTAHEDRAL"

bind_check = []
for ob, r in zip(objects, PARTS):
    vg = ob.vertex_groups.new(name=r["bone"])
    n = len(ob.data.vertices)
    for s in range(0, n, 20000):
        vg.add(list(range(s, min(s + 20000, n))), 1.0, "REPLACE")
    mod = ob.modifiers.new("RigidBind", "ARMATURE")
    mod.object = arm
    mod.use_vertex_groups = True
    # glTF 导出要求 skinned mesh 的 parent 是 Armature（否则报警告）
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()
    bind_check.append(dict(part=ob.name, bone=r["bone"], verts=n,
                           groups=len(ob.vertex_groups),
                           armature_mods=sum(1 for m in ob.modifiers if m.type == "ARMATURE"),
                           parent=ob.parent.name if ob.parent else None))
assert all(x["groups"] == 1 and x["armature_mods"] == 1 and x["parent"] == "PartRig"
           for x in bind_check)
log("23/23 绑定完成，parent=PartRig")

# 摆姿势自检
ob0 = objects[0]
pbone = arm.pose.bones[ob0.vertex_groups[0].name]
before_w = ob0.matrix_world @ ob0.data.vertices[0].co
pbone.rotation_mode = "XYZ"
pbone.rotation_euler[2] = math.radians(25)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
ev = ob0.evaluated_get(dg)
mev = ev.to_mesh()
pose_delta = float(((ev.matrix_world @ mev.vertices[0].co) - before_w).length)
ev.to_mesh_clear()
pbone.rotation_euler[2] = 0.0
bpy.context.view_layer.update()
log("摆姿势自检 25° -> 顶点位移 %.6f" % pose_delta)

# ---------------------------------------------------------------- 7 渲染 smooth / 爆炸
shoot(RENDER["smooth"])
offsets = []
for ob, r in zip(objects, PARTS):
    d = Vector(r["centroid"]) - center
    off = d.normalized() * (0.16 + 0.30 * (d.length / 0.5)) if d.length > 1e-9 else Vector((0, 0, .1))
    ob.location = ob.location + off
    offsets.append(tuple(round(float(x), 4) for x in off))
shoot(RENDER["exploded"])
for ob, off in zip(objects, offsets):
    ob.location = ob.location - Vector(off)

# ---------------------------------------------------------------- 8 保存 / 导出主 GLB
log("保存 .blend ...")
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, compress=True)
log("导出主 GLB ...")
bpy.ops.object.select_all(action="DESELECT")
try:
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format="GLB",
                              export_skins=True, export_normals=True,
                              export_yup=True, export_apply=False,
                              export_materials="EXPORT", use_selection=False)
except TypeError as e:
    log("gltf 参数回退: %s" % e)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format="GLB")

# ---------------------------------------------------------------- 9 R1：闭合曲面 LOD（DECIMATE，不抽面）
log("生成闭合曲面 LOD ratio=%.3f ..." % LOD_RATIO)
lod_objs = []
for ob in objects:
    cp = ob.copy()
    cp.data = ob.data.copy()
    cp.name = "LOD_" + ob.name
    scene.collection.objects.link(cp)
    cp.parent = None
    cp.matrix_world = ob.matrix_world.copy()
    for m in list(cp.modifiers):
        cp.modifiers.remove(m)
    cp.vertex_groups.clear()
    dec = cp.modifiers.new("Dec", "DECIMATE")
    dec.ratio = LOD_RATIO
    dec.use_collapse_triangulate = True
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = cp
    cp.select_set(True)
    bpy.ops.object.modifier_apply(modifier=dec.name)
    for p in cp.data.polygons:
        p.use_smooth = True
    cp.data.update()
    lod_objs.append(cp)
LOD_FACES = sum(len(o.data.polygons) for o in lod_objs)
log("LOD 面数 %d (%.2f%%)" % (LOD_FACES, 100 * LOD_FACES / TOTAL_FACES))
bpy.ops.object.select_all(action="DESELECT")
for o in lod_objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = lod_objs[0]
try:
    bpy.ops.export_scene.gltf(filepath=OUT_LOD, export_format="GLB",
                              use_selection=True, export_normals=True,
                              export_materials="EXPORT", export_yup=True)
except TypeError:
    bpy.ops.export_scene.gltf(filepath=OUT_LOD, export_format="GLB", use_selection=True)
for o in lod_objs:
    bpy.data.objects.remove(o, do_unlink=True)

# ---------------------------------------------------------------- 10 报告
report = dict(
    blender=bpy.app.version_string, round="R1+R2",
    total_faces=TOTAL_FACES, part_count=NC,
    flat_shading_ratio_before=round(float(flat_ratio), 6),
    smooth_shading_ratio_after=round(float(smooth_ratio), 6),
    corner_normal_deviation=dev_samples,
    bones=len(arm_data.bones), root_bone=M["root_bone"],
    pose_test_rotation_deg=25, pose_test_vertex_world_delta=pose_delta,
    bind_check=bind_check,
    lod_ratio=LOD_RATIO, lod_faces=LOD_FACES,
    lod_reduction=round(1 - LOD_FACES / TOTAL_FACES, 6),
    engine=scene.render.engine,
    render_size=[scene.render.resolution_x, scene.render.resolution_y],
    outputs=dict(blend=os.path.basename(OUT_BLEND), glb=os.path.basename(OUT_GLB),
                 lod=os.path.basename(OUT_LOD),
                 **{k: os.path.basename(v) for k, v in RENDER.items()}))
for tag, p in [("blend", OUT_BLEND), ("glb", OUT_GLB), ("lod", OUT_LOD)] + list(RENDER.items()):
    report["bytes_" + tag] = os.path.getsize(p) if os.path.exists(p) else 0
json.dump(report, open(REPORT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
log("完成 -> " + os.path.basename(REPORT))
