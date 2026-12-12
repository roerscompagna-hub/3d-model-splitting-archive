"""L13 跨文件复验：v2 -> v3 零几何/绑定姿态变更、约束值正确、约束确实生效。

blender.exe -b --python verify_v3.py
"""
import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.join(HERE, 'parts_v2.blend')
V4 = os.path.join(HERE, 'parts_v4.blend')
LIMITS = json.load(open(os.path.join(HERE, 'pose_limits_v4.json'), encoding='utf-8'))
V4DESIGN = json.load(open(os.path.join(HERE, 'v4_structure.json'), encoding='utf-8'))['parents']
PREFIX = ('MIRROR_', 'SYMREPLACE_')


def snapshot():
    meshes = [o for o in bpy.data.objects
              if o.type == 'MESH' and not o.name.startswith(PREFIX)]
    rec = {}
    for o in meshes:
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        rec[o.name] = dict(
            lo=[min(p[k] for p in pts) for k in range(3)],
            hi=[max(p[k] for p in pts) for k in range(3)],
            faces=len(o.data.polygons), verts=len(o.data.vertices),
            groups=[g.name for g in o.vertex_groups],
            mods=[m.type for m in o.modifiers])
    arm = bpy.data.objects['PartRig']
    bones = {b.name: dict(head=list(b.head_local), tail=list(b.tail_local),
                          parent=b.parent.name if b.parent else None)
             for b in arm.data.bones}
    return dict(meshes=rec, bones=bones)


bpy.ops.wm.open_mainfile(filepath=V2)
a = snapshot()
bpy.ops.wm.open_mainfile(filepath=V4)
b = snapshot()

geo = []
for n, x in a['meshes'].items():
    y = b['meshes'][n]
    dev = max(max(abs(x['lo'][k] - y['lo'][k]), abs(x['hi'][k] - y['hi'][k]))
              for k in range(3))
    geo.append(dict(name=n, bbox_dev=dev,
                    faces_same=x['faces'] == y['faces'],
                    verts_same=x['verts'] == y['verts'],
                    groups_same=x['groups'] == y['groups'],
                    mods_same=x['mods'] == y['mods']))
geo_dev = max(g['bbox_dev'] for g in geo)
geo_ok = all(g['faces_same'] and g['verts_same'] and g['groups_same']
             and g['mods_same'] for g in geo)
print('GEOMETRY max_bbox_dev', geo_dev, 'all_identical', geo_ok,
      'parts', len(geo), flush=True)

bone_dev = max(max(abs(a['bones'][n]['head'][k] - b['bones'][n]['head'][k])
                   for k in range(3)) for n in a['bones'])
parent_match = (all(b['bones'].get(n, {}).get('parent') == p
                    for n, p in V4DESIGN.items()) and
                b['bones']['CORE_Torso']['parent'] is None)
print('REST_POSE max_bone_dev', bone_dev, 'parents_match_v4', parent_match, flush=True)

# ---- 约束值 ----
arm = bpy.data.objects['PartRig']
con_ok = True
con_count = 0
for pb in arm.pose.bones:
    cs = [c for c in pb.constraints if c.name.startswith('L13_LIMIT')]
    if len(cs) != 1:
        con_ok = False
        continue
    c = cs[0]
    con_count += 1
    for ax, key in [('x', 'X'), ('y', 'Y'), ('z', 'Z')]:
        pos = LIMITS['bones'][pb.name][key]['pos']['safe_deg']
        neg = LIMITS['bones'][pb.name][key]['neg']['safe_deg']
        if (abs(math.degrees(getattr(c, 'max_' + ax)) - pos) > 1e-4 or
                abs(math.degrees(getattr(c, 'min_' + ax)) + neg) > 1e-4 or
                not getattr(c, 'use_limit_' + ax)):
            con_ok = False
print('CONSTRAINTS count', con_count, 'values_match_scan', con_ok, flush=True)

# ---- 候选对象 ----
coll = bpy.data.collections.get('07_CANDIDATES 候选（默认隐藏）')
cand = []
for o in coll.objects:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    cand.append(dict(name=o.name, faces=len(o.data.polygons),
                     boundary_edges=boundary, nonmanifold_edges=nonmanifold,
                     hidden=(o.hide_render and o.hide_viewport),
                     kind=o.get('L13_kind')))
print('CANDIDATES', len(cand), 'all_hidden', all(c['hidden'] for c in cand),
      'all_closed', all(c['boundary_edges'] == 0 for c in cand), flush=True)

# ---- 约束有效性：同一极端姿势，开/关约束 ----
sys.path.insert(0, HERE)
import pose_stress as ps  # noqa: E402   （在 v3 打开后 import，绑定当前场景对象）

print('PS_PARTS', len(ps.NAMES), flush=True)


def mute_all(v):
    for pb in arm.pose.bones:
        for c in pb.constraints:
            if c.name.startswith('L13_LIMIT'):
                c.mute = v
    bpy.context.view_layer.update()


r0, ctr0, rest_pairs = ps.measure('rest', 0)
base = r0['total_inside']
stress = {}
for pose, fam, deg in [('arms_fwd_60', 'arms_fwd', 60), ('combo_70', 'combo', 70)]:
    for tag, muted in [('constraints_on', False), ('constraints_off', True)]:
        mute_all(muted)
        r, ctr, pairset = ps.measure(fam, deg)
        stress[f'{pose}_{tag}'] = dict(
            inside=r['total_inside'], delta=r['total_inside'] - base,
            n_new=len(pairset - rest_pairs),
            max_disp=float(np.linalg.norm(ctr - ctr0, axis=1).max()))
        print('STRESS', pose, tag, stress[f'{pose}_{tag}'], flush=True)
mute_all(False)
ps.set_pose('rest', 0)

report = dict(geometry_max_bbox_dev=geo_dev, geometry_all_identical=geo_ok,
              rest_pose_max_dev=bone_dev, parents_match_v4=parent_match,
              constraints_count=con_count, constraints_values_match=con_ok,
              candidates=cand, rest_baseline=base, stress=stress,
              v3_old_hierarchy_reference=dict(arms_fwd_60=5483, combo_70=1648))
json.dump(report, open(os.path.join(HERE, 'verify_v4.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
print('WROTE verify_v4.json', flush=True)
