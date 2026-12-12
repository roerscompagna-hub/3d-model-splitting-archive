"""L15 诊断：把 v5d 工程里所有对象按来源分类，定位截图中的杂物与红色球。"""
import bpy
import json
import os
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v5d.blend"))


def bsdf_color(mat):
    if not mat:
        return None
    if mat.use_nodes:
        b = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if b:
            return [round(float(x), 3) for x in b.inputs["Base Color"].default_value]
    return [round(float(x), 3) for x in mat.diffuse_color]


def obj_info(o):
    rec = dict(
        name=o.name,
        type=o.type,
        collections=[c.name for c in o.users_collection],
        hide_render=bool(o.hide_render),
        hide_viewport=bool(o.hide_viewport),
        hide_get=bool(o.hide_get()) if hasattr(o, "hide_get") else None,
        select=bool(o.select_get()) if hasattr(o, "select_get") else None,
    )
    if o.type == "MESH":
        me = o.data
        bb = np.array([tuple(o.matrix_world @ Vector(c)) for c in o.bound_box])
        lo, hi = bb.min(0), bb.max(0)
        size = hi - lo
        rec.update(
            verts=len(me.vertices),
            faces=len(me.polygons),
            lo=[round(float(x), 5) for x in lo],
            hi=[round(float(x), 5) for x in hi],
            size=[round(float(x), 5) for x in size],
            ctr=[round(float(x), 5) for x in (lo + hi) * 0.5],
            vgroups=[g.name for g in o.vertex_groups],
            modifiers=[m.type for m in o.modifiers],
            materials=[dict(name=m.name, color=bsdf_color(m)) for m in me.materials if m],
        )
        s = np.sort(size)[::-1]
        rec["aspect"] = [round(float(s[1] / max(s[0], 1e-9)), 3),
                         round(float(s[2] / max(s[0], 1e-9)), 3)]
    return rec


allrec = [obj_info(o) for o in bpy.data.objects]
meshes = [r for r in allrec if r["type"] == "MESH"]

groups = {
    "main23": [r for r in meshes if r["name"].startswith(("CORE_", "L_", "R_"))
               and not r["name"].startswith(("DETAIL_", "MIRROR_"))],
    "detail_ribs": [r for r in meshes if r["name"].startswith("DETAIL_RIB_")],
    "candidates": [r for r in meshes if r["name"].startswith("MIRROR_")],
    "other_mesh": [r for r in meshes if not r["name"].startswith(
        ("CORE_", "L_", "R_", "DETAIL_RIB_", "MIRROR_"))],
    "non_mesh": [r for r in allrec if r["type"] != "MESH"],
}

print("=== GROUP COUNTS ===", {k: len(v) for k, v in groups.items()}, flush=True)
print("=== NON-MESH OBJECTS ===", flush=True)
for r in groups["non_mesh"]:
    print("  ", r["name"], r["type"], "hide", r["hide_viewport"], r["hide_get"], flush=True)

print("=== DETAIL RIBS ===", flush=True)
for r in groups["detail_ribs"]:
    print(f"  {r['name']:<32} faces={r['faces']:>7} size={r['size']} "
          f"ctr={r['ctr']} hide={r['hide_get']} vg={len(r['vgroups'])} "
          f"color={r['materials'][0]['color'] if r['materials'] else None}", flush=True)

print("=== CANDIDATES ===", flush=True)
for r in groups["candidates"]:
    print(f"  {r['name']:<36} faces={r['faces']:>7} hide={r['hide_get']}/{r['hide_render']} "
          f"ctr={r['ctr']}", flush=True)

print("=== OTHER MESH ===", flush=True)
for r in groups["other_mesh"]:
    print("  ", r["name"], "faces", r["faces"], "color", r["materials"], flush=True)

print("=== MAIN 23 (sorted by faces) ===", flush=True)
for r in sorted(groups["main23"], key=lambda x: x["faces"]):
    col = r["materials"][0]["color"] if r["materials"] else None
    print(f"  {r['name']:<20} faces={r['faces']:>7} size={r['size']} "
          f"aspect={r['aspect']} ctr={r['ctr']} color={col}", flush=True)

# 找红色材质 + 近似球形（三轴接近）的候选
print("=== RED / SPHERE SUSPECTS ===", flush=True)
for r in groups["main23"]:
    if not r["materials"]:
        continue
    c = r["materials"][0]["color"][:3]
    reddish = c[0] > c[1] * 1.25 and c[0] > c[2] * 1.25 and c[0] > 0.3
    spherical = r["aspect"][0] > 0.75 and r["aspect"][1] > 0.7
    if reddish or spherical:
        print(f"  {r['name']:<20} reddish={reddish} spherical={spherical} "
              f"aspect={r['aspect']} faces={r['faces']} color={c} size={r['size']}", flush=True)

json.dump(dict(groups=groups, all=allrec),
          open(os.path.join(HERE, "l15_object_inventory.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("WROTE l15_object_inventory.json", flush=True)
