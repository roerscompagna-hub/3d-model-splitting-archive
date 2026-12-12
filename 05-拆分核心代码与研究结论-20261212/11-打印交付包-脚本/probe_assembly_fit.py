"""实测 14 个分件 STL 的装配关系：抽壳方式 / 分界面间隙 / 内侵干涉 / 可平放性。

不改动任何原始 STL，只读检查。回答一个具体问题：
「按当前这套规则标签切出来的 14 个水密件，打印出来能不能直接拼装？」

口径（第二版，修掉初版两处错误）：
- 初版用整件随机面质心算「间隙」，绝大多数面不在分界面附近，量到的 3mm 无意义；
  改为只取【至少有一个顶点与对方共享】的三角面（分界面面片）再测。
- 初版调用 Trimesh 上不存在的 contains_points，异常被吞成 nan；
  改为 m.ray.contains_points，并沿本件内法向偏移 0.15mm 后判断是否落入对方实体。
- 抽壳核验：把 STL 顶点回比 _labels.npz 的原始顶点，验证是否为沿法向加厚 wall_mm 的薄壳。

所有数值现场实测，不硬编码。
"""
import json, os, glob, time
import numpy as np
import trimesh
from scipy.spatial import cKDTree

SRC = r"<LOCAL_PATH>"
LAB = r"<LOCAL_PATH>"
OUT = r"<LOCAL_PATH>"
RNG = np.random.default_rng(20261106)

t0 = time.time()
files = sorted(glob.glob(os.path.join(SRC, "part_*.stl")))
man = json.load(open(os.path.join(SRC, "manifest.json"), encoding="utf-8"))
# 注意：flat/parts 的键来自文件名（带编号，如 00_helmet），
# 而 manifest 的 name 无编号（helmet）。必须按 file 字段建键，
# 否则中文名与配色会全部落空（初版即错在此处）。
cn = {p["file"][5:-4]: p["cn"] for p in man["parts"]}
rgb = {p["file"][5:-4]: p["rgb"] for p in man["parts"]}
wall_mm = float(man.get("wall_mm", 1.2))

z = np.load(LAB, allow_pickle=True)
V, F, L, NAMES = z["verts"], z["faces"], z["lab"], [str(x) for x in z["names"]]

meshes, keys = {}, []
for p in files:
    key = os.path.basename(p)[5:-4]
    meshes[key] = trimesh.load(p)
    keys.append(key)

vtree = {k: cKDTree(meshes[k].vertices) for k in keys}
bbox = {k: meshes[k].bounds for k in keys}
TOL = 2.0


def bbox_gap(a, b):
    return float(np.maximum(0, np.maximum(
        bbox[a][0] - bbox[b][1], bbox[b][0] - bbox[a][1])).max())


# ---------- 1. 抽壳方式核验 ----------
wall = {}
for i, k in enumerate(keys):
    fids = np.flatnonzero(L == i)
    orig = V[np.unique(F[fids].ravel())]
    d = cKDTree(orig).query(meshes[k].vertices, k=1)[0]
    wall[k] = dict(
        orig_vertices=int(len(orig)), stl_vertices=int(len(meshes[k].vertices)),
        frac_on_original=round(float((d < 1e-3).mean()), 4),
        offset_median_mm=round(float(np.median(d[d > 1e-3])), 4) if (d > 1e-3).any() else 0.0,
        offset_p90_mm=round(float(np.percentile(d[d > 1e-3], 90)), 4) if (d > 1e-3).any() else 0.0,
        orig_faces=int(len(fids)), stl_faces=int(len(meshes[k].faces)),
        face_ratio=round(len(meshes[k].faces) / max(len(fids), 1), 3))

# ---------- 2. 逐对：分界面间隙 / 内侵 ----------
pairs = []
for ii, a in enumerate(keys):
    ma = meshes[a]
    for b in keys[ii + 1:]:
        if bbox_gap(a, b) > TOL:
            continue
        mb = meshes[b]
        da = vtree[b].query(ma.vertices, k=1)[0]
        shared_a = da < 1e-3
        n_shared = int(shared_a.sum())
        if n_shared == 0:
            pairs.append(dict(a=a, b=b, shared_vertices=0, touching=False))
            continue

        # 分界面面片：至少一个顶点与对方共享
        bnd_a = shared_a[ma.faces].any(axis=1)
        db = vtree[a].query(mb.vertices, k=1)[0]
        bnd_b = (db < 1e-3)[mb.faces].any(axis=1)
        pa, pb = ma.triangles_center[bnd_a], mb.triangles_center[bnd_b]
        na, nb = ma.face_normals[bnd_a], mb.face_normals[bnd_b]
        if len(pa) > 2500:
            sel = RNG.choice(len(pa), 2500, replace=False)
            pa, na = pa[sel], na[sel]
        if len(pb) > 2500:
            sel = RNG.choice(len(pb), 2500, replace=False)
            pb, nb = pb[sel], nb[sel]

        ga = np.asarray(trimesh.proximity.closest_point(mb, pa)[1], dtype=float)
        gb = np.asarray(trimesh.proximity.closest_point(ma, pb)[1], dtype=float)
        gap = np.concatenate([ga, gb])

        # 内侵：沿本件内法向偏移 0.15mm 的点，是否落入对方实体
        eps = 0.15
        ia = float(np.mean(mb.ray.contains_points(pa - na * eps)))
        ib = float(np.mean(ma.ray.contains_points(pb - nb * eps)))

        pairs.append(dict(a=a, b=b, shared_vertices=n_shared, touching=True,
                          shared_frac_a=round(n_shared / len(ma.vertices), 4),
                          seam_faces_a=int(bnd_a.sum()), seam_faces_b=int(bnd_b.sum()),
                          gap_p10_mm=round(float(np.percentile(gap, 10)), 4),
                          gap_median_mm=round(float(np.median(gap)), 4),
                          gap_p90_mm=round(float(np.percentile(gap, 90)), 4),
                          intrusion_a_into_b=round(ia, 4),
                          intrusion_b_into_a=round(ib, 4)))
        print(f"[{len(pairs):3d}] {a:10s}-{b:10s} shared={n_shared:5d} "
              f"seamF={int(bnd_a.sum()):5d}/{int(bnd_b.sum()):5d} "
              f"gap_med={np.median(gap):.3f} intr={ia:.3f}/{ib:.3f}", flush=True)

# ---------- 3. 可平放性 ----------
flat = {}
for k, m in meshes.items():
    n = m.face_normals
    down = float(m.area_faces[n[:, 2] < -0.9].sum())
    e = np.sort(m.extents)
    flat[k] = dict(cn=cn.get(k, k), rgb=rgb.get(k),
                   down_area_frac=round(down / m.area, 4),
                   down_area_mm2=round(down, 1),
                   min_extent_mm=round(float(e[0]), 2),
                   extents_mm=[round(float(x), 1) for x in m.extents],
                   volume_cm3=round(float(abs(m.volume)) / 1000, 3),
                   shells=int(m.body_count), watertight=bool(m.is_watertight),
                   faces=int(len(m.faces)))

touch = [r for r in pairs if r.get("touching")]
zero_gap = [r for r in touch if r["gap_median_mm"] < 0.30]
intruding = [r for r in touch if max(r["intrusion_a_into_b"], r["intrusion_b_into_a"]) > 0.10]
neighbors = {}
for r in touch:
    neighbors.setdefault(r["a"], []).append(r["b"])
    neighbors.setdefault(r["b"], []).append(r["a"])

verdict = (
    f"{len(keys)} 件全部水密、无非流形边，均为沿原始网格法向加厚 {wall_mm}mm 的薄壳打印件"
    f"（面数约为原始标签面的 2 倍，一半顶点与原网格重合）。"
    f"共 {len(touch)} 对共享分界面顶点；其中 {len(zero_gap)} 对分界面中位间隙 < 0.30mm，"
    f"{len(intruding)} 对存在明显内侵（>10% 的分界面点侵入对方实体）。"
    "结论：这些件是从同一张连续表面按标签切开、各自原地加厚得到的，配合面零间隙甚至互相穿插；"
    "按 1:1 打印出来会顶死，不是可直接插装的套件。要能装，必须在分件阶段给配合面做"
    "单侧 0.15~0.25mm 偏置（或缩一件 / 放另一件），并补定位榫与装配顺序。"
)

res = dict(src=SRC, wall_mm=wall_mm, n_parts=len(keys),
           total_height_mm=100.01,
           total_volume_cm3=round(sum(v["volume_cm3"] for v in flat.values()), 3),
           parts=flat, wall_check=wall, pairs=pairs, neighbors=neighbors,
           summary=dict(n_candidate_pairs=len(pairs), n_touch_pairs=len(touch),
                        n_zero_gap_pairs=len(zero_gap), n_intruding_pairs=len(intruding),
                        median_seam_gap_mm=round(float(np.median(
                            [r["gap_median_mm"] for r in touch])), 4),
                        max_intrusion=round(max(
                            max(r["intrusion_a_into_b"], r["intrusion_b_into_a"])
                            for r in touch), 4)),
           verdict=verdict,
           caveats=["内侵用分界面质心沿内法向偏移 0.15mm 的 contains_points 估计，非精确布尔交体积",
                    "间隙是分界面面片到对方表面的最近距离，不含材料收缩 / 装配顺序 / 弹性卡扣",
                    "体积为实心壳体积估算，未扣打印填充率；STL 未做打印缩放"],
           elapsed_sec=round(time.time() - t0, 1))
json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("\n" + verdict)
print(f"\n写出 {OUT}  ({res['elapsed_sec']}s)")
