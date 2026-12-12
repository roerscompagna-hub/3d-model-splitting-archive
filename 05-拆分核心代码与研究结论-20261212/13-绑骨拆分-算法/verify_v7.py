"""L16 独立复验：v6 -> v7 跨文件零偏差 + 姿势压力测试（球是否随腿走）。

三组证据：
  A. 结构快照：其余 21 件几何/顶点组/修改器零偏差，骨骼与约束仅少 L_JointPin；
  B. 合并件：顶点面数、bbox、权重、材质槽、球心世界坐标；
  C. 姿势：摆 L_Leg 30°，
     v6 球是兄弟骨 -> 球不动、腿动 -> 球/腿间距炸开、跨件点对距离改变；
     v7 球重绑 L_Leg -> 球随腿动 -> 间距与点对距离保持（同一刚体变换）。

只读，不保存任何 .blend。输出 verify_v7.json / l16_pose_evidence.json。
"""
import bpy
import json
import math
import os
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.join(HERE, "parts_v6.blend")
V7 = os.path.join(HERE, "parts_v7.blend")
MAIN = ("CORE_", "L_", "R_")
SKIP = ("DETAIL_", "MIRROR_", "SYMREPLACE_")
POSE_DEG = 30.0


def snapshot():
    meshes = {}
    for o in sorted([x for x in bpy.data.objects
                     if x.type == "MESH" and x.name.startswith(MAIN)
                     and not x.name.startswith(SKIP)], key=lambda x: x.name):
        me = o.data
        bb = np.array([tuple(o.matrix_world @ Vector(c)) for c in o.bound_box])
        meshes[o.name] = dict(
            verts=len(me.vertices), faces=len(me.polygons),
            lo=bb.min(0).round(7).tolist(), hi=bb.max(0).round(7).tolist(),
            vg=[g.name for g in o.vertex_groups],
            mods=[m.type for m in o.modifiers],
            mats=[m.name for m in me.materials if m])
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
    cands = {o.name: [len(o.data.vertices), len(o.data.polygons),
                      bool(o.hide_get()), bool(o.hide_render)]
             for o in bpy.data.objects if o.name.startswith(("MIRROR_", "SYMREPLACE_"))}
    return dict(meshes=meshes, bones=bones, cons=cons, cands=cands,
                ribs=[o.name for o in bpy.data.objects if o.name.startswith("DETAIL_RIB_")],
                soft_group=bpy.data.node_groups.get("NG_L14_EdgeSoft") is not None,
                object_count=len(bpy.data.objects),
                collections=sorted(c.name for c in bpy.data.collections))


def eval_world(o):
    dg = bpy.context.evaluated_depsgraph_get()
    e = o.evaluated_get(dg)
    me = e.to_mesh()
    W = np.array([tuple(e.matrix_world @ v.co) for v in me.vertices], dtype=np.float64)
    e.to_mesh_clear()
    return W


def median_gap(ball_pts, leg_pts, step=20):
    kd = KDTree(len(leg_pts))
    for i, p in enumerate(leg_pts):
        kd.insert(Vector(p), i)
    kd.balance()
    return float(np.median([kd.find(Vector(p))[2] for p in ball_pts[::step]]))


def pose_probe(path, merged):
    bpy.ops.wm.open_mainfile(filepath=path)
    arm = bpy.data.objects["PartRig"]
    leg = bpy.data.objects["L_Leg"]
    ball_obj = bpy.data.objects.get("L_JointPin")
    bpy.context.view_layer.update()
    leg_rest = eval_world(leg)
    n_leg = len(leg_rest) - 8898 if merged else len(leg_rest)
    leg_rest = leg_rest[:n_leg]
    ball_rest = (eval_world(leg)[n_leg:] if merged else eval_world(ball_obj))

    pb = arm.pose.bones["L_Leg"]
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = (math.radians(POSE_DEG), 0.0, 0.0)
    bpy.context.view_layer.update()
    bpy.context.evaluated_depsgraph_get().update()
    leg_pos = eval_world(leg)[:n_leg]
    ball_pos = (eval_world(leg)[n_leg:] if merged else eval_world(ball_obj))

    rng = np.random.default_rng(0)
    bi = rng.choice(len(ball_rest), min(300, len(ball_rest)), replace=False)
    li = rng.choice(len(leg_rest), min(300, len(leg_rest)), replace=False)
    d_rest = np.linalg.norm(ball_rest[bi] - leg_rest[li], axis=1)
    d_pos = np.linalg.norm(ball_pos[bi] - leg_pos[li], axis=1)

    return dict(
        file=os.path.basename(path), merged=merged,
        leg_vertex_count=n_leg, ball_vertex_count=len(ball_rest),
        leg_max_displacement=float(np.abs(leg_pos - leg_rest).max()),
        ball_max_displacement=float(np.abs(ball_pos - ball_rest).max()),
        ball_centroid_displacement=float(np.linalg.norm(ball_pos.mean(0) - ball_rest.mean(0))),
        ball_to_leg_median_gap_rest=median_gap(ball_rest, leg_rest),
        ball_to_leg_median_gap_posed=median_gap(ball_pos, leg_pos),
        cross_part_pair_distance_max_change=float(np.abs(d_rest - d_pos).max()),
        cross_part_pair_distance_mean_change=float(np.abs(d_rest - d_pos).mean()),
    )


# ---- A/B 结构快照 ----
bpy.ops.wm.open_mainfile(filepath=V6)
a = snapshot()
bpy.ops.wm.open_mainfile(filepath=V7)
b = snapshot()

untouched = sorted(set(a["meshes"]) - {"L_Leg", "L_JointPin"})
geo_dev = max(max(abs(np.array(a["meshes"][n][k]) - np.array(b["meshes"][n][k])).max()
                  for k in ("lo", "hi")) for n in untouched)
struct_same = all(all(a["meshes"][n][k] == b["meshes"][n][k]
                      for k in ("verts", "faces", "lo", "hi", "vg", "mods", "mats"))
                  for n in untouched)
bones_expect = {k: v for k, v in a["bones"].items() if k != "L_JointPin"}
cons_expect = {k: v for k, v in a["cons"].items() if not k.startswith("L_JointPin/")}
cands_geo_same = all(a["cands"][n][:2] == b["cands"][n][:2] for n in a["cands"])

# 注意：pose_probe 会再次 open_mainfile，所有 RNA 引用会失效；
# 因此 B 段的量测必须在 C 段之前全部固化成纯 Python 值。
leg = bpy.data.objects["L_Leg"]
weights = [gg.weight for v in leg.data.vertices for gg in v.groups]
slot1_faces = sum(1 for p in leg.data.polygons if p.material_index == 1)
_all_world = np.array([tuple(leg.matrix_world @ v.co) for v in leg.data.vertices],
                      dtype=np.float64)
ball_world = _all_world[49787:]
ball_centroid_v7 = ball_world.mean(0)
bb = np.array([tuple(leg.matrix_world @ Vector(c)) for c in leg.bound_box])
build = json.load(open(os.path.join(HERE, "v7_build_report.json"), encoding="utf-8"))
bbox_expect_lo = np.array(build["after"]["bbox_union_lo"])
bbox_expect_hi = np.array(build["after"]["bbox_union_hi"])
B = dict(
    verts=len(leg.data.vertices), faces=len(leg.data.polygons),
    bbox_max_dev=float(max(abs(bb.min(0) - bbox_expect_lo).max(),
                           abs(bb.max(0) - bbox_expect_hi).max())),
    vg=[g.name for g in leg.vertex_groups],
    all_weighted=all(len(v.groups) == 1 for v in leg.data.vertices),
    wmin=float(min(weights)), wmax=float(max(weights)),
    mats=[m.name if m else None for m in leg.data.materials],
    ball_faces=slot1_faces,
    arm_mods=sum(1 for m in leg.modifiers if m.type == "ARMATURE"),
    ball_centroid_v6=build["before"]["ball_centroid"],
    ball_centroid_v7=ball_centroid_v7.round(7).tolist(),
    ball_centroid_dev=float(np.linalg.norm(
        ball_centroid_v7 - np.array(build["before"]["ball_centroid"]))),
)

# ---- C 姿势压力测试 ----
pose6 = pose_probe(V6, merged=False)
pose7 = pose_probe(V7, merged=True)
json.dump(dict(v6=pose6, v7=pose7, pose_deg=POSE_DEG),
          open(os.path.join(HERE, "l16_pose_evidence.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

report = dict(
    # A 零偏差
    untouched_main_count=len(untouched),
    geometry_max_bbox_dev=float(geo_dev),
    geometry_struct_identical=bool(struct_same),
    bones_identical_except_removed=bool(b["bones"] == bones_expect),
    constraints_identical_except_removed=bool(b["cons"] == cons_expect),
    bone_count_v6=len(a["bones"]), bone_count_v7=len(b["bones"]),
    constraint_count_v6=len(a["cons"]), constraint_count_v7=len(b["cons"]),
    candidates_all_hidden=all(v[2] and v[3] for v in b["cands"].values()),
    candidate_count=len(b["cands"]), candidate_geometry_identical=bool(cands_geo_same),
    ribs_v6=len(a["ribs"]), ribs_v7=len(b["ribs"]),
    soft_group_kept=bool(b["soft_group"]),
    object_count_v6=a["object_count"], object_count_v7=b["object_count"],
    main_mesh_count_v6=len(a["meshes"]), main_mesh_count_v7=len(b["meshes"]),
    collections_removed=sorted(set(a["collections"]) - set(b["collections"])),
    # B 合并件
    merged_leg_verts=B["verts"], merged_leg_faces=B["faces"],
    merged_leg_expected_verts=49787 + 8898, merged_leg_expected_faces=99574 + 17792,
    merged_leg_bbox_max_dev=B["bbox_max_dev"],
    merged_leg_vertex_groups=B["vg"],
    merged_leg_all_vertices_weighted=B["all_weighted"],
    merged_leg_weight_min=B["wmin"], merged_leg_weight_max=B["wmax"],
    merged_leg_material_slots=B["mats"],
    merged_leg_ball_faces=B["ball_faces"],
    merged_leg_armature_modifiers=B["arm_mods"],
    ball_centroid_v6=B["ball_centroid_v6"],
    ball_centroid_v7=B["ball_centroid_v7"],
    ball_centroid_deviation=B["ball_centroid_dev"],
    ball_object_exists=False if "L_JointPin" not in b["meshes"] else True,
    # C 姿势
    pose_deg=POSE_DEG,
    v6_ball_displacement=pose6["ball_max_displacement"],
    v6_leg_displacement=pose6["leg_max_displacement"],
    v6_gap_rest=pose6["ball_to_leg_median_gap_rest"],
    v6_gap_posed=pose6["ball_to_leg_median_gap_posed"],
    v6_pair_distance_max_change=pose6["cross_part_pair_distance_max_change"],
    v7_ball_displacement=pose7["ball_max_displacement"],
    v7_leg_displacement=pose7["leg_max_displacement"],
    v7_gap_rest=pose7["ball_to_leg_median_gap_rest"],
    v7_gap_posed=pose7["ball_to_leg_median_gap_posed"],
    v7_pair_distance_max_change=pose7["cross_part_pair_distance_max_change"],
)
# 硬判定
checks = dict(
    untouched_geometry_zero_dev=(report["geometry_max_bbox_dev"] == 0.0 and struct_same),
    bones_only_removed=(b["bones"] == bones_expect and len(b["bones"]) == 22),
    constraints_only_removed=(b["cons"] == cons_expect and len(b["cons"]) == 22),
    merged_counts=(B["verts"] == 58685 and B["faces"] == 117366),
    merged_rigid=(B["vg"] == ["L_Leg"]
                  and B["all_weighted"]
                  and abs(B["wmin"] - 1) < 1e-6 and abs(B["wmax"] - 1) < 1e-6
                  and B["ball_faces"] == 17792
                  and B["arm_mods"] == 1),
    ball_geometry_preserved=(B["ball_centroid_dev"] < 1e-5
                             and B["bbox_max_dev"] < 1e-5),
    candidates_intact=(report["candidates_all_hidden"] and cands_geo_same
                       and report["candidate_count"] == 10),
    v6_ball_detaches=(pose6["ball_max_displacement"] < 1e-5
                      and pose6["leg_max_displacement"] > 0.01
                      and pose6["ball_to_leg_median_gap_posed"]
                      > pose6["ball_to_leg_median_gap_rest"] * 2),
    v7_ball_follows=(pose7["ball_max_displacement"] > 0.01
                     and pose7["cross_part_pair_distance_max_change"] < 1e-4),
)
report["checks"] = checks
report["all_ok"] = all(checks.values())
json.dump(report, open(os.path.join(HERE, "verify_v7.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
for k, v in report.items():
    print("VERIFY", k, "=", v, flush=True)
