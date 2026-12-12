"""L14 渲染口径测试：v5 的柔化是 shader 节点，WORKBENCH 看不到，必须用 Eevee。
先出一张小图确认不过曝、颜色正常，再定四格对照的渲染参数。
"""
import bpy
import os

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v5.blend"))
s = bpy.context.scene
print("OLD_ENGINE", s.render.engine, "VIEW", s.view_settings.view_transform,
      "LOOK", s.view_settings.look, flush=True)
print("LIGHTS_BEFORE", [(o.name, round(o.data.energy, 2))
                        for o in bpy.data.objects if o.type == "LIGHT"], flush=True)

s.render.engine = "BLENDER_EEVEE_NEXT"
s.view_settings.view_transform = "Standard"
try:
    s.view_settings.look = "Medium High Contrast"
except Exception as e:
    print("LOOK_FALLBACK", type(e).__name__, flush=True)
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
print("LIGHTS_AFTER", [(o.name, round(o.data.energy, 3))
                       for o in bpy.data.objects if o.type == "LIGHT"], flush=True)

s.render.resolution_x = 900
s.render.resolution_y = 900
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.filepath = os.path.join(HERE, "test_eevee_v5.png")
bpy.ops.render.render(write_still=True)
print("RENDER_OK", s.render.filepath, flush=True)
