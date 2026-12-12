"""L15 清理版 v6：删除无实际用处的结构加强筋，修正红球视觉定位，收起骨架视口干扰。

零几何改动：23 件主体顶点/面/骨架/约束一律不动。
"""
import bpy
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v5d.blend"))

report = {}

# ---- A. 删除 L14 结构加强筋（21 个对象）----
ribs = [o for o in bpy.data.objects if o.name.startswith("DETAIL_RIB_")]
report["ribs_removed_count"] = len(ribs)
report["ribs_removed_faces"] = sum(len(o.data.polygons) for o in ribs)
report["ribs_removed_names"] = [o.name for o in ribs]
for o in ribs:
    bpy.data.objects.remove(o, do_unlink=True)

coll = bpy.data.collections.get("08_DETAIL 结构加强筋（可开关）")
if coll is not None and len(coll.objects) == 0:
    bpy.data.collections.remove(coll)
    report["detail_collection_removed"] = True

# 清掉无引用的 datablock，避免工程里留垃圾
removed_mats, removed_meshes = [], []
for m in list(bpy.data.materials):
    if m.name.startswith("MAT_DETAIL_Rib") and m.users == 0:
        removed_mats.append(m.name)
        bpy.data.materials.remove(m)
for me in list(bpy.data.meshes):
    if me.users == 0:
        removed_meshes.append(me.name)
        bpy.data.meshes.remove(me)
report["purged_materials"] = removed_mats
report["purged_meshes"] = removed_meshes

# ---- B. 红球 L_JointPin：取消「孤件高亮红」，改成中性金属关节色 ----
ball = bpy.data.objects["L_JointPin"]
old = ball.data.materials[0] if ball.data.materials else None
report["ball_geometry_faces"] = len(ball.data.polygons)
report["ball_geometry_verts"] = len(ball.data.vertices)
report["ball_old_material"] = old.name if old else None
report["ball_old_color"] = [round(float(x), 3) for x in old.diffuse_color] if old else None

METAL = (0.48, 0.53, 0.60, 1.0)
if old is not None:
    new = old.copy()                       # 复制可保留 NG_L14_EdgeSoft 组连接
    new.name = "MAT_JointBall_Metal"
    new.diffuse_color = METAL
    if new.use_nodes:
        bs = next((n for n in new.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs:
            bs.inputs["Base Color"].default_value = METAL
            try:
                bs.inputs["Metallic"].default_value = 0.55
                bs.inputs["Roughness"].default_value = 0.42
            except KeyError:
                pass
        # 关键：L14 柔化组把自己的 Color 输入连到了 Base Color，
        # 只改 BSDF 的 default_value 会被连线覆盖，必须同步改组节点输入。
        soft_color_fixed = 0
        for n in new.node_tree.nodes:
            if (n.type == "GROUP" and n.node_tree is not None
                    and n.node_tree.name == "NG_L14_EdgeSoft"
                    and "Color" in n.inputs):
                n.inputs["Color"].default_value = METAL
                soft_color_fixed += 1
        report["ball_soft_color_inputs_fixed"] = soft_color_fixed
    ball.data.materials[0] = new
    report["ball_new_material"] = new.name
    report["ball_new_color"] = list(METAL)
    report["ball_soft_group_kept"] = any(
        n.type == "GROUP" and n.node_tree and n.node_tree.name == "NG_L14_EdgeSoft"
        for n in new.node_tree.nodes) if new.use_nodes else False
    if old.users == 0:                     # 只在没人用时才删，避免影响其它孤件
        bpy.data.materials.remove(old)
        report["old_material_purged"] = True
    else:
        report["old_material_purged"] = False
        report["old_material_remaining_users"] = old.users

# 语义标签，方便以后在 Outliner 里识别
ball["L15_role"] = "左髋关节球头 / 源 STL 连通块 / 与 L_Leg 共形贴合"
ball["L15_mirror_side_missing"] = True

# ---- C. 收起骨架视口线框（黑竖线 / 蓝色选中骨）----
# 只关常用工作区；Animation 保留骨骼显示，摆姿势仍可用
n_off = 0
for sc in bpy.data.screens:
    if sc.name in ("Animation", "Sculpting"):
        continue
    for ar in sc.areas:
        if ar.type == "VIEW_3D":
            ar.spaces.active.overlay.show_bones = False
            n_off += 1
report["bone_overlays_off"] = n_off
report["bone_overlay_note"] = "Animation 工作区仍显示骨骼；其它工作区 Overlay > Bones 可随时打开"

# ---- D. 保存（不覆盖 v5d）----
bpy.context.scene["L15_note"] = (
    "清理版：移除 21 个 L14 加强筋对象；L_JointPin 改中性金属关节色；"
    "常用工作区隐藏骨骼视口线框。主体几何与骨架零改动。"
)
out = os.path.join(HERE, "parts_v6.blend")
bpy.ops.wm.save_as_mainfile(filepath=out)
report["saved"] = out
report["size_bytes"] = os.path.getsize(out)
json.dump(report, open(os.path.join(HERE, "v6_build_report.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("RIBS_REMOVED", report["ribs_removed_count"], "faces", report["ribs_removed_faces"], flush=True)
print("BALL_MAT", report["ball_old_material"], "->", report["ball_new_material"],
      "soft_kept", report.get("ball_soft_group_kept"), flush=True)
print("BONE_OVERLAYS_OFF", n_off, flush=True)
print("SAVED", out, report["size_bytes"], flush=True)
