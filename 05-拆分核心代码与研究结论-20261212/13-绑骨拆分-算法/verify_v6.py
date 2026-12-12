"""L15 跨文件复验：v6 相对 v5d，主体几何/骨架/约束必须零偏差。"""
import bpy
import json
import os
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN_PREFIX = ("CORE_", "L_", "R_")
SKIP_PREFIX = ("DETAIL_", "MIRROR_", "SYMREPLACE_")


def snapshot():
    meshes = {}
    for o in sorted([x for x in bpy.data.objects
                     if x.type == "MESH" and x.name.startswith(MAIN_PREFIX)
                     and not x.name.startswith(SKIP_PREFIX)], key=lambda x: x.name):
        me = o.data
        bb = np.array([tuple(o.matrix_world @ Vector(c)) for c in o.bound_box])
        meshes[o.name] = dict(
            verts=len(me.vertices), faces=len(me.polygons),
            lo=bb.min(0).round(7).tolist(), hi=bb.max(0).round(7).tolist(),
            vg=[g.name for g in o.vertex_groups],
            mods=[m.type for m in o.modifiers],
            mats=[m.name for m in me.materials if m],
        )
    arm = bpy.data.objects["PartRig"]
    bones = {b.name: dict(head=[round(float(v), 7) for v in b.head_local],
                          tail=[round(float(v), 7) for v in b.tail_local],
                          parent=b.parent.name if b.parent else None)
             for b in arm.data.bones}
    cons = {}
    for pb in arm.pose.bones:
        for c in pb.constraints:
            cons[f"{pb.name}/{c.name}"] = [c.use_limit_x, round(c.min_x, 7), round(c.max_x, 7),
                                           c.use_limit_y, round(c.min_y, 7), round(c.max_y, 7),
                                           c.use_limit_z, round(c.min_z, 7), round(c.max_z, 7)]
    cands = {o.name: [bool(o.hide_get()), bool(o.hide_render)]
             for o in bpy.data.objects if o.name.startswith(("MIRROR_", "SYMREPLACE_"))}
    ribs = [o.name for o in bpy.data.objects if o.name.startswith("DETAIL_RIB_")]
    return dict(meshes=meshes, bones=bones, cons=cons, cands=cands, ribs=ribs,
                soft_group=bpy.data.node_groups.get("NG_L14_EdgeSoft") is not None,
                object_count=len(bpy.data.objects))


bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v5d.blend"))
a = snapshot()
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v6.blend"))
b = snapshot()

geo_dev = max(max(abs(np.array(a["meshes"][n][k]) - np.array(b["meshes"][n][k])).max()
                  for k in ("lo", "hi")) for n in a["meshes"])
same_struct = all(a["meshes"][n]["verts"] == b["meshes"][n]["verts"]
                  and a["meshes"][n]["faces"] == b["meshes"][n]["faces"]
                  and a["meshes"][n]["vg"] == b["meshes"][n]["vg"]
                  and a["meshes"][n]["mods"] == b["meshes"][n]["mods"]
                  for n in a["meshes"])
bones_same = a["bones"] == b["bones"]
cons_same = a["cons"] == b["cons"]
cands_hidden = all(all(v) for v in b["cands"].values())
ball_geo_same = all(a["meshes"]["L_JointPin"][k] == b["meshes"]["L_JointPin"][k]
                    for k in ("verts", "faces", "lo", "hi"))

report = dict(
    main_mesh_count=len(b["meshes"]),
    geometry_max_bbox_dev=float(geo_dev),
    geometry_struct_identical=bool(same_struct),
    bones_identical=bool(bones_same),
    constraints_identical=bool(cons_same),
    constraint_count=len(b["cons"]),
    candidates_all_hidden=bool(cands_hidden),
    candidate_count=len(b["cands"]),
    ribs_in_v5d=len(a["ribs"]), ribs_in_v6=len(b["ribs"]),
    ball_geometry_identical=bool(ball_geo_same),
    ball_material_v5d=a["meshes"]["L_JointPin"]["mats"],
    ball_material_v6=b["meshes"]["L_JointPin"]["mats"],
    soft_group_kept=bool(b["soft_group"]),
    object_count_v5d=a["object_count"], object_count_v6=b["object_count"],
)
json.dump(report, open(os.path.join(HERE, "verify_v6.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
for k, v in report.items():
    print(f"VERIFY {k} = {v}", flush=True)
