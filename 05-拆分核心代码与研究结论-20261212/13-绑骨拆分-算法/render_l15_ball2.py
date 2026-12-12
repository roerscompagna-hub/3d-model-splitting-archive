"""L15：按球面可见点数量挑选最佳相机方向，重渲染红球对照。"""
import bpy
import json
import os
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v5d.blend"))
deps = bpy.context.evaluated_depsgraph_get()
ball = bpy.data.objects["L_JointPin"]
bp = np.array([tuple(ball.matrix_world @ Vector(c)) for c in ball.bound_box])
lo, hi = bp.min(0), bp.max(0)
ctr = Vector((lo + hi) * 0.5)
R = float(np.linalg.norm(hi - lo)) * 0.5

# 球面采样点（直接取网格顶点，按世界坐标）
eo = ball.evaluated_get(deps)
me = eo.to_mesh()
buf = np.empty(len(me.vertices) * 3, dtype=np.float32)
me.vertices.foreach_get("co", buf)
V = buf.reshape(-1, 3).astype(float)
eo.to_mesh_clear()
M = np.array(ball.matrix_world, dtype=float)
V = V @ M[:3, :3].T + M[:3, 3]
rng = np.random.default_rng(15)
S = V[rng.choice(len(V), min(220, len(V)), replace=False)]

cands = []
for i in range(-3, 4):
    for j in range(-3, 4):
        for k in range(-2, 3):
            d = Vector((float(i), float(j), float(k)))
            if d.length < 1e-6:
                continue
            d.normalize()
            n = 0
            for p in S:
                q = Vector(p) + d * (R * 6.0)
                hit = bpy.context.scene.ray_cast(deps, q, -d, distance=R * 14.0)
                if hit[0] and hit[4] is not None and hit[4].name == "L_JointPin":
                    n += 1
            cands.append((n, d))
cands.sort(key=lambda x: -x[0])
print("TOP_VISIBLE", [(n, tuple(round(v, 3) for v in d)) for n, d in cands[:6]], flush=True)
best = cands[0][1]
print("CHOSEN", tuple(round(v, 4) for v in best), "visible_pts", cands[0][0], "/", len(S), flush=True)
json.dump(dict(center=list(ctr), radius=R, dir=list(best),
               visible_points=cands[0][0], samples=len(S)),
          open(os.path.join(HERE, "l15_ball_camera.json"), "w", encoding="utf-8"), indent=2)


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
    s.render.image_settings.file_format = "PNG"
    s.render.film_transparent = False
    return s


for blend, tag in [("parts_v5d.blend", "before"), ("parts_v6.blend", "after")]:
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, blend))
    s = setup_render()
    cam = s.camera
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = R * 9.0
    cam.location = ctr + best * (R * 9.0)
    cam.rotation_euler = (-best).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    s.render.filepath = os.path.join(HERE, f"l15_{tag}_ball_best.png")
    bpy.ops.render.render(write_still=True)
    print("RENDER_OK", tag, flush=True)
print("DONE", flush=True)
