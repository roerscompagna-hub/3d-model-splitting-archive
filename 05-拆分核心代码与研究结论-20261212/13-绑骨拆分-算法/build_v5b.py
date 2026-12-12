"""L14 / 步骤 C：构建 v5 细节层（非破坏性、可开关）。

局部 Bevel 已被证伪（clamp 钳死），改走两条不碰主体网格拓扑的路线：

  A. 结构加强筋：从每件 >30° 的连续锐边链提取路径，生成贴棱的细管，
     转成网格后按件刚性绑定到对应骨骼，放进独立 Collection。
  B. 分色边界柔化：给主件材质插入一个共享节点组，用 Fresnel 掠射角
     在零件边缘生成柔和暗边，把 1px 硬切换包成有厚度的接缝。
     组内 SOFT_STRENGTH 一个 Value 节点即可全局开关（0 / 1）。

源几何、骨架、约束、候选全部不动。
"""
import bpy
import bmesh
import math
import os
import json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v4.blend"))

ANGLE_DEG = 25.0
MIN_CHAIN = 12          # 第二轮：放宽到 12 顶点，覆盖更多装甲棱
MAX_CHAIN = 2000
TUBE_R = 0.0030         # 第二轮：约 2.9 × 边长中位，保证可见
DARK = (0.14, 0.16, 0.20, 1.0)

arm = bpy.data.objects["PartRig"]
mains = [o for o in bpy.data.objects
         if o.type == "MESH" and not o.hide_render
         and any(m.type == "ARMATURE" for m in o.modifiers)]
mains.sort(key=lambda o: o.name)
print("MAIN_OBJECTS", len(mains), flush=True)

# ---------------------------------------------------------------- A. 加强筋
detail_coll = bpy.data.collections.get("08_DETAIL 结构加强筋（可开关）")
if detail_coll is None:
    detail_coll = bpy.data.collections.new("08_DETAIL 结构加强筋（可开关）")
    bpy.context.scene.collection.children.link(detail_coll)

rib_mat = bpy.data.materials.get("MAT_DETAIL_Rib")
if rib_mat is None:
    rib_mat = bpy.data.materials.new("MAT_DETAIL_Rib")
    rib_mat.diffuse_color = (0.98, 0.80, 0.32, 1.0)
    rib_mat.use_nodes = True
    bs = next(n for n in rib_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = (0.98, 0.80, 0.32, 1.0)
    bs.inputs["Metallic"].default_value = 0.65
    bs.inputs["Roughness"].default_value = 0.32


def sharp_paths(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    adj = {}
    n_sharp = 0
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        a = e.link_faces[0].normal
        b = e.link_faces[1].normal
        ang = math.degrees(math.acos(max(-1.0, min(1.0, a.dot(b)))))
        if ang <= ANGLE_DEG:
            continue
        i, j = e.verts[0].index, e.verts[1].index
        adj.setdefault(i, []).append(j)
        adj.setdefault(j, []).append(i)
        n_sharp += 1
    bm.free()

    used, paths = set(), []

    def walk(start):
        path = [start]
        used.add(start)
        prev, cur = None, start
        while len(path) < MAX_CHAIN:
            cand = [w for w in adj[cur] if w != prev and w not in used]
            if not cand:
                break
            w = cand[0]
            used.add(w)
            path.append(w)
            prev, cur = cur, w
        return path

    # 先走端点（度数 1），再走残余环与分叉
    for v in sorted(adj, key=lambda x: len(adj[x])):
        if v in used:
            continue
        p = walk(v)
        if len(p) >= MIN_CHAIN:
            paths.append(p)
    return n_sharp, paths


coords_cache = {}
rib_summary = []
for obj in mains:
    vv = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", vv)
    coords_cache[obj.name] = vv.reshape(-1, 3)
    n_sharp, paths = sharp_paths(obj)
    if not paths:
        rib_summary.append(dict(part=obj.name, sharp_edges=n_sharp, chains=0, points=0))
        continue

    cu = bpy.data.curves.new(f"RIB_{obj.name}", "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = 1
    cu.bevel_depth = TUBE_R
    cu.bevel_resolution = 2
    cu.use_fill_caps = True
    V = coords_cache[obj.name]
    total_pts = 0
    for p in paths:
        sp = cu.splines.new("POLY")
        sp.points.add(len(p) - 1)
        for k, vi in enumerate(p):
            x, y, z = V[vi]
            sp.points[k].co = (float(x), float(y), float(z), 1.0)
        total_pts += len(p)
    rib = bpy.data.objects.new(f"DETAIL_RIB_{obj.name}", cu)
    detail_coll.objects.link(rib)

    # 转为网格，才能挂顶点组 + Armature（与主体同样的刚性绑法）
    bpy.ops.object.select_all(action="DESELECT")
    rib.select_set(True)
    bpy.context.view_layer.objects.active = rib
    bpy.ops.object.convert(target="MESH")
    rib = bpy.context.view_layer.objects.active
    # 第二轮：curve->mesh 会在每条 spline 两端留下开口，用 holes_fill 补成封闭实体
    bm2 = bmesh.new()
    bm2.from_mesh(rib.data)
    open_edges = [e for e in bm2.edges if e.is_boundary]
    if open_edges:
        bmesh.ops.holes_fill(bm2, edges=open_edges, sides=0)
        bm2.to_mesh(rib.data)
        rib.data.update()
    bm2.free()
    rib.data.materials.append(rib_mat)
    bone_name = obj.vertex_groups[0].name if obj.vertex_groups else "CORE_Torso"
    vg = rib.vertex_groups.new(name=bone_name)
    vg.add(list(range(len(rib.data.vertices))), 1.0, "REPLACE")
    am = rib.modifiers.new("RibArmature", "ARMATURE")
    am.object = arm
    rib["L14_detail"] = True
    rib["L14_source_part"] = obj.name
    rib_summary.append(dict(part=obj.name, sharp_edges=n_sharp, chains=len(paths),
                            points=total_pts, rib_verts=len(rib.data.vertices),
                            rib_faces=len(rib.data.polygons), bone=bone_name))
    print(f"RIB {obj.name:<18} sharp={n_sharp:>6} chains={len(paths):>4} "
          f"pts={total_pts:>6} rib_faces={len(rib.data.polygons):>7}", flush=True)

# ------------------------------------------------------- B. 分色边界柔化组
ng = bpy.data.node_groups.get("NG_L14_EdgeSoft")
if ng is None:
    ng = bpy.data.node_groups.new("NG_L14_EdgeSoft", "ShaderNodeTree")
    ng.interface.new_socket(name="Color", in_out="INPUT", socket_type="NodeSocketColor")
    ng.interface.new_socket(name="Out", in_out="OUTPUT", socket_type="NodeSocketColor")
    gi = ng.nodes.new("NodeGroupInput")
    gi.location = (-620, 0)
    go = ng.nodes.new("NodeGroupOutput")
    go.location = (260, 0)
    fr = ng.nodes.new("ShaderNodeFresnel")
    fr.inputs["IOR"].default_value = 1.45
    fr.location = (-620, -240)
    mr = ng.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.04
    mr.inputs["From Max"].default_value = 0.50
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 1.0
    mr.clamp = True
    mr.location = (-400, -240)
    val = ng.nodes.new("ShaderNodeValue")
    val.name = "SOFT_STRENGTH"
    val.label = "SOFT_STRENGTH（0=关 / 1=开）"
    val.outputs[0].default_value = 1.0
    val.location = (-400, -450)
    mul = ng.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.location = (-180, -290)
    try:
        mix = ng.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MIX"
        mix.inputs["Color2"].default_value = DARK
        ng.links.new(gi.outputs["Color"], mix.inputs["Color1"])
        ng.links.new(mix.outputs["Color"], go.inputs["Out"])
        mix_socket = mix.inputs["Fac"]
        mix_out = "Color"
    except Exception as ex:
        print("MIXRGB_FALLBACK", type(ex).__name__, flush=True)
        mix = ng.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[7].default_value = DARK
        ng.links.new(gi.outputs["Color"], mix.inputs[6])
        ng.links.new(mix.outputs[2], go.inputs["Out"])
        mix_socket = mix.inputs[0]
        mix_out = "Result"
    mix.location = (20, 0)
    ng.links.new(fr.outputs["Fac"], mr.inputs["Value"])
    ng.links.new(mr.outputs["Result"], mul.inputs[0])
    ng.links.new(val.outputs[0], mul.inputs[1])
    ng.links.new(mul.outputs[0], mix_socket)

mats = {}
for obj in mains:
    for m in obj.data.materials:
        if m:
            mats[m.name] = m
patched = []
for name, mat in mats.items():
    if not mat.use_nodes:
        continue
    bs = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bs is None:
        continue
    inp = bs.inputs["Base Color"]
    if any(l.from_node.type == "GROUP" and getattr(l.from_node, "node_tree", None) == ng
           for l in inp.links):
        continue
    src = inp.links[0].from_socket if inp.is_linked else None
    orig = tuple(inp.default_value)
    gn = mat.node_tree.nodes.new("ShaderNodeGroup")
    gn.node_tree = ng
    gn.label = "L14 分色边界柔化"
    gn.location = (bs.location.x - 320, bs.location.y - 120)
    if src is not None:
        mat.node_tree.links.new(src, gn.inputs["Color"])
    else:
        gn.inputs["Color"].default_value = orig
    mat.node_tree.links.new(gn.outputs["Out"], inp)
    patched.append(name)
print("SOFT_PATCHED_MATERIALS", len(patched), flush=True)

# ------------------------------------------------------------------ 保存
# 默认全开：加强筋可见、柔化强度 1
for o in detail_coll.objects:
    o.hide_render = False
    o.hide_set(False)
bpy.data.node_groups["NG_L14_EdgeSoft"].nodes["SOFT_STRENGTH"].outputs[0].default_value = 1.0

out = os.path.join(HERE, "parts_v5b.blend")
bpy.ops.wm.save_as_mainfile(filepath=out)
report = dict(base="parts_v4.blend", angle_deg=ANGLE_DEG, min_chain=MIN_CHAIN,
              tube_radius=TUBE_R, rib_objects=len([x for x in rib_summary if x["chains"]]),
              rib_chains=sum(x["chains"] for x in rib_summary),
              rib_faces=sum(x.get("rib_faces", 0) for x in rib_summary),
              soft_materials=len(patched), rib_summary=rib_summary,
              soft_switch="NG_L14_EdgeSoft / SOFT_STRENGTH (0=off, 1=on)",
              detail_collection=detail_coll.name,
              note="主体网格、骨架层级、23 个约束、10 个候选全部未改动")
json.dump(report, open(os.path.join(HERE, "v5b_build_report.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("SAVED", out, "rib_objects", report["rib_objects"],
      "chains", report["rib_chains"], "rib_faces", report["rib_faces"], flush=True)
