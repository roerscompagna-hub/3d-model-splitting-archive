"""L16 合并前探针：把 L_JointPin / L_Leg 的所有耦合点一次性查清。

只读，不改 .blend。输出 l16_probe.json。
"""
import bpy
import json
import os
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v6.blend"))

ball = bpy.data.objects["L_JointPin"]
leg = bpy.data.objects["L_Leg"]
arm = bpy.data.objects["PartRig"]

out = {}


def obj_info(o):
    me = o.data
    vg = {}
    for g in o.vertex_groups:
        # 统计该组影响的顶点数与权重范围
        w = []
        for v in me.vertices:
            for gg in v.groups:
                if gg.group == g.index:
                    w.append(gg.weight)
        vg[g.name] = dict(count=len(w), wmin=round(min(w), 6) if w else None,
                          wmax=round(max(w), 6) if w else None)
    bb = np.array([tuple(o.matrix_world @ Vector(c)) for c in o.bound_box])
    return dict(
        name=o.name, type=o.type, verts=len(me.vertices), faces=len(me.polygons),
        bbox_lo=bb.min(0).round(7).tolist(), bbox_hi=bb.max(0).round(7).tolist(),
        matrix_world=[[round(float(x), 7) for x in row] for row in o.matrix_world],
        vertex_groups=vg,
        materials=[dict(name=m.name if m else None,
                        diffuse=[round(float(x), 3) for x in m.diffuse_color] if m else None)
                   for m in me.materials],
        material_indices=sorted({p.material_index for p in me.polygons}),
        modifiers=[dict(name=m.name, type=m.type,
                        object=m.object.name if getattr(m, "object", None) else None,
                        use_vertex_groups=getattr(m, "use_vertex_groups", None),
                        use_bone_envelopes=getattr(m, "use_bone_envelopes", None))
                   for m in o.modifiers],
        collections=[c.name for c in o.users_collection],
        custom_props={k: str(o[k]) for k in o.keys()},
        hide_get=bool(o.hide_get()), hide_render=bool(o.hide_render),
        parent=o.parent.name if o.parent else None,
        parent_type=o.parent_type, parent_bone=o.parent_bone,
        animation_data=bool(o.animation_data),
        drivers=[d.data_path for d in o.animation_data.drivers] if o.animation_data else [],
        mesh_users=me.users, mesh_name=me.name,
    )


out["ball"] = obj_info(ball)
out["leg"] = obj_info(leg)

# 骨架：目标骨骼、其父与子
bones = {}
for b in arm.data.bones:
    bones[b.name] = dict(
        parent=b.parent.name if b.parent else None,
        children=[c.name for c in b.children],
        head=[round(float(x), 7) for x in b.head_local],
        tail=[round(float(x), 7) for x in b.tail_local],
        use_deform=b.use_deform,
    )
out["bone_count"] = len(bones)
out["bones_of_interest"] = {n: bones.get(n) for n in ("L_JointPin", "L_Leg", "L_Hip", "L_Foot")}
out["bone_names"] = sorted(bones)

cons = {}
for pb in arm.pose.bones:
    for c in pb.constraints:
        cons[f"{pb.name}/{c.name}"] = dict(
            type=c.type,
            target=c.target.name if getattr(c, "target", None) else None,
            subtarget=getattr(c, "subtarget", None),
            use_limit_x=getattr(c, "use_limit_x", None),
            min_x=round(float(getattr(c, "min_x", 0)), 6),
            max_x=round(float(getattr(c, "max_x", 0)), 6),
            use_limit_y=getattr(c, "use_limit_y", None),
            min_y=round(float(getattr(c, "min_y", 0)), 6),
            max_y=round(float(getattr(c, "max_y", 0)), 6),
            use_limit_z=getattr(c, "use_limit_z", None),
            min_z=round(float(getattr(c, "min_z", 0)), 6),
            max_z=round(float(getattr(c, "max_z", 0)), 6),
            owner_space=c.owner_space, target_space=getattr(c, "target_space", None))
out["constraint_count"] = len(cons)
out["constraints_of_interest"] = {k: v for k, v in cons.items()
                                  if k.startswith(("L_JointPin/", "L_Leg/", "L_Hip/"))}
out["constraint_names"] = sorted(cons)

# 谁还在引用 "L_JointPin" 这个名字
refs = dict(
    objects=[o.name for o in bpy.data.objects if "L_JointPin" in o.name],
    meshes=[m.name for m in bpy.data.meshes if "L_JointPin" in m.name],
    materials=[m.name for m in bpy.data.materials if "L_JointPin" in m.name],
    collections=[c.name for c in bpy.data.collections if "L_JointPin" in c.name],
    vertex_group_owners={o.name: [g.name for g in o.vertex_groups if "L_JointPin" in g.name]
                         for o in bpy.data.objects
                         if o.type == "MESH" and any("L_JointPin" in g.name for g in o.vertex_groups)},
    bones=[b.name for b in arm.data.bones if "L_JointPin" in b.name],
    actions=[a.name for a in bpy.data.actions if "L_JointPin" in a.name],
    scene_props={k: str(v) for k, v in bpy.context.scene.items() if "JointPin" in k or "JointPin" in str(v)},
    texts=[t.name for t in bpy.data.texts if "L_JointPin" in t.as_string()],
)
out["name_refs"] = refs

# 隐藏候选的全量清单（合并方案下 MIRROR_L_JointPin 需要特别处理）
out["candidates"] = [
    dict(name=o.name, verts=len(o.data.vertices), faces=len(o.data.polygons),
         groups=[g.name for g in o.vertex_groups],
         modifiers=[m.type + (":" + m.object.name if getattr(m, "object", None) else "")
                    for m in o.modifiers],
         hide=bool(o.hide_get()), hide_render=bool(o.hide_render))
    for o in bpy.data.objects if o.name.startswith(("MIRROR_", "SYMREPLACE_"))]

# 场景与文件级信息
out["collections"] = [dict(name=c.name, objects=[o.name for o in c.objects])
                      for c in bpy.data.collections]
out["scene_custom_props"] = {k: str(v)[:400] for k, v in bpy.context.scene.items()}
out["object_count"] = len(bpy.data.objects)

json.dump(out, open(os.path.join(HERE, "l16_probe.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("PROBE_OK", flush=True)
print("ball vg", out["ball"]["vertex_groups"], flush=True)
print("leg vg", out["leg"]["vertex_groups"], flush=True)
print("bone L_JointPin", out["bones_of_interest"]["L_JointPin"], flush=True)
print("name_refs", out["name_refs"], flush=True)
print("constraints", out["constraints_of_interest"], flush=True)
