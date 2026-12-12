"""L13 构建 parts_v3.blend：量化驱动的骨架旋转约束 + 可选补齐/替换候选。

从 parts_v2.blend 出发，不改任何主网格顶点、不改骨骼 rest pose、不改层级。
- LIMIT_ROTATION：每根骨每轴的正负安全角来自 pose_limits.json（正负双向扫描）
- 候选对象：4 个孤件镜像 + 6 个单侧镜像替换，单独 Collection、默认全部隐藏
- 相机改为完整取景的正交相机，打开即所见
"""
import json
import math
import os

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
LIMITS = json.load(open(os.path.join(HERE, 'pose_limits_v4.json'), encoding='utf-8'))
CAND = json.load(open(os.path.join(HERE, 'candidate_analysis.json'), encoding='utf-8'))
STRUCT = json.load(open(os.path.join(HERE, 'structure_v2.json'), encoding='utf-8'))
PLANE = float(CAND['mirror_plane_x'])

arm = bpy.data.objects['PartRig']
scene = bpy.context.scene
NAMES = STRUCT['names']

# ---------------- 1. 骨架旋转约束 ----------------
n_con = 0
locked_axes = []
summary = {}
BASE_INSIDE = float(LIMITS['rest_baseline'])
THR_STRICT = float(LIMITS['threshold'])
THR_LOOSE = int(BASE_INSIDE * 0.15)


def loose_safe(seq):
    """按 15% 容差重算安全角，供用户按需放宽（写入骨自定义属性，不默认启用）。"""
    s = 0
    for q in seq:
        if q['delta'] > THR_LOOSE:
            break
        s = q['deg']
    return s


for pb in arm.pose.bones:
    for c in list(pb.constraints):
        if c.name.startswith('L13_LIMIT'):
            pb.constraints.remove(c)
    pb.rotation_mode = 'QUATERNION'   # 与压力测试注入方式一致；两种模式约束都生效
    d = LIMITS['bones'][pb.name]
    c = pb.constraints.new('LIMIT_ROTATION')
    c.name = 'L13_LIMIT_' + pb.name
    c.owner_space = 'LOCAL'
    c.use_transform_limit = True
    rec = {}
    for ax, key in [('x', 'X'), ('y', 'Y'), ('z', 'Z')]:
        pos = int(d[key]['pos']['safe_deg'])
        neg = int(d[key]['neg']['safe_deg'])
        setattr(c, 'use_limit_' + ax, True)
        setattr(c, 'min_' + ax, math.radians(-neg))
        setattr(c, 'max_' + ax, math.radians(pos))
        rec[key] = dict(pos=pos, neg=neg,
                        loose_pos=loose_safe(d[key]['pos']['seq']),
                        loose_neg=loose_safe(d[key]['neg']['seq']))
        if pos == 0 and neg == 0:
            locked_axes.append((pb.name, key))
    pb['L13_source'] = 'pose_scan_signed.py / delta_inside > 5% rest'
    pb['L13_loose_limits_json'] = json.dumps(
        {k: [v['loose_pos'], v['loose_neg']] for k, v in rec.items()})
    pb['L13_loose_threshold_inside'] = THR_LOOSE
    summary[pb.name] = rec
    n_con += 1
print('CONSTRAINTS', n_con, 'fully_locked_axes', len(locked_axes), locked_axes, flush=True)

# ---------------- 2. 候选 Collection ----------------
COLL_NAME = '07_CANDIDATES 候选（默认隐藏）'
coll = bpy.data.collections.get(COLL_NAME)
if coll:
    for o in list(coll.objects):
        bpy.data.objects.remove(o, do_unlink=True)
else:
    coll = bpy.data.collections.new(COLL_NAME)
    scene.collection.children.link(coll)


def make_mat(name, rgb):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.diffuse_color = (rgb[0], rgb[1], rgb[2], 1.0)
    m.use_nodes = True
    for nd in m.node_tree.nodes:
        if nd.type == 'BSDF_PRINCIPLED':
            nd.inputs['Base Color'].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
            nd.inputs['Roughness'].default_value = 0.55
    return m


mat_mirror = make_mat('CANDIDATE_Mirror', (1.0, 0.32, 0.16))
mat_replace = make_mat('CANDIDATE_Replace', (0.35, 0.85, 1.0))


def make_mirror(src_name, new_name, mat):
    src = bpy.data.objects[src_name]
    me = src.data.copy()
    me.name = new_name + '_mesh'
    M = src.matrix_world.copy()
    inv = M.inverted()
    for v in me.vertices:
        p = M @ v.co
        p.x = 2.0 * PLANE - p.x
        v.co = inv @ p
    # 镜像反转手性 -> 翻转三角绕序，保证法线朝外
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bm.to_mesh(me)
    bm.free()
    me.update()
    o = bpy.data.objects.new(new_name, me)
    o.matrix_world = M
    coll.objects.link(o)
    me.materials.clear()
    me.materials.append(mat)
    o.hide_render = True
    o.hide_viewport = True
    o.hide_set(True)
    o['L13_kind'] = 'mirror' if mat is mat_mirror else 'sym_replace'
    o['L13_source_part'] = src_name
    o['L13_mirror_plane_x'] = PLANE
    return o


mirror_objs = []
for rec in CAND['singleton']:
    o = make_mirror(rec['name'], rec['candidate'], mat_mirror)
    mirror_objs.append(o.name)
    print('CAND_MIRROR', o.name, 'from', rec['name'], flush=True)

replace_objs = []
for rec in CAND['sym_replace']:
    for opt in rec['options']:
        src = NAMES[f'part_{opt["template"]:02d}']
        dst = NAMES[f'part_{opt["replace"]:02d}']
        nm = f'SYMREPLACE_{src}_over_{dst}'
        o = make_mirror(src, nm, mat_replace)
        replace_objs.append(o.name)
        print('CAND_REPLACE', o.name, flush=True)

# ---------------- 3. 打开即所见的相机 ----------------
main_meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.name not in coll.objects]
cam = scene.camera
pts = [o.matrix_world @ Vector(c) for o in main_meshes for c in o.bound_box]
lo = Vector((min(p[k] for p in pts) for k in range(3)))
hi = Vector((max(p[k] for p in pts) for k in range(3)))
center = (lo + hi) * 0.5
diag = (hi - lo).length
direction = Vector((0.62, -1.0, 0.38)).normalized()
cam.data.type = 'ORTHO'
cam.data.ortho_scale = diag * 1.22
cam.location = center + direction * diag * 2.2
cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam.data.clip_end = max(100.0, diag * 20)
scene.render.engine = 'BLENDER_WORKBENCH'
sh = scene.display.shading
sh.light = 'STUDIO'
sh.color_type = 'MATERIAL'
sh.show_shadows = True
sh.show_cavity = True
sh.cavity_type = 'BOTH'
sh.show_specular_highlight = False
sh.background_type = 'VIEWPORT'
sh.background_color = (0.10, 0.11, 0.15)
scene.render.resolution_x = 1200
scene.render.resolution_y = 1100
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.film_transparent = False
scene.view_settings.view_transform = 'Standard'
print('CAM', round(cam.data.ortho_scale, 4), 'diag', round(diag, 4), flush=True)

# ---------------- 4. 保存（rest pose、候选全隐藏） ----------------
for pb in arm.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)
bpy.context.view_layer.update()
out = os.path.join(HERE, 'parts_v4.blend')
bpy.ops.wm.save_as_mainfile(filepath=out)
print('SAVED', out, os.path.getsize(out), flush=True)

json.dump(dict(constraints=n_con, locked_axes=locked_axes, limits=summary,
               mirror_plane_x=PLANE,
               candidate_mirrors=mirror_objs, candidate_replaces=replace_objs,
               camera_ortho_scale=cam.data.ortho_scale),
          open(os.path.join(HERE, 'v4_build_report.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
