"""L15：自动找能看见 L_JointPin 的相机方向，渲染 v5d/v6 球部对照。"""
import bpy
import json
import os
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))


def ball_frame():
    ball = bpy.data.objects["L_JointPin"]
    bp = np.array([tuple(ball.matrix_world @ Vector(c)) for c in ball.bound_box])
    lo, hi = bp.min(0), bp.max(0)
    ctr = Vector((lo + hi) * 0.5)
    R = float(np.linalg.norm(hi - lo)) * 0.5
    return ctr, R


def find_visible_dir():
    deps = bpy.context.evaluated_depsgraph_get()
    ctr, R = ball_frame()
    cam = bpy.context.scene.camera
    orig = (cam.matrix_world.to_quaternion() @ Vector((0, 0, 1))).normalized()
    vis = []
    for i in range(-3, 4):
        for j in range(-3, 4):
            for k in range(-2, 3):
                d = Vector((float(i), float(j), float(k)))
                if d.length < 1e-6:
                    continue
                d.normalize()
                hit = bpy.context.scene.ray_cast(deps, ctr + d * (R * 5), -d,
                                                 distance=R * 12)
                if hit[0] and hit[4] is not None and hit[4].name == "L_JointPin":
                    vis.append(d)
    print("VISIBLE_DIRS", len(vis), flush=True)
    if not vis:
        return ctr, R, orig
    best = max(vis, key=lambda d: d.dot(orig))
    print("CHOSEN_DIR", tuple(round(v, 4) for v in best),
          "orig_dot", round(best.dot(orig), 4), flush=True)
    return ctr, R, best


def setup_render():
    s = bpy.context.scene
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
    for o in bpy.data.objects:
        if o.name.startswith(("MIRROR_", "SYMREPLACE_")):
            o.hide_render = True
    ng = bpy.data.node_groups.get("NG_L14_EdgeSoft")
    if ng:
        ng.nodes["SOFT_STRENGTH"].outputs[0].default_value = 1.0
        ng.update_tag()
    s.render.resolution_x = 800
    s.render.resolution_y = 800
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.film_transparent = False
    return s


# 先在 v5d 上确定可见方向
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v5d.blend"))
ctr, R, vis_dir = find_visible_dir()
json.dump(dict(center=list(ctr), radius=R, dir=list(vis_dir)),
          open(os.path.join(HERE, "l15_ball_camera.json"), "w", encoding="utf-8"), indent=2)

for blend, tag in [("parts_v5d.blend", "before"), ("parts_v6.blend", "after")]:
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, blend))
    s = setup_render()
    cam = s.camera
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = R * 13.0
    cam.location = ctr + vis_dir * (R * 9.0)
    cam.rotation_euler = (-vis_dir).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    s.render.filepath = os.path.join(HERE, f"l15_{tag}_ball_visible.png")
    bpy.ops.render.render(write_still=True)
    print("RENDER_OK", tag, "ball_visible", flush=True)

print("DONE", flush=True)
