"""L15：定位 L_JointPin 红球的几何性质、装配关系与镜像位空缺。"""
import bpy
import json
import os
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v5d.blend"))
deps = bpy.context.evaluated_depsgraph_get()

MAIN = sorted([o for o in bpy.data.objects if o.type == "MESH"
               and o.name.startswith(("CORE_", "L_", "R_"))
               and not o.name.startswith(("DETAIL_", "MIRROR_", "SYMREPLACE_"))],
              key=lambda o: o.name)
by = {o.name: o for o in MAIN}
ball = by["L_JointPin"]


def world_verts(o):
    eo = o.evaluated_get(deps)
    me = eo.to_mesh()
    b = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", b)
    v = b.reshape(-1, 3).astype(float)
    eo.to_mesh_clear()
    M = np.array(o.matrix_world, dtype=float)
    return v @ M[:3, :3].T + M[:3, 3]


V = world_verts(ball)
ctr = V.mean(0)
rad = np.linalg.norm(V - ctr, axis=1)
print("BALL faces", len(ball.data.polygons), "verts", len(V), flush=True)
print("BALL center", np.round(ctr, 5).tolist(), flush=True)
print("BALL radius q", np.round(np.quantile(rad, [0, .01, .25, .5, .75, .99, 1]), 6).tolist(),
      "std", round(float(rad.std()), 7), flush=True)
print("BALL watertight-ish volume", round(float(ball.data.calc_volume()) if hasattr(ball.data, 'calc_volume') else -1, 8), flush=True)

# 用球面采样点测到其它件的距离
rng = np.random.default_rng(20261109)
idx = rng.choice(len(V), min(1200, len(V)), replace=False)
samples = V[idx]

rows = []
for name, o in by.items():
    if name == "L_JointPin":
        continue
    bvh = BVHTree.FromObject(o.evaluated_get(deps), deps, deform=True)
    ds = []
    for p in samples[:400]:
        r = bvh.find_nearest(Vector(p))
        ds.append(r[3] if r and r[3] is not None else 9.9)
    ds = np.array(ds)
    rows.append(dict(name=name, min=float(ds.min()), p10=float(np.quantile(ds, .1)),
                     median=float(np.median(ds)), mean=float(ds.mean()),
                     within_R=int((ds < 0.02).sum()),
                     ctr=np.round(np.array([float(x) for x in o.bound_box[0]]), 4).tolist()))
rows.sort(key=lambda x: x["min"])
print("=== NEAREST PARTS TO BALL (400 samples) ===", flush=True)
for r in rows[:10]:
    print(f"  {r['name']:<20} min={r['min']:.6f} p10={r['p10']:.6f} "
          f"median={r['median']:.6f} within_0.02={r['within_R']}", flush=True)

# 镜像位（x 取反）是否有零件：把球面点镜像后测最近距离
mirror = samples.copy()
mirror[:, 0] = 2 * 0.0 - mirror[:, 0]     # 以 x=0 为中轴（模型整体中轴近 0）
print("=== MIRROR SIDE (x -> -x) NEAREST ===", flush=True)
mrows = []
for name, o in by.items():
    if name == "L_JointPin":
        continue
    bvh = BVHTree.FromObject(o.evaluated_get(deps), deps, deform=True)
    ds = []
    for p in mirror[:300]:
        r = bvh.find_nearest(Vector(p))
        ds.append(r[3] if r and r[3] is not None else 9.9)
    ds = np.array(ds)
    mrows.append((name, float(ds.min()), float(np.median(ds))))
mrows.sort(key=lambda x: x[1])
for n, mn, md in mrows[:6]:
    print(f"  {n:<20} min={mn:.6f} median={md:.6f}", flush=True)

# 主体整体中轴
allv = np.concatenate([world_verts(o)[::50] for o in MAIN])
print("MODEL X RANGE", round(float(allv[:, 0].min()), 4), round(float(allv[:, 0].max()), 4),
      "Z RANGE", round(float(allv[:, 2].min()), 4), round(float(allv[:, 2].max()), 4), flush=True)

# 球附近是否有"窝"：找最近件上距离球心 ~R 的表面点数量与方位
R = float(np.median(rad))
near_names = [r["name"] for r in rows[:4]]
print("=== SOCKET CHECK (surface points near ball center) ===", flush=True)
for name in near_names:
    o = by[name]
    w = world_verts(o)
    d = np.linalg.norm(w - ctr, axis=1)
    shell = w[(d > R * 0.85) & (d < R * 1.35)]
    print(f"  {name:<20} n_in_shell={len(shell)} min_d={d.min():.5f} "
          f"p1={np.quantile(d,.01):.5f}", flush=True)

json.dump(dict(center=ctr.tolist(), radius_quantiles=np.quantile(rad, [0, .25, .5, .75, 1]).tolist(),
               near=rows[:10], mirror=mrows[:6]),
          open(os.path.join(HERE, "l15_ball_diagnosis.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("WROTE l15_ball_diagnosis.json", flush=True)
