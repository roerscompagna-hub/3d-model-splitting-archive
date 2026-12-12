"""L16 隔离证据：只渲染 L_Leg（v7 含并入的球）与 L_JointPin（v6 独立球），
排除其它零件的遮挡，让"摆腿时球留在原地 vs 球随腿走"一眼可辨。

只改渲染期 hide_render，不保存 .blend。
输出 l16_iso_{v6,v7}_{rest,pose30}.png。
"""
import bpy
import json
import math
import os
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
CAM = json.load(open(os.path.join(HERE, "l15_ball_camera.json"), encoding="utf-8"))
CTR = Vector(CAM["center"])
R = float(CAM["radius"])
DIR = Vector(CAM["dir"]).normalized()
POSE_DEG = 30.0
KEEP_V6 = {"L_Leg", "L_JointPin"}
KEEP_V7 = {"L_Leg"}


def setup():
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


def render_file(blend, tag, keep):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, blend))
    s = setup()
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name not in keep:
            o.hide_render = True
    hidden = [o.name for o in bpy.data.objects
              if o.type == "MESH" and o.name not in keep]
    print("ISO", tag, "kept", sorted(keep), "hidden", len(hidden), flush=True)

    cam = s.camera
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = R * 11.0
    cam.location = CTR + DIR * (R * 33.0)
    cam.rotation_euler = (-DIR).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()

    pb = bpy.data.objects["PartRig"].pose.bones["L_Leg"]
    pb.rotation_mode = "XYZ"
    for state in ("rest", "pose30"):
        pb.rotation_euler = ((math.radians(POSE_DEG), 0.0, 0.0)
                             if state == "pose30" else (0.0, 0.0, 0.0))
        bpy.context.view_layer.update()
        bpy.context.evaluated_depsgraph_get().update()
        s.render.filepath = os.path.join(HERE, f"l16_iso_{tag}_{state}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDER_OK", "iso", tag, state, flush=True)


render_file("parts_v6.blend", "v6", KEEP_V6)
render_file("parts_v7.blend", "v7", KEEP_V7)
print("DONE", flush=True)
