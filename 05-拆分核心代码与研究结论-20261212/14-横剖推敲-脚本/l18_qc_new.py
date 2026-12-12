"""L18 · 新 STL 入厂质检（真实实测，非口述）

输入：<LOCAL_PATH>).stl
对照：13 链条的 manifest.json（旧 87MB STL 的实测结果）
输出：l18_new_qc.json
"""
import json
import os
import time
import numpy as np
import trimesh

HERE = r"<LOCAL_PATH>"
OLD_DIR = r"<LOCAL_PATH>"
NEW = r"<LOCAL_PATH><WXID>\msg\file\2026-11\SB_wBdvJktSEH-aT6fYHD(1).stl"
OLD = r"<LOCAL_PATH><WXID>\msg\file\2026-11\68biUwAYt3dUaMQWz6HF4(1).stl"

t0 = time.time()
m = trimesh.load(NEW, file_type="stl", process=True)
print(f"LOAD {time.time()-t0:.1f}s faces={len(m.faces)} verts={len(m.vertices)}", flush=True)

bb = np.asarray(m.bounds)
ext = np.asarray(m.extents)
res = dict(
    source=NEW,
    file_bytes=os.path.getsize(NEW),
    faces=int(len(m.faces)),
    vertices=int(len(m.vertices)),
    bounds_min=bb[0].round(8).tolist(),
    bounds_max=bb[1].round(8).tolist(),
    extents=ext.round(8).tolist(),
    centroid=m.centroid.round(8).tolist() if hasattr(m, "centroid") else None,
    volume=float(m.volume),
    area=float(m.area),
    is_watertight=bool(m.is_watertight),
    is_winding_consistent=bool(m.is_winding_consistent),
    body_count=int(m.body_count),
    euler_number=int(m.euler_number),
)

# 边界边 / 非流形边 / 绕序（复用 13 链条 manifest 的口径）
try:
    from collections import Counter
    ec = Counter()
    for a, b, c in m.faces:
        for u, v in ((a, b), (b, c), (c, a)):
            ec[(min(u, v), max(u, v))] += 1
    cnt = np.fromiter(ec.values(), dtype=np.int64)
    res["unique_edges"] = int(cnt.size)
    res["boundary_edges"] = int((cnt == 1).sum())
    res["nonmanifold_edges"] = int((cnt > 2).sum())
    res["shared_edges"] = int((cnt == 2).sum())
except Exception as e:
    res["edge_error"] = repr(e)

# 面邻接连通块（与旧模型 split_and_rig.py 同口径）
t1 = time.time()
try:
    comps = m.split(only_watertight=False)
    comp_info = []
    for c in comps:
        cb = np.asarray(c.bounds)
        comp_info.append(dict(faces=int(len(c.faces)),
                              volume=float(c.volume),
                              extents=np.asarray(c.extents).round(8).tolist(),
                              centroid=np.asarray(c.centroid).round(8).tolist(),
                              bounds_min=cb[0].round(8).tolist(),
                              bounds_max=cb[1].round(8).tolist()))
    comp_info.sort(key=lambda x: -x["faces"])
    res["component_count"] = len(comp_info)
    res["components"] = comp_info
    print(f"SPLIT {time.time()-t1:.1f}s components={len(comp_info)}", flush=True)
except Exception as e:
    res["split_error"] = repr(e)
    print("SPLIT_ERR", repr(e), flush=True)

# 与旧模型实测对照
man = json.load(open(os.path.join(OLD_DIR, "manifest.json"), encoding="utf-8"))
old_ext = np.array([0.673710008, 0.60933905, 0.8877781])  # 占位，下面用 manifest 精算
lo = np.min(np.array([p["bbox_min"] for p in man["parts"]]), axis=0)
hi = np.max(np.array([p["bbox_max"] for p in man["parts"]]), axis=0)
old_ext = hi - lo
res["old"] = dict(
    source=man["source_stl"], file_bytes=os.path.getsize(OLD),
    faces=man["topology"]["faces"], vertices=man["topology"]["vertices"],
    part_count=man["part_count"], volume=man["total_volume"],
    bounds_min=lo.round(8).tolist(), bounds_max=hi.round(8).tolist(),
    extents=old_ext.round(8).tolist(),
    boundary_edges=man["topology"]["boundary_edges"],
    nonmanifold_edges=man["topology"]["nonmanifold_edges"],
)
res["compare"] = dict(
    bytes_ratio=round(res["file_bytes"] / res["old"]["file_bytes"], 6),
    faces_ratio=round(res["faces"] / res["old"]["faces"], 6),
    volume_ratio=round(res["volume"] / res["old"]["volume"], 6),
    extents_ratio=dict(zip("xyz", (ext / old_ext).round(6).tolist())),
    bounds_min_delta=(bb[0] - lo).round(6).tolist(),
    bounds_max_delta=(bb[1] - hi).round(6).tolist(),
    same_bbox_extents_within_1pct=bool(np.all(np.abs(ext / old_ext - 1.0) < 0.01)),
)
res["elapsed_sec"] = round(time.time() - t0, 2)
json.dump(res, open(os.path.join(HERE, "l18_new_qc.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("DONE", json.dumps({k: res.get(k) for k in
      ("faces", "vertices", "volume", "is_watertight", "component_count",
       "boundary_edges", "nonmanifold_edges", "elapsed_sec")}, ensure_ascii=False), flush=True)
print("COMPARE", json.dumps(res["compare"], ensure_ascii=False), flush=True)
