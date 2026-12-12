"""L16 可见证据：v6/v7 × rest/摆腿30° 的同相机四联渲染 + 全身 rest 对照。

同相机 = 两版共用 v6 球部 bbox 算出的固定 center/dir/ortho_scale，
避免"各自对准"把差异抹平或放大。输出 l16_v6_rest.png / l16_v6_pose30.png /
l16_v7_rest.png / l16_v7_pose30.png / l16_v6_overall.png / l16_v7_overall.png。
"""
import bpy
import json
import math
import os
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
CAM = json.load(open(os.path.join(HERE, "l15_ball_camera.json"), encoding="utf-8"))
CTR = Vector(CAM["center"])
R = float(CAM["radius"])
DIR = Vector(CAM["dir"]).normalized()
POSE_DEG = 30.0
LOCAL_SCALE = R * 14.0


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


def set_cam(s, center, scale, direction):
    cam = s.camera
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = scale
    cam.location = center + direction * (scale * 3.0)
    cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()


def render_file(blend, tag):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, blend))
    s = setup_render()
    arm = bpy.data.objects["PartRig"]
    pb = arm.pose.bones["L_Leg"]
    pb.rotation_mode = "XYZ"

    # 局部球部：固定相机，两版完全一致
    set_cam(s, CTR, LOCAL_SCALE, DIR)
    for state in ("rest", "pose30"):
        pb.rotation_euler = ((math.radians(POSE_DEG), 0.0, 0.0)
                             if state == "pose30" else (0.0, 0.0, 0.0))
        bpy.context.view_layer.update()
        bpy.context.evaluated_depsgraph_get().update()
        s.render.filepath = os.path.join(HERE, f"l16_{tag}_{state}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDER_OK", tag, state, flush=True)

    # 全身 rest：确认结构合并未改变外观
    pb.rotation_euler = (0.0, 0.0, 0.0)
    mains = [o for o in bpy.data.objects if o.type == "MESH"
             and not o.name.startswith(("MIRROR_", "SYMREPLACE_", "DETAIL_RIB_"))]
    pts = np.array([tuple(o.matrix_world @ Vector(c)) for o in mains for c in o.bound_box])
    lo, hi = pts.min(0), pts.max(0)
    center_all = Vector((lo + hi) * 0.5)
    diag_all = float(np.linalg.norm(hi - lo))
    cam_dir = s.camera.matrix_world.to_quaternion() @ Vector((0, 0, 1))
    # 用原始工程相机方向而非刚被局部相机改过的方向
    cam_dir = Vector((0.55, -0.75, 0.45)).normalized()
    set_cam(s, center_all, diag_all * 1.22, cam_dir)
    s.render.filepath = os.path.join(HERE, f"l16_{tag}_overall.png")
    bpy.ops.render.render(write_still=True)
    print("RENDER_OK", tag, "overall", flush=True)


render_file("parts_v6.blend", "v6")
render_file("parts_v7.blend", "v7")
print("DONE", flush=True)
