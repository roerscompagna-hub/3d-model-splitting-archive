# -*- coding: utf-8 -*-
"""把「一个 STL 里塞了多个互不连通零件」的模型，真正拆成独立零件并绑上骨架。

口径（与前一版 L9 人工画线互补，不评判设计意图）：
  1. 拆分 = 面邻接 connected_components，等价于 Blender 的 P -> 按松散块分离。
     不做任何切缝、不删面、不改拓扑；源模型本来就是分开的。
  2. 绑骨 = 刚性蒙皮（rigid skinning）：每个顶点 100% 绑定自己所属零件的骨骼。
     骨架父子关系由「零件间最近表面距离」的最小生成树推断，root 取树中度数最大者
     （并列时取体积最大）。这是几何推断，不是语义骨骼命名，也不含软蒙皮/热扩散权重。
  3. STL 格式不含单位、法线之外的任何属性，更不含骨骼权重；
     因此输出一个带 skins / JOINTS_0 / WEIGHTS_0 的 glTF 2.0 GLB，
     可直接导入 Blender / Unity / three.js。

产物：
  parts/part_00.stl ... part_22.stl
  parts_rigged.glb         完整刚性蒙皮（23 joints，可直接摆姿势）
  parts_preview.glb        降采样分色预览
  _preview.npz             查看器内联数据（与 preview GLB 同源）
  manifest.json            逐件量测 + 骨架树 + 颜色
  verify_report.json       逐件读回校验

用法：python split_and_rig.py [--stl <path>] [--outdir <path>]
"""
import argparse
import json
import os
import struct
import time

import numpy as np
from scipy import sparse
from scipy.sparse.csgraph import connected_components, minimum_spanning_tree
from scipy.spatial import cKDTree

SRC = r"<LOCAL_PATH>\微信\xwechat_files\<WXID>\msg\file\2026-11\68biUwAYt3dUaMQWz6HF4(1).stl"
OUT = r"<LOCAL_PATH>\13-绑骨拆分-23件刚性蒙皮"
PREVIEW_FACES_PER_PART = 15000
PREVIEW_WINDOWS = 40


def read_binary_stl(path):
    d = open(path, "rb").read()
    n = struct.unpack("<I", d[80:84])[0]
    assert 84 + 50 * n == len(d), "binary STL size mismatch"
    a = np.frombuffer(d, dtype=np.uint8, count=n * 50, offset=84).reshape(n, 50)
    tris = a[:, 12:48].copy().view("<f4").reshape(n, 3, 3).astype(np.float32)
    return tris, n


def topology(tris, verbose=True):
    V, inv = np.unique(tris.reshape(-1, 3), axis=0, return_inverse=True)
    F = inv.reshape(-1, 3).astype(np.int32)
    NV, NF = len(V), len(F)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], axis=0)
    es = np.sort(e, axis=1)
    code = es[:, 0].astype(np.int64) * NV + es[:, 1].astype(np.int64)
    fid = np.tile(np.arange(NF, dtype=np.int32), 3)
    o = np.argsort(code, kind="stable")
    cs, fs = code[o], fid[o]
    _, start, cnt = np.unique(cs, return_index=True, return_counts=True)
    n_boundary = int((cnt == 1).sum())
    n_nonmanifold = int((cnt > 2).sum())
    m2 = cnt == 2
    f0, f1 = fs[start[m2]], fs[start[m2] + 1]
    A = sparse.coo_matrix((np.ones(len(f0), np.uint8), (f0, f1)), shape=(NF, NF)).tocsr()
    A = A + A.T
    nc, lab = connected_components(A, directed=False)
    # 绕序一致：共享边两端方向必须相反
    a0, b0 = e[o][start[m2], 0], e[o][start[m2], 1]
    a1, b1 = e[o][start[m2] + 1, 0], e[o][start[m2] + 1, 1]
    n_same = int(((a0 == a1) & (b0 == b1)).sum())
    if verbose:
        print("  verts=%d faces=%d  boundary=%d nonmanifold=%d  same-dir shared edges=%d  parts=%d"
              % (NV, NF, n_boundary, n_nonmanifold, n_same, nc))
    return V, F, lab, nc, dict(boundary_edges=n_boundary, nonmanifold_edges=n_nonmanifold,
                               shared_edges=int(m2.sum()), same_direction_edges=n_same,
                               winding_consistent=(n_same == 0), vertices=NV, faces=NF)


def part_metrics(V, F, lab, nc):
    P0, P1, P2 = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    vol6 = np.einsum("ij,ij->i", P0, np.cross(P1, P2))
    area = 0.5 * np.linalg.norm(np.cross(P1 - P0, P2 - P0), axis=1)
    cen = (P0 + P1 + P2) / 3.0
    rows = []
    for k in range(nc):
        m = lab == k
        pts = V[F[m].reshape(-1)]
        rows.append(dict(id=k, faces=int(m.sum()),
                         volume=float(vol6[m].sum() / 6.0), area=float(area[m].sum()),
                         centroid=(cen[m] * area[m, None]).sum(0) / area[m].sum(),
                         bbox_min=pts.min(0).copy(), bbox_max=pts.max(0).copy()))
    rows.sort(key=lambda r: -r["faces"])
    for i, r in enumerate(rows):
        r["rank"] = i
    return rows, float(vol6.sum() / 6.0)


def distance_matrix(V, F, lab, nc, seed=0):
    rng = np.random.default_rng(seed)
    pts, trees = [], []
    for k in range(nc):
        vs = V[F[lab == k].reshape(-1)]
        if len(vs) > 4000:
            vs = vs[rng.choice(len(vs), 4000, replace=False)]
        pts.append(vs)
        trees.append(cKDTree(vs))
    D = np.zeros((nc, nc), np.float64)
    for i in range(nc):
        for j in range(i + 1, nc):
            d, _ = trees[j].query(pts[i], k=1)
            D[i, j] = D[j, i] = float(d.min())
    return D


def build_tree(D, rows):
    """最近表面距离 MST -> 骨架父子关系。root = 无向度数最大，并列取体积最大。"""
    M = minimum_spanning_tree(sparse.csr_matrix(D)).toarray()
    M = M + M.T
    deg = (M > 0).sum(1)
    root = int(sorted(range(len(rows)), key=lambda k: (-deg[k], -rows[k]["volume"]))[0])
    parent = {root: None}
    children = {root: []}
    stack = [root]
    while stack:
        u = stack.pop()
        for v in np.flatnonzero(M[u] > 0):
            v = int(v)
            if v in parent:
                continue
            parent[v] = u
            children[v] = []
            children[u].append(v)
            stack.append(v)
    for c in children.values():
        c.sort()
    return root, parent, children, float(M.sum() / 2.0), deg


def palette(n, seed=3):
    rng = np.random.default_rng(seed)
    h = (np.arange(n) * 0.61803398875 + rng.random()) % 1.0
    out = []
    for hi in h:
        # 保持中高饱和、中亮度，浅色主题下可辨
        import colorsys
        r, g, b = colorsys.hls_to_rgb(hi, 0.60, 0.55)
        out.append([int(255 * r), int(255 * g), int(255 * b)])
    return np.array(out, np.uint8)


def write_stl(path, tris):
    n = len(tris)
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    ln[ln == 0] = 1.0
    nrm = (nrm / ln[:, None]).astype("<f4")
    rec = np.zeros(n, dtype=[("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = nrm, tris.astype("<f4")
    hdr = bytearray(b"rigged-part-split  rigid skinning  units=unknown".ljust(80, b"\0"))
    with open(path, "wb") as f:
        f.write(hdr)
        f.write(struct.pack("<I", n))
        f.write(rec.tobytes())
    return os.path.getsize(path)


class GLB:
    def __init__(self):
        self.blob = bytearray()
        self.g = dict(asset=dict(version="2.0", generator="split_and_rig.py"), scene=0,
                      scenes=[dict(nodes=[])], nodes=[], meshes=[], materials=[],
                      skins=[], accessors=[], bufferViews=[], buffers=[dict()])
        self.raw = []

    def add(self, arr, comp, typ, target=None, normalized=None, bounds=False):
        arr = np.ascontiguousarray(arr)
        pad = (4 - len(self.blob) % 4) % 4
        self.blob.extend(b"\0" * pad)
        vi = len(self.g["bufferViews"])
        bv = dict(buffer=0, byteOffset=len(self.blob), byteLength=arr.nbytes)
        if target is not None:
            bv["target"] = target
        self.g["bufferViews"].append(bv)
        self.blob.extend(arr.tobytes())
        ai = len(self.g["accessors"])
        acc = dict(bufferView=vi, componentType=comp, count=int(arr.shape[0]), type=typ)
        if normalized is not None:
            acc["normalized"] = normalized
        if bounds:
            acc["min"] = arr.min(0).astype(float).tolist()
            acc["max"] = arr.max(0).astype(float).tolist()
        self.g["accessors"].append(acc)
        return ai

    def save(self, path):
        pad = (4 - len(self.blob) % 4) % 4
        self.blob.extend(b"\0" * pad)
        self.g["buffers"][0]["byteLength"] = len(self.blob)
        js = json.dumps(self.g, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        js += b" " * ((4 - len(js) % 4) % 4)
        bn = bytes(self.blob)
        bn += b"\0" * ((4 - len(bn) % 4) % 4)
        total = 12 + 8 + len(js) + 8 + len(bn)
        out = struct.pack("<III", 0x46546C67, 2, total)
        out += struct.pack("<II", len(js), 0x4E4F534A) + js
        out += struct.pack("<II", len(bn), 0x004E4942) + bn
        open(path, "wb").write(out)
        return total


def smooth_normals(V, F):
    P0, P1, P2 = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(P1 - P0, P2 - P0).astype(np.float32)
    vn = np.zeros((len(V), 3), np.float32)
    for c in range(3):
        np.add.at(vn, F[:, c], fn)
    ln = np.linalg.norm(vn, axis=1)
    ln[ln == 0] = 1.0
    return (vn / ln[:, None]).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stl", default=SRC)
    ap.add_argument("--outdir", default=OUT)
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    pdir = os.path.join(args.outdir, "parts")
    os.makedirs(pdir, exist_ok=True)
    t0 = time.time()

    print("[1/7] 读 STL ...")
    tris, NF = read_binary_stl(args.stl)
    print("  triangles=%d  bbox size=%s" % (NF, (tris.reshape(-1, 3).max(0) - tris.reshape(-1, 3).min(0)).round(4)))

    print("[2/7] 拓扑体检 ...")
    V, F, lab, nc, topo = topology(tris)
    assert topo["boundary_edges"] == 0 and topo["nonmanifold_edges"] == 0 and topo["winding_consistent"], \
        "源模型不是干净的封闭分件，需先修复再绑骨"
    rows, vol_all = part_metrics(V, F, lab, nc)
    colors = palette(nc)
    part_of_vertex = np.full(len(V), -1, np.int32)
    used = np.concatenate([F[:, 0], F[:, 1], F[:, 2]])
    owner = np.concatenate([lab, lab, lab])
    part_of_vertex[used] = owner
    assert (part_of_vertex >= 0).all(), "存在孤立顶点"
    id2rank = {r["id"]: r["rank"] for r in rows}
    rank_v = np.array([id2rank[i] for i in range(nc)], np.uint8)[part_of_vertex]
    del tris

    print("[3/7] 零件间最近表面距离 + 骨架 MST ...")
    D = distance_matrix(V, F, lab, nc)
    id_of_rank = [r["id"] for r in rows]
    Dr = D[np.ix_(id_of_rank, id_of_rank)]          # 统一到 rank 索引，避免串号
    root, parent, children, mst_len, deg = build_tree(Dr, rows)
    print("  root=rank %d (degree %d)  MST length=%.5f  connected nodes=%d"
          % (root, deg[root], mst_len, len(parent)))

    print("[4/7] 导出 %d 个独立 STL ..." % nc)
    stl_files = []
    for r in rows:
        m = lab == r["id"]
        fn = "part_%02d.stl" % r["rank"]
        fp = os.path.join(pdir, fn)
        sz = write_stl(fp, V[F[m]])
        stl_files.append(dict(file="parts/" + fn, bytes=sz, faces=r["faces"]))
    print("  total %.1f MB" % (sum(x["bytes"] for x in stl_files) / 1e6))

    print("[5/7] 生成刚性蒙皮 GLB ...")
    b = GLB()
    a_pos = b.add(V.astype(np.float32), 5126, "VEC3", 34962, bounds=True)
    a_nrm = b.add(smooth_normals(V, F), 5126, "VEC3", 34962)
    col = np.concatenate([colors[rank_v].reshape(-1, 3), np.full((len(V), 1), 255, np.uint8)], axis=1)
    a_col = b.add(col, 5121, "VEC4", 34962, normalized=True)
    joints = np.zeros((len(V), 4), np.uint8)
    joints[:, 0] = rank_v
    a_jnt = b.add(joints, 5121, "VEC4", 34962)
    weights = np.zeros((len(V), 4), np.uint8)
    weights[:, 0] = 255
    a_wgt = b.add(weights, 5121, "VEC4", 34962, normalized=True)
    a_idx = b.add(F.reshape(-1).astype(np.uint32), 5125, "SCALAR", 34963)
    ibm = np.zeros((nc, 4, 4), np.float32)
    for i in range(nc):
        ibm[i] = np.eye(4, dtype=np.float32)
        # glTF MAT4 按列主序读取 16 个 float：平移在展平索引 12/13/14，
        # 即 numpy 行主序数组的 [3, 0:3]，不是 [0:3, 3]。
        ibm[i, 3, :3] = -np.asarray(rows[i]["centroid"], np.float32)
    a_ibm = b.add(ibm.reshape(-1, 16), 5126, "MAT4")
    b.g["materials"].append(dict(name="vertexColor", doubleSided=True,
                                 pbrMetallicRoughness=dict(baseColorFactor=[1, 1, 1, 1],
                                                           metallicFactor=0.0, roughnessFactor=0.85)))
    b.g["meshes"].append(dict(name="RiggedParts", primitives=[dict(
        attributes=dict(POSITION=a_pos, NORMAL=a_nrm, COLOR_0=a_col,
                        JOINTS_0=a_jnt, WEIGHTS_0=a_wgt), indices=a_idx, material=0)]))
    b.g["nodes"].append(dict(name="RiggedParts", mesh=0, skin=0))
    for r in rows:
        k = r["rank"]
        p = parent.get(k)
        if p is None:
            tr = np.asarray(r["centroid"], float)
        else:
            tr = np.asarray(r["centroid"], float) - np.asarray(rows[p]["centroid"], float)
        b.g["nodes"].append(dict(name="J_%02d" % k, translation=[float(x) for x in tr],
                                 children=[1 + c for c in children.get(k, [])]))
    joint_nodes = [1 + k for k in range(nc)]
    b.g["skins"].append(dict(name="RigidPartRig", joints=joint_nodes,
                             inverseBindMatrices=a_ibm, skeleton=1 + root))
    b.g["scenes"][0]["nodes"] = [0, 1 + root]
    rig_size = b.save(os.path.join(args.outdir, "parts_rigged.glb"))
    print("  parts_rigged.glb  %.1f MB  joints=%d" % (rig_size / 1e6, nc))

    print("[6/7] 降采样分色预览 ...")
    # 关键：STL 面顺序空间连续（相邻面重心距离中位 0.0014，随机两面 0.291）。
    # 因此按「连续窗口」抽样，得到的是有形状的连续曲面片，而不是随机散点三角形。
    pv, pf, pc, fp = [], [], [], []
    voff = 0
    for k in range(nc):
        allf = np.flatnonzero(lab == id_of_rank[k])
        budget = min(len(allf), PREVIEW_FACES_PER_PART)
        nwin = min(PREVIEW_WINDOWS, budget)
        w = max(1, budget // nwin)
        starts = np.linspace(0, max(0, len(allf) - w), nwin).astype(int)
        idx = np.unique(np.concatenate([allf[s:s + w] for s in starts]))
        fk = F[idx]
        uv, inv = np.unique(fk.reshape(-1), return_inverse=True)
        pv.append(V[uv].astype(np.float32))
        pf.append((inv.reshape(-1, 3) + voff).astype(np.uint32))
        pc.append(np.tile(colors[k], (len(uv), 1)))
        fp.append(np.full(len(idx), k, np.uint8))
        voff += len(uv)
    PV, PF, PC, FP = np.concatenate(pv), np.concatenate(pf), np.concatenate(pc), np.concatenate(fp)
    mst_edges = np.array([[u, v] for u in children for v in children[u]], np.int32)
    np.savez_compressed(os.path.join(args.outdir, "_preview.npz"),
                        pos=PV, idx=PF.reshape(-1), col=PC, face_part=FP,
                        centroids=np.array([r["centroid"] for r in rows], np.float32),
                        colors=colors, mst_edges=mst_edges, root=np.array([root], np.int32))
    p = GLB()
    pp = p.add(PV, 5126, "VEC3", 34962, bounds=True)
    pn = p.add(smooth_normals(PV, PF), 5126, "VEC3", 34962)
    pc4 = np.concatenate([PC, np.full((len(PC), 1), 255, np.uint8)], axis=1)
    pcol = p.add(pc4, 5121, "VEC4", 34962, normalized=True)
    pidx = p.add(PF.reshape(-1).astype(np.uint32), 5125, "SCALAR", 34963)
    p.g["materials"].append(dict(name="vertexColor", doubleSided=True,
                                 pbrMetallicRoughness=dict(baseColorFactor=[1, 1, 1, 1],
                                                           metallicFactor=0.0, roughnessFactor=0.85)))
    p.g["meshes"].append(dict(primitives=[dict(attributes=dict(POSITION=pp, NORMAL=pn, COLOR_0=pcol),
                                               indices=pidx, material=0)]))
    p.g["nodes"].append(dict(mesh=0))
    p.g["scenes"][0]["nodes"] = [0]
    pv_size = p.save(os.path.join(args.outdir, "parts_preview.glb"))
    print("  preview: %d faces, %.1f MB" % (len(PF), pv_size / 1e6))

    print("[7/7] 清单 + 逐件读回校验 ...")
    parts = []
    for r, sf in zip(rows, stl_files):
        parts.append(dict(rank=r["rank"], name="part_%02d" % r["rank"], file=sf["file"],
                          component_id=r["id"], faces=r["faces"], file_bytes=sf["bytes"],
                          volume=r["volume"], area=r["area"],
                          centroid=[float(x) for x in r["centroid"]],
                          bbox_min=[float(x) for x in r["bbox_min"]],
                          bbox_max=[float(x) for x in r["bbox_max"]],
                          size=[float(x) for x in r["bbox_max"] - r["bbox_min"]],
                          bone="J_%02d" % r["rank"], rgb=[int(x) for x in colors[r["rank"]]]))
    bones = []
    for r in rows:
        k = r["rank"]
        p = parent.get(k)
        bones.append(dict(name="J_%02d" % k, part="part_%02d" % k,
                          parent=("J_%02d" % p) if p is not None else None,
                          children=["J_%02d" % c for c in children.get(k, [])],
                          centroid=[float(x) for x in r["centroid"]],
                          degree=int(deg[k])))
    man = dict(
        source_stl=args.stl,
        units="unknown - STL carries no unit metadata; all numbers are raw file coordinates",
        method=dict(split="face-adjacency connected_components (Blender: P -> separate by loose parts)",
                    rig="rigid skinning, 100% weight to the owning part's joint",
                    hierarchy="minimum spanning tree over inter-part nearest-surface distance",
                    root_rule="max MST degree, tie-break by max volume"),
        topology=topo, total_volume=vol_all, part_count=nc,
        root_bone="J_%02d" % root, mst_total_length=mst_len,
        pair_distance_min=float(D[D > 0].min()) if (D > 0).any() else None,
        pair_distance_max=float(D.max()),
        nearest_neighbour_gap_median=float(np.median(np.min(np.where(np.eye(nc, dtype=bool), np.inf, D), axis=1))),
        nearest_neighbour_gap_max=float(np.max(np.min(np.where(np.eye(nc, dtype=bool), np.inf, D), axis=1))),
        parts=parts, bones=bones,
        outputs=dict(rigged_glb="parts_rigged.glb", preview_glb="parts_preview.glb"),
    )
    json.dump(man, open(os.path.join(args.outdir, "manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    verify = []
    for r, sf in zip(rows, stl_files):
        fp = os.path.join(args.outdir, sf["file"])
        t, n = read_binary_stl(fp)
        v2, f2, l2, c2, tp2 = topology(t, verbose=False)
        P0, P1, P2 = v2[f2[:, 0]], v2[f2[:, 1]], v2[f2[:, 2]]
        vol = float(np.einsum("ij,ij->i", P0, np.cross(P1, P2)).sum() / 6.0)
        verify.append(dict(file=sf["file"], faces=n, components=c2,
                           boundary=tp2["boundary_edges"], nonmanifold=tp2["nonmanifold_edges"],
                           winding_consistent=tp2["winding_consistent"], volume=vol,
                           volume_delta=vol - r["volume"],
                           ok=(n == r["faces"] and c2 == 1 and tp2["boundary_edges"] == 0
                               and tp2["nonmanifold_edges"] == 0 and tp2["winding_consistent"]
                               and abs(vol - r["volume"]) < 1e-6)))
    rep = dict(all_ok=all(v["ok"] for v in verify), checked=len(verify),
               total_faces_exported=sum(v["faces"] for v in verify),
               source_faces=NF, parts=verify)
    json.dump(rep, open(os.path.join(args.outdir, "verify_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("  verify all_ok=%s  exported faces=%d / source %d" %
          (rep["all_ok"], rep["total_faces_exported"], NF))
    print("done in %.1fs" % (time.time() - t0))


def rank_of_vertex_name(r):
    return "part_%02d" % r["rank"]


if __name__ == "__main__":
    main()
