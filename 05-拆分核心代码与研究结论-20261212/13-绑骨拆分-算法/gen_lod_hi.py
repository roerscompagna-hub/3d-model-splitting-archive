"""R6：生成更高密度的闭合 LOD（ratio=0.20），用于缩短轮廓折线段。
只做降面，不改源几何；输出 parts_lod20.glb + lod20_stats.json。
"""
import bpy
import os
import json
import time

BASE = r"<LOCAL_PATH>\13-绑骨拆分-23件刚性蒙皮"
RATIO = 0.20
T0 = time.time()
bpy.ops.wm.open_mainfile(filepath=os.path.join(BASE, "parts_rigged.blend"))
scene = bpy.context.scene
objs = [o for o in bpy.data.objects if o.type == "MESH"]
src_faces = sum(len(o.data.polygons) for o in objs)
lod = []
for ob in objs:
    cp = ob.copy()
    cp.data = ob.data.copy()
    cp.name = "LOD20_" + ob.name
    scene.collection.objects.link(cp)
    cp.parent = None
    cp.matrix_world = ob.matrix_world.copy()
    for m in list(cp.modifiers):
        cp.modifiers.remove(m)
    cp.vertex_groups.clear()
    dec = cp.modifiers.new("Dec", "DECIMATE")
    dec.ratio = RATIO
    dec.use_collapse_triangulate = True
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = cp
    cp.select_set(True)
    bpy.ops.object.modifier_apply(modifier=dec.name)
    for p in cp.data.polygons:
        p.use_smooth = True
    cp.data.update()
    lod.append(cp)
faces = sum(len(o.data.polygons) for o in lod)
verts = sum(len(o.data.vertices) for o in lod)
bpy.ops.object.select_all(action="DESELECT")
for o in lod:
    o.select_set(True)
bpy.context.view_layer.objects.active = lod[0]
out = os.path.join(BASE, "parts_lod20.glb")
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True,
                          export_normals=True, export_materials="EXPORT", export_yup=True)
json.dump(dict(ratio=RATIO, src_faces=src_faces, lod_faces=faces, lod_verts=verts,
               reduction_pct=round(100 * (1 - faces / src_faces), 4),
               bytes=os.path.getsize(out), seconds=round(time.time() - T0, 2)),
          open(os.path.join(BASE, "lod20_stats.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("[%.1fs] faces %d -> %d (%.2f%%)  verts %d  %.2f MB" % (
    time.time() - T0, src_faces, faces, 100 * faces / src_faces,
    verts, os.path.getsize(out) / 1e6), flush=True)
