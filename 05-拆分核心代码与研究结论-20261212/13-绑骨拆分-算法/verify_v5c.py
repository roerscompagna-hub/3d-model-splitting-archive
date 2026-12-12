"""L14 跨文件复验：v5 相对 v4 是否只新增、不改动。

检查项：
  1. 23 件主体源网格顶点/面/bbox 完全一致
  2. 骨骼 rest pose、父级、23 个约束值完全一致
  3. 10 个候选仍隐藏
  4. 加强筋：封闭性、顶点组、Armature 绑定、贴合主体表面距离
  5. 柔化节点组：存在、23 材质接入、开关默认 1
"""
import bpy
import os
import json
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
PREFIX = ("MIRROR_", "SYMREPLACE_")


def snapshot():
    out = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or o.name.startswith(PREFIX) or o.get("L14_detail"):
            continue
        v = np.empty(len(o.data.vertices) * 3, dtype=np.float32)
        o.data.vertices.foreach_get("co", v)
        v = v.reshape(-1, 3).astype(float)
        out[o.name] = dict(verts=len(o.data.vertices), faces=len(o.data.polygons),
                           lo=v.min(0).round(8).tolist(), hi=v.max(0).round(8).tolist(),
                           mean=v.mean(0).round(8).tolist(),
                           vg=[g.name for g in o.vertex_groups],
                           mods=[m.type for m in o.modifiers])
    arm = bpy.data.objects["PartRig"]
    bones = {b.name: dict(head=[round(x, 8) for x in b.head_local],
                          tail=[round(x, 8) for x in b.tail_local],
                          parent=b.parent.name if b.parent else None)
             for b in arm.data.bones}
    cons = {pb.name: {c.name: (c.type, c.mute,
                               round(c.min_x, 7), round(c.max_x, 7),
                               round(c.min_y, 7), round(c.max_y, 7),
                               round(c.min_z, 7), round(c.max_z, 7))
                      for c in pb.constraints}
            for pb in arm.pose.bones}
    cands = {o.name: o.hide_render for o in bpy.data.objects
             if o.type == "MESH" and o.name.startswith(PREFIX)}
    return out, bones, cons, cands


bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v4.blend"))
a_geo, a_bones, a_cons, a_cands = snapshot()
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v5c.blend"))
b_geo, b_bones, b_cons, b_cands = snapshot()

print("GEOMETRY names_equal", set(a_geo) == set(b_geo), "n", len(b_geo), flush=True)
maxdev = max(max(abs(np.array(a_geo[n][k]) - np.array(b_geo[n][k])).max()
                 for k in ("lo", "hi", "mean")) for n in a_geo)
same = all(a_geo[n]["verts"] == b_geo[n]["verts"] and
           a_geo[n]["faces"] == b_geo[n]["faces"] and
           a_geo[n]["vg"] == b_geo[n]["vg"] and
           a_geo[n]["mods"] == b_geo[n]["mods"] for n in a_geo)
print("GEOMETRY max_bbox_dev", maxdev, "counts_vg_mods_identical", same, flush=True)
print("REST_POSE bones_identical", a_bones == b_bones, flush=True)
print("CONSTRAINTS identical", a_cons == b_cons, "count",
      sum(len(x) for x in b_cons.values()), flush=True)
print("CANDIDATES all_hidden", all(b_cands.values()), "same", a_cands == b_cands, flush=True)

# ---- 加强筋检查 ----
ribs = [o for o in bpy.data.objects if o.get("L14_detail")]
deps = bpy.context.evaluated_depsgraph_get()
rib_rec = []
for rib in ribs:
    eo = rib.evaluated_get(deps)
    me = eo.to_mesh()
    nl, ne, nf = len(me.loops), len(me.edges), len(me.polygons)
    ei = np.empty(nl, dtype=np.int32)
    me.loops.foreach_get("edge_index", ei)
    cnt = np.bincount(ei, minlength=ne)
    vb = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", vb)
    vv = vb.reshape(-1, 3).astype(float)
    eo.to_mesh_clear()

    src = bpy.data.objects[rib["L14_source_part"]]
    bvh = BVHTree.FromObject(src.evaluated_get(deps), deps, deform=True)
    rng = np.random.default_rng(42)
    idx = rng.choice(len(vv), min(200, len(vv)), replace=False)
    ds = []
    for p in vv[idx]:
        r = bvh.find_nearest(Vector(p))
        if r and r[3] is not None:
            ds.append(r[3])
    rec = dict(name=rib.name, source=src.name,
               verts=len(vv), faces=nf,
               boundary_edges=int((cnt == 1).sum()),
               nonmanifold_edges=int((cnt > 2).sum()),
               vg=[g.name for g in rib.vertex_groups],
               has_armature=any(m.type == "ARMATURE" for m in rib.modifiers),
               surface_dist_mean=round(float(np.mean(ds)), 8) if ds else None,
               surface_dist_max=round(float(np.max(ds)), 8) if ds else None)
    rib_rec.append(rec)
    print(f"RIB {rib.name:<34} faces={rec['faces']:>6} "
          f"boundary={rec['boundary_edges']:>4} nonmani={rec['nonmanifold_edges']:>4} "
          f"arm={rec['has_armature']} dist_mean={rec['surface_dist_mean']} "
          f"dist_max={rec['surface_dist_max']}", flush=True)

bound_ok = all(r["boundary_edges"] == 0 and r["nonmanifold_edges"] == 0 for r in rib_rec)
arm_ok = all(r["has_armature"] and len(r["vg"]) == 1 for r in rib_rec)
dmax = max(r["surface_dist_max"] or 0 for r in rib_rec)
print("RIBS watertight_all", bound_ok, "rigged_all", arm_ok,
      "max_surface_dist", dmax, flush=True)

# ---- 柔化节点组 ----
ng = bpy.data.node_groups.get("NG_L14_EdgeSoft")
strength = ng.nodes["SOFT_STRENGTH"].outputs[0].default_value if ng else None
mats = {m.name: m for o in bpy.data.objects if o.type == "MESH"
        for m in o.data.materials if m}
patched = [n for n, m in mats.items()
           if any(x.type == "GROUP" and x.node_tree == ng for x in m.node_tree.nodes)]
print("SOFT group_exists", ng is not None, "strength", strength,
      "patched_materials", len(patched), flush=True)

report = dict(geometry_max_bbox_dev=maxdev, geometry_all_identical=same,
              rest_pose_identical=a_bones == b_bones,
              constraints_identical=a_cons == b_cons,
              constraints_count=sum(len(x) for x in b_cons.values()),
              candidates_all_hidden=all(b_cands.values()),
              ribs=dict(count=len(rib_rec), all_watertight=bool(bound_ok),
                        all_rigged=bool(arm_ok), max_surface_dist=dmax,
                        total_faces=sum(r["faces"] for r in rib_rec),
                        detail=rib_rec),
              soft=dict(group_exists=ng is not None, strength=strength,
                        patched_materials=len(patched)))
json.dump(report, open(os.path.join(HERE, "verify_v5c.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("WROTE verify_v5c.json", flush=True)
