"""R4b：Bevel 宽度扫描，找「看得见但不自交」的圆角量级。
对同一 .blend 依次改 width 渲染，输出像素差与求值面数。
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
WIDTHS = [0.0, 0.0012, 0.004, 0.010]
rows = []
for w in WIDTHS:
    for ob in objs:
        bv = ob.modifiers.get("RoundedEdges")
        if bv is None:
            bv = ob.modifiers.new("RoundedEdges", "BEVEL")
            bv.segments = 3
            bv.limit_method = "ANGLE"
            bv.angle_limit = math.radians(22)
            bv.harden_normals = True
            ob.modifiers.move(len(ob.modifiers) - 1, 0)
            wn = ob.modifiers.get("WeightedNormal_R4") or ob.modifiers.new(
                "WeightedNormal_R4", "WEIGHTED_NORMAL")
            wn.mode, wn.weight, wn.keep_sharp = "FACE_AREA", 50, True
        bv.width = w
    tag = ("w%04d" % int(w * 10000))
    path = os.path.join(BASE, "bevel_%s.png" % tag)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    dg = bpy.context.evaluated_depsgraph_get()
    nf = 0
    for ob in objs:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        nf += len(me.polygons)
        ev.to_mesh_clear()
    rows.append(dict(width=w, png=os.path.basename(path), faces=nf,
                     faces_pct=round(100 * (nf / 1745172 - 1), 3),
                     bytes=os.path.getsize(path)))
    print("[%.1fs] width=%.4f -> faces=%d (%+.2f%%) %s" % (
        time.time() - T0, w, nf, 100 * (nf / 1745172 - 1), os.path.basename(path)), flush=True)

json.dump(dict(widths=WIDTHS, rows=rows),
          open(os.path.join(BASE, "bevel_sweep.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("done")
