"""L15 清理前后同相机对照：v5d（含加强筋 / 红球高亮）vs v6（清理后）。"""
import bpy
import os
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))


def render_file(blend, tag):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, blend))
    s = bpy.context.scene

    # 与 L14 完全相同的渲染口径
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

    # 候选一律隐藏；柔化全开（两版都是 1.0）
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

    cam = s.camera
    cam.data.type = "ORTHO"
    dir_to_cam = cam.matrix_world.to_quaternion() @ Vector((0, 0, 1))
    dir_to_cam.normalize()

    mains = [o for o in bpy.data.objects if o.type == "MESH"
             and not o.name.startswith(("MIRROR_", "SYMREPLACE_", "DETAIL_RIB_"))]
    pts = np.array([tuple(o.matrix_world @ Vector(c)) for o in mains for c in o.bound_box])
    lo, hi = pts.min(0), pts.max(0)
    center_all = Vector((lo + hi) * 0.5)
    diag_all = float(np.linalg.norm(hi - lo))

    ball = bpy.data.objects["L_JointPin"]
    bp = np.array([tuple(ball.matrix_world @ Vector(c)) for c in ball.bound_box])
    blo, bhi = bp.min(0), bp.max(0)
    center_ball = Vector((blo + bhi) * 0.5)
    diag_ball = float(np.linalg.norm(bhi - blo))

    def set_camera(center, diag, scale):
        cam.data.ortho_scale = diag * scale
        cam.location = center + dir_to_cam * (diag * 3.0)
        cam.rotation_euler = (-dir_to_cam).to_track_quat("-Z", "Y").to_euler()
        bpy.context.view_layer.update()

    for view, (c, d, sc) in {"overall": (center_all, diag_all, 1.22),
                             "ball": (center_ball, diag_ball, 7.0)}.items():
        set_camera(c, d, sc)
        s.render.filepath = os.path.join(HERE, f"l15_{tag}_{view}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDER_OK", tag, view, "ortho", round(cam.data.ortho_scale, 5), flush=True)


render_file("parts_v5d.blend", "before")
render_file("parts_v6.blend", "after")
print("DONE", flush=True)
