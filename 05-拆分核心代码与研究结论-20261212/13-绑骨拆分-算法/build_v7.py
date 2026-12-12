"""L16 · 选项 2：把 L_JointPin（左髋关节球头）合并回相邻件 L_Leg。

基线 parts_v6.blend -> parts_v7.blend（不覆盖 v6）。

合并口径（结构合并，非布尔融合，源几何零损失）：
  1. object.join：球网格 8898v/17792f 并入 L_Leg，世界坐标保持不变；
  2. 球顶点权重从 L_JointPin 组迁移到 L_Leg 组，删空组 -> 整件 100% 刚性随腿骨；
  3. 球材质 MAT_JointBall_Metal 保留为第 2 材质槽（关节球仍可辨识，颜色不动）；
  4. 删除 L_JointPin 叶骨（父 L_LegArmor，无子节点）及其 LIMIT_ROTATION 约束；
  5. 隐藏候选 MIRROR_L_JointPin 的同名顶点组重命名为 R_Leg，消除悬空骨骼引用；
  6. 空的 06_JOINT_DETAIL 集合移除。

其余 21 件主体、其余 22 根骨骼、其余 22 个约束一律零改动。
"""
import bpy
import json
import os
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "parts_v6.blend")
DST = os.path.join(HERE, "parts_v7.blend")
bpy.ops.wm.open_mainfile(filepath=SRC)

report = {}
ball = bpy.data.objects["L_JointPin"]
leg = bpy.data.objects["L_Leg"]
arm = bpy.data.objects["PartRig"]

# ---- 合并前取证 ----
def world_verts(o):
    return np.array([tuple(o.matrix_world @ v.co) for v in o.data.vertices], dtype=np.float64)


ball_world_before = world_verts(ball)
leg_world_before = world_verts(leg)
n_leg_v, n_ball_v = len(leg_world_before), len(ball_world_before)
n_leg_f, n_ball_f = len(leg.data.polygons), len(ball.data.polygons)
ball_mat_name = ball.data.materials[0].name
ball_centroid_before = ball_world_before.mean(0)
bbox_union_lo = np.minimum(ball_world_before.min(0), leg_world_before.min(0))
bbox_union_hi = np.maximum(ball_world_before.max(0), leg_world_before.max(0))
report["before"] = dict(
    ball_verts=n_ball_v, ball_faces=n_ball_f, leg_verts=n_leg_v, leg_faces=n_leg_f,
    ball_centroid=ball_centroid_before.round(7).tolist(),
    ball_material=ball_mat_name,
    bone_count=len(arm.data.bones),
    constraint_count=sum(len(pb.constraints) for pb in arm.pose.bones),
    object_count=len(bpy.data.objects),
    main_mesh_count=len([o for o in bpy.data.objects
                         if o.type == "MESH" and o.name.startswith(("CORE_", "L_", "R_"))
                         and not o.name.startswith(("MIRROR_", "SYMREPLACE_"))]),
)

# ---- 1. 对象合并（Ctrl+J 等价，active = L_Leg）----
bpy.ops.object.select_all(action="DESELECT")
ball.select_set(True)
leg.select_set(True)
bpy.context.view_layer.objects.active = leg
bpy.ops.object.join()

report["after_join"] = dict(
    verts=len(leg.data.vertices), faces=len(leg.data.polygons),
    groups=[g.name for g in leg.vertex_groups],
    materials=[m.name if m else None for m in leg.data.materials],
    modifiers=[(m.name, m.type, m.object.name if getattr(m, "object", None) else None)
               for m in leg.modifiers],
)
assert len(leg.data.vertices) == n_leg_v + n_ball_v, "join 顶点数不符"
assert len(leg.data.polygons) == n_leg_f + n_ball_f, "join 面数不符"

# 防御：join 可能把第二个 Armature 修改器带进来，双重变形必须清掉
arms = [m for m in leg.modifiers if m.type == "ARMATURE"]
for m in arms[1:]:
    leg.modifiers.remove(m)
assert len([m for m in leg.modifiers if m.type == "ARMATURE"]) == 1, "Armature 修改器数量异常"
report["duplicate_armature_modifiers_removed"] = max(0, len(arms) - 1)

# ---- 2. 顶点权重迁移：球顶点 L_JointPin -> L_Leg ----
src = leg.vertex_groups.get("L_JointPin")
dst = leg.vertex_groups.get("L_Leg")
assert src is not None and dst is not None, "join 后顶点组缺失（名称/顺序与预期不符）"
ball_idx = [v.index for v in leg.data.vertices
            if any(g.group == src.index for g in v.groups)]
report["ball_vertices_found_by_group"] = len(ball_idx)
assert len(ball_idx) == n_ball_v, "按顶点组找到的球顶点数不符"
src.remove(ball_idx)
dst.add(ball_idx, 1.0, "REPLACE")
leg.vertex_groups.remove(src)
report["vertex_groups_after"] = [g.name for g in leg.vertex_groups]
w = [gg.weight for v in leg.data.vertices for gg in v.groups]
report["weight_check"] = dict(
    vertex_count=len(leg.data.vertices),
    weighted_vertex_count=sum(1 for v in leg.data.vertices if len(v.groups) == 1),
    weight_min=float(min(w)), weight_max=float(max(w)),
    group_count=len(leg.vertex_groups))
assert report["weight_check"]["weighted_vertex_count"] == len(leg.data.vertices)
assert abs(report["weight_check"]["weight_min"] - 1.0) < 1e-6
assert abs(report["weight_check"]["weight_max"] - 1.0) < 1e-6
assert report["vertex_groups_after"] == ["L_Leg"]

# ---- 3. 材质槽与球面索引 ----
idx1_faces = [p.index for p in leg.data.polygons if p.material_index == 1]
report["material_slot_check"] = dict(
    slots=[m.name if m else None for m in leg.data.materials],
    faces_with_slot1=len(idx1_faces), expected_ball_faces=n_ball_f,
    ball_material_kept=ball_mat_name in [m.name for m in leg.data.materials if m])
assert len(idx1_faces) == n_ball_f, "球面材质索引未按预期重映射"
assert report["material_slot_check"]["ball_material_kept"]

# 球顶点世界坐标零漂移（join 后 active 顶点在前，被并入对象在后）
ball_world_after = world_verts(leg)[n_leg_v:]
dev = float(np.abs(ball_world_after - ball_world_before).max())
report["ball_world_max_deviation"] = dev
report["ball_centroid_after"] = ball_world_after.mean(0).round(7).tolist()
assert dev < 1e-5, f"球顶点世界坐标漂移过大: {dev}"

# ---- 4. 删除叶骨 L_JointPin（含其 pose 约束）----
bone = arm.data.bones.get("L_JointPin")
assert bone is not None and bone.parent and bone.parent.name == "L_LegArmor"
assert len(bone.children) == 0, "L_JointPin 不再是叶骨，需重新评估父子链"
# Bone 数据块没有 roll（只有 EditBone 有），用 matrix_local 做更严格的 rest 比对
def bone_rest(b):
    return (b.matrix_local.copy(), b.head_local.copy(), b.tail_local.copy(),
            b.parent.name if b.parent else None)


other_bones = {b.name: bone_rest(b) for b in arm.data.bones if b.name != "L_JointPin"}
bpy.ops.object.select_all(action="DESELECT")
arm.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
arm.data.edit_bones.remove(arm.data.edit_bones["L_JointPin"])
bpy.ops.object.mode_set(mode="OBJECT")
now = {b.name: bone_rest(b) for b in arm.data.bones}
assert set(now) == set(other_bones), "删骨后骨骼集合异常"
rest_dev = max(
    max(abs(float(now[n][0][i][j] - t[0][i][j])) for i in range(4) for j in range(4))
    + float((now[n][1] - t[1]).length) + float((now[n][2] - t[2]).length)
    + (0.0 if now[n][3] == t[3] else 1.0)
    for n, t in other_bones.items())
report["other_bones_rest_deviation"] = rest_dev
assert rest_dev < 1e-6, "删骨影响了其它骨骼的 rest 姿态"
report["bone_count_after"] = len(arm.data.bones)
report["constraint_count_after"] = sum(len(pb.constraints) for pb in arm.pose.bones)
assert report["bone_count_after"] == report["before"]["bone_count"] - 1
assert report["constraint_count_after"] == report["before"]["constraint_count"] - 1
assert "L_JointPin" not in [b.name for b in arm.data.bones]

# ---- 5. 隐藏候选的悬空顶点组改名 ----
cand = bpy.data.objects.get("MIRROR_L_JointPin")
if cand is not None:
    g = cand.vertex_groups.get("L_JointPin")
    if g is not None:
        g.name = "R_Leg"       # 该候选是镜像到右侧的球，若启用应随右腿
        report["candidate_group_renamed"] = dict(obj=cand.name, old="L_JointPin", new="R_Leg")
    cand["L16_note"] = "历史候选：选项1（右侧对称补球）已被选项2（并入 L_Leg）取代；默认隐藏，几何未改"
    assert cand.hide_get() and cand.hide_render, "候选不应变为可见"

# ---- 6. 空集合清理 + 语义标签 ----
coll = bpy.data.collections.get("06_JOINT_DETAIL 关节细节")
if coll is not None and len(coll.objects) == 0:
    bpy.data.collections.remove(coll)
    report["empty_collection_removed"] = "06_JOINT_DETAIL 关节细节"

leg["L16_merged_from"] = "L_JointPin（左髋关节球头，8898v / 17792f，源 STL 连通块）"
leg["L16_role"] = "左腿 + 左髋球头（合并件）；球部保留第 2 材质槽 MAT_JointBall_Metal"
leg["L16_merge_basis"] = "BVH：与 L_Leg 最小距离 0.000000 / 400 球面采样点全 <0.02；L_Hip 0.002791；CORE_Spine 0.046442"
leg["L16_geometry_policy"] = "结构合并（object.join），非布尔融合；球几何与金属材质零损失，整件 100% 刚性随 L_Leg 骨"

bpy.context.scene["L16_note"] = (
    "L16 选项2：L_JointPin 并入 L_Leg，主体 23→22 件、骨骼 23→22、约束 23→22；"
    "球顶点重绑 L_Leg 组，摆腿时球随腿走；其余 21 件几何/骨架/约束零改动。"
)

# purge 无引用 datablock
purged = []
for me in list(bpy.data.meshes):
    if me.users == 0:
        purged.append(me.name)
        bpy.data.meshes.remove(me)
report["purged_meshes"] = purged

# ---- 保存 ----
report["after"] = dict(
    object_count=len(bpy.data.objects),
    main_mesh_count=len([o for o in bpy.data.objects
                         if o.type == "MESH" and o.name.startswith(("CORE_", "L_", "R_"))
                         and not o.name.startswith(("MIRROR_", "SYMREPLACE_"))]),
    merged_leg_verts=len(leg.data.vertices), merged_leg_faces=len(leg.data.polygons),
    bbox_union_lo=bbox_union_lo.round(7).tolist(),
    bbox_union_hi=bbox_union_hi.round(7).tolist(),
)
bpy.ops.wm.save_as_mainfile(filepath=DST)
report["saved"] = DST
report["size_bytes"] = os.path.getsize(DST)
json.dump(report, open(os.path.join(HERE, "v7_build_report.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
for k in ("before", "after", "ball_world_max_deviation", "other_bones_rest_deviation",
          "bone_count_after", "constraint_count_after", "material_slot_check",
          "vertex_groups_after", "weight_check", "empty_collection_removed",
          "candidate_group_renamed", "size_bytes"):
    print("BUILD", k, "=", report.get(k), flush=True)
print("SAVED", DST, flush=True)
