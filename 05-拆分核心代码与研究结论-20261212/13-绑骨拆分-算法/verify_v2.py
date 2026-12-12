"""跨文件复验：v2 是否零几何变更、rest pose 是否保持、层级/权重是否符合设计。

blender.exe -b --python verify_v2.py
"""
import json
import os

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
FIXED = os.path.join(HERE, "parts_fixed.blend")
V2 = os.path.join(HERE, "parts_v2.blend")
mapping = json.load(open(os.path.join(HERE, "structure_v2.json"), encoding="utf-8"))
old_of = mapping["names"]                       # part_XX -> semantic
jmap = {f"J_{k.split('_')[1]}": v for k, v in old_of.items()}


def snapshot():
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    rec = {}
    for o in meshes:
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        lo = [min(p[k] for p in pts) for k in range(3)]
        hi = [max(p[k] for p in pts) for k in range(3)]
        rec[o.name] = dict(lo=lo, hi=hi, faces=len(o.data.polygons),
                           verts=len(o.data.vertices),
                           groups=[g.name for g in o.vertex_groups],
                           mods=[m.type for m in o.modifiers])
    arm = bpy.data.objects["PartRig"]
    bones = {b.name: dict(head=list(b.head_local), tail=list(b.tail_local),
                          parent=b.parent.name if b.parent else None)
             for b in arm.data.bones}
    return dict(meshes=rec, bones=bones, total_faces=sum(r["faces"] for r in rec.values()))


bpy.ops.wm.open_mainfile(filepath=FIXED)
a = snapshot()
bpy.ops.wm.open_mainfile(filepath=V2)
b = snapshot()

# --- 1. 几何零变更：按 part_XX -> 语义名对齐 ---
geo = []
for old, new in old_of.items():
    x, y = a["meshes"][old], b["meshes"][new]
    dev = max(abs(x["lo"][k] - y["lo"][k]) for k in range(3))
    dev = max(dev, max(abs(x["hi"][k] - y["hi"][k]) for k in range(3)))
    geo.append(dict(part=old, name=new, bbox_dev=dev,
                    faces_same=x["faces"] == y["faces"],
                    verts_same=x["verts"] == y["verts"]))
max_dev = max(g["bbox_dev"] for g in geo)
print("GEOMETRY max bbox deviation", max_dev,
      "faces", a["total_faces"], "->", b["total_faces"],
      "all faces/verts identical", all(g["faces_same"] and g["verts_same"] for g in geo),
      flush=True)

# --- 2. rest pose：bone head/tail 对齐 ---
bone_dev = []
for old, new in jmap.items():
    u, v = a["bones"][old], b["bones"][new]
    dv = max(abs(u["head"][k] - v["head"][k]) for k in range(3))
    dv = max(dv, max(abs(u["tail"][k] - v["tail"][k]) for k in range(3)))
    bone_dev.append(dv)
print("REST POSE max bone head/tail deviation", max(bone_dev), flush=True)

# --- 3. 层级与命名 ---
parents_ok = all(b["bones"].get(n, {}).get("parent") == p
                 for n, p in mapping["parents"].items())
print("PARENTS match design:", parents_ok, flush=True)
root = [n for n, r in b["bones"].items() if r["parent"] is None]
print("ROOTS", root, flush=True)

# --- 4. 顶点组 / 权重 ---
grp_ok, mod_ok = [], []
for old, new in old_of.items():
    r = b["meshes"][new]
    grp_ok.append(r["groups"] == [new])
    mod_ok.append("ARMATURE" in r["mods"])
print("VERTEX GROUPS 1 per object & name matches:", all(grp_ok),
      "| armature modifiers:", all(mod_ok), flush=True)

# --- 5. 对称对在层级里是否镜像一致 ---
pairs_ok = []
for p in mapping["pairs"]:
    li, ri = old_of[f"part_{p['i']:02d}"], old_of[f"part_{p['j']:02d}"]
    lp, rp = b["bones"][li]["parent"], b["bones"][ri]["parent"]
    base = lambda n: n[2:] if n and n[:2] in ("L_", "R_") else n
    pairs_ok.append(dict(label=p["label"], left=li, right=ri,
                         left_parent=lp, right_parent=rp,
                         mirrored=bool(lp and rp and base(lp) == base(rp))))
print("MIRROR-CONSISTENT PARENTS:",
      sum(1 for x in pairs_ok if x["mirrored"]), "/", len(pairs_ok), flush=True)
for x in pairs_ok:
    print("   ", x["label"], x["left"], "<-", x["left_parent"],
          "|", x["right"], "<-", x["right_parent"],
          "OK" if x["mirrored"] else "CHECK", flush=True)

result = dict(geometry_max_bbox_deviation=max_dev,
              geometry_all_same=all(g["faces_same"] and g["verts_same"] for g in geo),
              rest_pose_max_deviation=max(bone_dev),
              parents_match=parents_ok, roots=root,
              vertex_groups_ok=all(grp_ok), armature_modifiers_ok=all(mod_ok),
              mirror_consistent=sum(1 for x in pairs_ok if x["mirrored"]),
              mirror_total=len(pairs_ok), pairs=pairs_ok, detail=geo)
json.dump(result, open(os.path.join(HERE, "verify_v2.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("WROTE verify_v2.json", flush=True)

# --- 6. 渲染：分组配色全模型 + 孤件高亮 ---
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.view_settings.view_transform = "Standard"     # AgX 会把分组色压淡
for o in bpy.data.objects:                           # 原场景灯光为旧材质调得偏强
    if o.type == "LIGHT":
        o.data.energy *= 0.30
scene.render.resolution_x = 1200
scene.render.resolution_y = 1000
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = os.path.join(HERE, "structure_v2_groups.png")
bpy.ops.render.render(write_still=True)
print("RENDER groups", flush=True)

singles = {"R_ShoulderDetail", "R_FootDetail", "L_JointPin", "R_ChestPin"}
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
for o in meshes:
    o.hide_render = o.name not in singles
scene.render.filepath = os.path.join(HERE, "structure_v2_singletons.png")
bpy.ops.render.render(write_still=True)
for o in meshes:
    o.hide_render = False
print("RENDER singletons", flush=True)
