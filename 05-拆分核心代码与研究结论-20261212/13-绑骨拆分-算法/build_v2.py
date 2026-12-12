"""v2：把「按连通块拆出的 23 件」重组为结构可读的模型。

不改任何几何（零顶点/面变更），只做：
  1. 语义命名：中线核心 / 左右对称对 / 孤件
  2. 骨架层级：从 MST 换成左右镜像一致的自上而下链，rest pose 保持不变
  3. 细节分层：按功能建 Collection
  4. 材质重配色：左右对同色（一眼看出对称）、孤件红色（一眼看出缺口）

blender.exe -b parts_fixed.blend --python build_v2.py
"""
import json
import os

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
plan = json.load(open(os.path.join(HERE, "structure_pairs.json"), encoding="utf-8"))
audit = json.load(open(os.path.join(HERE, "structure_audit.json"), encoding="utf-8"))
cent = {p["i"]: p["centroid"] for p in audit["parts"]}

# ---------------- 1. 命名映射 ----------------
names = {14: "CORE_Head", 13: "CORE_Torso", 20: "CORE_Spine"}
PAIR_LABELS = ["Shoulder", "Wing", "ChestPanel", "WaistSide",
               "Hip", "LegArmor", "Leg", "Foot"]
for p, label in zip(plan["pairs"], PAIR_LABELS):
    for k in (p["i"], p["j"]):
        names[k] = ("R_" if cent[k][0] > 0 else "L_") + label
SINGLE = {4: "R_ShoulderDetail", 5: "R_FootDetail",
          21: "L_JointPin", 22: "R_ChestPin"}
names.update(SINGLE)
assert len(names) == 23 and len(set(names.values())) == 23
old_of = {f"part_{i:02d}": names[i] for i in range(23)}

# ---------------- 2. 层级（左右镜像一致） ----------------
parent = {"CORE_Head": "CORE_Torso", "CORE_Spine": "CORE_Torso"}
CHAIN_LABELS = [x for x in PAIR_LABELS if x != "Wing"]   # 翼单独挂躯干，不插进躯干链
for side in ("L", "R"):
    chain = [f"{side}_{x}" for x in CHAIN_LABELS]
    parent[chain[0]] = "CORE_Torso"
    for a, b in zip(chain, chain[1:]):
        parent[b] = a
    parent[f"{side}_Wing"] = "CORE_Torso"
parent.update({
    "R_ShoulderDetail": "R_Shoulder",
    "R_FootDetail": "R_Foot",
    "L_JointPin": "L_LegArmor",
    "R_ChestPin": "R_WaistSide",
})
assert set(parent) == set(names.values()) - {"CORE_Torso"}

# ---------------- 3. 分组（细节分层） ----------------
groups = {
    "00_CORE 核心": ["CORE_Torso", "CORE_Head", "CORE_Spine"],
    "01_HEAD_SHOULDER 头肩": ["L_Shoulder", "R_Shoulder", "R_ShoulderDetail"],
    "02_WING 翼": ["L_Wing", "R_Wing"],
    "03_CHEST 胸侧": ["L_ChestPanel", "R_ChestPanel", "R_ChestPin"],
    "04_WAIST_HIP 腰髋": ["L_WaistSide", "R_WaistSide", "L_Hip", "R_Hip"],
    "05_LEG_FOOT 腿脚": ["L_LegArmor", "R_LegArmor", "L_Leg", "R_Leg",
                        "L_Foot", "R_Foot", "R_FootDetail"],
    "06_JOINT_DETAIL 关节细节": ["L_JointPin"],
}
COLORS = {
    "00_CORE 核心": (0.90, 0.72, 0.32, 1),
    "01_HEAD_SHOULDER 头肩": (0.95, 0.56, 0.31, 1),
    "02_WING 翼": (0.66, 0.48, 0.92, 1),
    "03_CHEST 胸侧": (0.33, 0.82, 0.63, 1),
    "04_WAIST_HIP 腰髋": (0.34, 0.62, 0.94, 1),
    "05_LEG_FOOT 腿脚": (0.47, 0.80, 0.42, 1),
    "06_JOINT_DETAIL 关节细节": (0.96, 0.32, 0.34, 1),
}
SINGLE_COLOR = (0.97, 0.26, 0.30, 1)   # 缺对称伙伴的孤件统一高亮

scene = bpy.context.scene
arm = bpy.data.objects["PartRig"]
print("armature", arm.name, "bones", len(arm.data.bones), flush=True)

# ---------------- 4. 重建骨架层级（保持 rest pose） ----------------
bone_rename = {}
for old, new in old_of.items():
    bone = f"J_{old.split('_')[1]}"
    bone_rename[bone] = new

bpy.ops.object.select_all(action="DESELECT")
arm.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
ebs = arm.data.edit_bones
rest = {eb.name: (eb.head.copy(), eb.tail.copy(), float(eb.roll)) for eb in ebs}
for old, new in bone_rename.items():
    ebs[old].name = new
for eb in ebs:
    eb.parent = None
for child, par in parent.items():
    ebs[child].parent = ebs[par]
for old, new in bone_rename.items():
    h, t, r = rest[old]
    eb = ebs[new]
    eb.head, eb.tail, eb.roll = h, t, r
bpy.ops.object.mode_set(mode="OBJECT")
print("armature rebuilt, root CORE_Torso, parent links", len(parent), flush=True)

# ---------------- 5. 物体重命名 + 顶点组重建 ----------------
for old, new in old_of.items():
    obj = bpy.data.objects[old]
    obj.name = new
    for vg in list(obj.vertex_groups):
        obj.vertex_groups.remove(vg)
    vg = obj.vertex_groups.new(name=new)
    vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
print("renamed 23 objects + rebuilt rigid vertex groups", flush=True)

# ---------------- 6. Collection 分组 ----------------
for gname, members in groups.items():
    col = bpy.data.collections.new(gname)
    scene.collection.children.link(col)
    for n in members:
        obj = bpy.data.objects[n]
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        col.objects.link(obj)
print("collections", len(groups), flush=True)

# ---------------- 7. 材质按组配色 ----------------
singles = set(SINGLE.values())
for gname, members in groups.items():
    for n in members:
        obj = bpy.data.objects[n]
        rgba = SINGLE_COLOR if n in singles else COLORS[gname]
        mat = bpy.data.materials.new(n + "_M")
        mat.diffuse_color = rgba
        mat.use_nodes = True
        # 中文界面节点名是「原理化 BSDF」，必须按 type 找，不能按名字
        bsdf = next((n for n in mat.node_tree.nodes
                     if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            try:
                bsdf.inputs["Base Color"].default_value = rgba
            except (KeyError, TypeError):
                bsdf.inputs[0].default_value = rgba
            try:
                bsdf.inputs["Roughness"].default_value = 0.55
            except (KeyError, TypeError):
                pass
        obj.data.materials.clear()
        obj.data.materials.append(mat)
print("materials recolored", flush=True)

# ---------------- 8. 视口预设 ----------------
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type != "VIEW_3D":
            continue
        sh = area.spaces.active.shading
        sh.type = "SOLID"
        sh.color_type = "MATERIAL"
        sh.light = "STUDIO"
        sh.show_cavity = False
        area.spaces.active.overlay.show_extras = False

# ---------------- 9. 保存 + 报告 ----------------
dst = os.path.join(HERE, "parts_v2.blend")
bpy.ops.wm.save_as_mainfile(filepath=dst, compress=True)
report = dict(names=old_of, parents=parent, groups=groups,
              pairs=[dict(label=l, **{k: p[k] for k in
                                      ("i", "j", "mirror_norm", "improve", "quality")})
                     for l, p in zip(PAIR_LABELS, plan["pairs"])],
              center=plan["center"], singleton=plan["singleton"])
json.dump(report, open(os.path.join(HERE, "structure_v2.json"), "w",
                       encoding="utf-8"), ensure_ascii=False, indent=2)
print("SAVED", dst, flush=True)
