"""L14 / 步骤 B：局部倒角宽度扫描（v4 基线，非破坏性）。

在 v4 基线上，只对二面角 > ANGLE 的边加 BEVEL 修改器（不 apply），
扫描多档 width，量化：
  - 面数/顶点数增量是否随 width 单调变化（R4 里三档完全相同 = 被 clamp 钳死）
  - >30° 锐边剩余数量（细节是否真的把硬棱圆化）
  - 边界边/非流形边（封闭性）
  - 体积变化、包围盒变化、表面最大偏移（几何安全性）

只在 3 件代表件上扫描，避免 174 万面 × 多档的开销。
"""
import bpy
import bmesh
import os
import json
import math
import time
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "parts_v4.blend"))

ANGLE_DEG = 30.0
WIDTHS = [0.0002, 0.0005, 0.0010, 0.0020]
PROBES = ["L_Wing", "CORE_Torso", "L_Foot"]  # 高 / 中 / 低锐边占比
N_SAMPLE = 600
rng = np.random.default_rng(20261109)


def mesh_stats(obj, deps, samples=None):
    eo = obj.evaluated_get(deps)
    me = eo.to_mesh()
    nv, nf, ne, nl = len(me.vertices), len(me.polygons), len(me.edges), len(me.loops)
    vb = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", vb)
    v = vb.reshape(-1, 3).astype(float)
    ei = np.empty(nl, dtype=np.int32)
    me.loops.foreach_get("edge_index", ei)
    lt = np.empty(nf, dtype=np.int32)
    me.polygons.foreach_get("loop_total", lt)
    pi = np.repeat(np.arange(nf), lt)
    nb = np.empty(nf * 3, dtype=np.float32)
    me.polygons.foreach_get("normal", nb)
    pn = nb.reshape(-1, 3).astype(float)

    cnt = np.bincount(ei, minlength=ne)
    boundary = int((cnt == 1).sum())
    nonmanifold = int((cnt > 2).sum())

    # 每条内部边两侧面法线夹角
    order = np.argsort(ei)
    ei_s, pi_s = ei[order], pi[order]
    _, start, counts = np.unique(ei_s, return_index=True, return_counts=True)
    m2 = counts == 2
    f = start[m2]
    d = np.einsum("ij,ij->i", pn[pi_s[f]], pn[pi_s[f + 1]])
    ang = np.degrees(np.arccos(np.clip(d, -1.0, 1.0)))
    sharp30 = int((ang > 30).sum())
    sharp45 = int((ang > 45).sum())

    bm = bmesh.new()
    bm.from_mesh(me)
    vol = float(bm.calc_volume(signed=False))
    bm.free()

    max_dev = mean_dev = None
    if samples is not None:
        bvh = BVHTree.FromObject(eo, deps, deform=True)
        ds = []
        for p in samples:
            r = bvh.find_nearest(Vector(p))
            if r and r[3] is not None:
                ds.append(r[3])
        if ds:
            max_dev = float(np.max(ds))
            mean_dev = float(np.mean(ds))

    eo.to_mesh_clear()
    return dict(verts=nv, faces=nf, edges=ne, boundary_edges=boundary,
                nonmanifold_edges=nonmanifold, volume=round(vol, 9),
                sharp_gt30=sharp30, sharp_gt45=sharp45,
                bbox_min=[round(float(x), 7) for x in v.min(0)],
                bbox_max=[round(float(x), 7) for x in v.max(0)],
                surface_max_dev=None if max_dev is None else round(max_dev, 8),
                surface_mean_dev=None if mean_dev is None else round(mean_dev, 8))


results = {}
for name in PROBES:
    obj = bpy.data.objects[name]
    for m in list(obj.modifiers):
        if m.type in {"BEVEL", "WEIGHTED_NORMAL"}:
            obj.modifiers.remove(m)
    bpy.context.view_layer.update()
    vb = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", vb)
    vv = vb.reshape(-1, 3).astype(float)
    idx = rng.choice(len(vv), min(N_SAMPLE, len(vv)), replace=False)
    samples = vv[idx]
    base = mesh_stats(obj, bpy.context.evaluated_depsgraph_get(), samples=samples)
    print(f"BASE {name:<12} faces={base['faces']:>7} sharp30={base['sharp_gt30']:>6} "
          f"boundary={base['boundary_edges']:>5} vol={base['volume']:.6f}", flush=True)

    mod = obj.modifiers.new("DETAIL_Bevel", "BEVEL")
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(ANGLE_DEG)
    mod.segments = 2
    mod.affect = "EDGES"
    mod.offset_type = "OFFSET"
    mod.use_clamp_overlap = True
    mod.harden_normals = True

    rec = dict(base=base, widths={})
    for w in WIDTHS:
        mod.width = w
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        t = time.time()
        s = mesh_stats(obj, deps, samples=samples)
        s["sec"] = round(time.time() - t, 2)
        s["face_delta"] = s["faces"] - base["faces"]
        s["sharp30_removed"] = base["sharp_gt30"] - s["sharp_gt30"]
        rec["widths"][f"{w:.4f}"] = s
        print(f"  W={w:.4f} faces={s['faces']:>7} dFaces={s['face_delta']:>7} "
              f"sharp30={s['sharp_gt30']:>6} removed={s['sharp30_removed']:>6} "
              f"bound={s['boundary_edges']:>5} nonmani={s['nonmanifold_edges']:>5} "
              f"dVol={s['volume']-base['volume']:+.8f} maxdev={s['surface_max_dev']} "
              f"{s['sec']}s", flush=True)

    # clamp 开关对照：验证 clamp 在局部路线上是否仍有影响
    mod.width = 0.0010
    mod.use_clamp_overlap = False
    bpy.context.view_layer.update()
    rec["clamp_off"] = mesh_stats(obj, bpy.context.evaluated_depsgraph_get(), samples=samples)
    print(f"  CLAMP_OFF faces={rec['clamp_off']['faces']} "
          f"sharp30={rec['clamp_off']['sharp_gt30']} "
          f"boundary={rec['clamp_off']['boundary_edges']}", flush=True)
    obj.modifiers.remove(mod)
    bpy.context.view_layer.update()
    results[name] = rec

json.dump(dict(angle_deg=ANGLE_DEG, widths=WIDTHS, probes=PROBES,
               note="BEVEL 修改器未 apply；surface_dev 是基线表面采样点到评估网格的最近距离",
               results=results),
          open(os.path.join(HERE, "bevel_sweep_l14.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("WROTE bevel_sweep_l14.json", flush=True)
