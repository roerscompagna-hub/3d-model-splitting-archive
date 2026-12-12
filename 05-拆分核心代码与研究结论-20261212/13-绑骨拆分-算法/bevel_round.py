"""R4：在已建好的 .blend 上叠加「按角度限制的倒圆角」，渲染圆润版。
只动 ≥22° 的尖锐边，平面装甲不动；modifier 不 apply，参数在 Blender 里可调。
输出 blender_bevel.png / parts_bevel_round.blend / bevel_report.json
"""
import bpy
import os
import math
import json
import time

BASE = r"<LOCAL_PATH>\13-绑骨拆分-23件刚性蒙皮"
T0 = time.time()
bpy.ops.wm.open_mainfile(filepath=os.path.join(BASE, "parts_rigged.blend"))
scene = bpy.context.scene
objs = [o for o in bpy.data.objects if o.type == "MESH"]
print("loaded objects", len(objs))

WIDTH = 0.0012
ANGLE = 22
for ob in objs:
    bv = ob.modifiers.new("RoundedEdges", "BEVEL")
    bv.width = WIDTH
    bv.segments = 3
    bv.limit_method = "ANGLE"
    bv.angle_limit = math.radians(ANGLE)
    bv.harden_normals = True
    ob.modifiers.move(len(ob.modifiers) - 1, 0)          # Bevel 放最前
    wn = ob.modifiers.new("WeightedNormal_R4", "WEIGHTED_NORMAL")
    wn.mode, wn.weight, wn.keep_sharp = "FACE_AREA", 50, True
    ob.modifiers.move(len(ob.modifiers) - 1, 1)          # WN 居中，Armature 最后

face_before = sum(len(o.data.polygons) for o in objs)
mod_info = []
for ob in objs:
    mod_info.append(dict(part=ob.name,
                         modifiers=[m.type for m in ob.modifiers],
                         bevel_width=WIDTH, bevel_angle_deg=ANGLE,
                         bevel_segments=3))
print("modifier chain sample", mod_info[0]["modifiers"])

scene.render.filepath = os.path.join(BASE, "blender_bevel.png")
bpy.ops.render.render(write_still=True)
print("[%.1fs] rendered bevel" % (time.time() - T0))

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BASE, "parts_bevel_round.blend"),
                            compress=True)

# 统计 modifier 求值后的真实面数（不动原网格）
dg = bpy.context.evaluated_depsgraph_get()
face_after = 0
for ob in objs:
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    face_after += len(me.polygons)
    ev.to_mesh_clear()
print("[%.1fs] evaluated faces %d -> %d (+%.2f%%)" % (
    time.time() - T0, face_before, face_after, 100 * (face_after / face_before - 1)))

json.dump(dict(round="R4", method="BEVEL(angle>=22°, width=0.0012, segments=3) + WeightedNormal",
               note="modifier 未 apply，Blender 中可调 width / angle；原始网格面数不变",
               faces_before=face_before, faces_evaluated=face_after,
               faces_increase_pct=round(100 * (face_after / face_before - 1), 4),
               render=scene.render.filepath,
               outputs=["blender_bevel.png", "parts_bevel_round.blend"],
               bytes_blend=os.path.getsize(os.path.join(BASE, "parts_bevel_round.blend")),
               bytes_png=os.path.getsize(os.path.join(BASE, "blender_bevel.png")),
               mod_info=mod_info),
          open(os.path.join(BASE, "bevel_report.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("done")
