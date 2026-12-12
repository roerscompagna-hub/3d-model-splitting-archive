"""L14 可见对照：4 状态 × 2 视角，同一相机口径。

状态：base(全关) / detail(仅加强筋) / soft(仅边界柔化) / both(全开)
视角：overall(全身) / closeup(躯干-胸侧分色边界局部放大)
"""
import bpy
import os
import math
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v5b.blend"))
s = bpy.context.scene
ng = bpy.data.node_groups["NG_L14_EdgeSoft"]
ribs = [o for o in bpy.data.objects if o.get("L14_detail")]
PREFIX = ("MIRROR_", "SYMREPLACE_")
cands = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(PREFIX)]
for o in cands:
    o.hide_render = True
print("RIBS", len(ribs), "CANDS_HIDDEN", len(cands), flush=True)

# ---------------- 渲染口径（与 test_eevee_v5.py 一致） ----------------
s.render.engine = "BLENDER_EEVEE_NEXT"
s.view_settings.view_transform = "Standard"
try:
    s.view_settings.look = "Medium High Contrast"
except Exception:
    pass
s.view_settings.exposure = 0.0
s.view_settings.gamma = 1.0
for o in bpy.data.objects:
    if o.type == "LIGHT":
        o.data.energy *= 0.10
w = s.world
if w is None:
    w = bpy.data.worlds.new("L14_World")
    s.world = w
w.use_nodes = True
bg = w.node_tree.nodes.get("Background")
if bg:
    bg.inputs["Color"].default_value = (0.10, 0.11, 0.14, 1.0)
    bg.inputs["Strength"].default_value = 0.55
s.render.resolution_x = 800
s.render.resolution_y = 800
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.film_transparent = False

cam = s.camera
cam.data.type = "ORTHO"
dir_to_cam = cam.matrix_world.to_quaternion() @ Vector((0, 0, 1))
dir_to_cam.normalize()

# 全身包围盒
mains = [o for o in bpy.data.objects if o.type == "MESH"
         and not o.name.startswith(PREFIX) and not o.get("L14_detail")]
pts = np.array([tuple(o.matrix_world @ Vector(c)) for o in mains for c in o.bound_box])
lo, hi = pts.min(0), pts.max(0)
center_all = Vector((lo + hi) * 0.5)
diag_all = float(np.linalg.norm(hi - lo))

# 局部：CORE_Torso 包围盒
torso = bpy.data.objects["CORE_Torso"]
tp = np.array([tuple(torso.matrix_world @ Vector(c)) for c in torso.bound_box])
tlo, thi = tp.min(0), tp.max(0)
center_local = Vector((tlo + thi) * 0.5)
diag_local = float(np.linalg.norm(thi - tlo))


def set_camera(center, diag, scale):
    cam.data.ortho_scale = diag * scale
    cam.location = center + dir_to_cam * (diag * 3.0)
    cam.rotation_euler = (-dir_to_cam).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()


VIEWS = {"overall": (center_all, diag_all, 1.22),
         "closeup": (center_local, diag_local, 0.75)}
STATES = {"base": (False, 0.0), "detail": (True, 0.0),
          "soft": (False, 1.0), "both": (True, 1.0)}


def set_state(detail_on, soft):
    for o in ribs:
        o.hide_render = not detail_on
    ng.nodes["SOFT_STRENGTH"].outputs[0].default_value = soft
    ng.update_tag()
    bpy.context.view_layer.update()


for view, (c, d, sc) in VIEWS.items():
    set_camera(c, d, sc)
    print(f"VIEW {view} center={tuple(round(v,4) for v in c)} "
          f"ortho={cam.data.ortho_scale:.5f}", flush=True)
    for tag, (det, soft) in STATES.items():
        set_state(det, soft)
        s.render.filepath = os.path.join(HERE, f"v5b_{tag}_{view}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDER_OK", tag, view, flush=True)

set_state(True, 1.0)
print("DONE", flush=True)
