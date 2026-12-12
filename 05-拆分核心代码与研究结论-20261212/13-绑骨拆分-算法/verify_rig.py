# -*- coding: utf-8 -*-
"""独立校验 parts_rigged.glb 是否是一个真正可用（bind pose 不变形）的刚性蒙皮。

不复用生成脚本的任何中间变量，直接从 GLB 字节流重新解析，检查：
  1. glTF 结构：skins / joints / JOINTS_0 / WEIGHTS_0 / inverseBindMatrices 齐备
  2. IBM 平移与骨架节点全局变换互为逆（列主序陷阱）
  3. 每个三角形的三个顶点绑定到同一根骨（刚性蒙皮的必要条件）
  4. bind pose：sum_i w_i * (G_i * IBM_i) * v == v
"""
import json
import os
import struct

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CTYPE = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
NORM = {5121: 255.0, 5123: 65535.0, 5122: 32767.0, 5120: 127.0}


def parse_glb(path):
    d = open(path, "rb").read()
    assert d[:4] == b"glTF"
    total = struct.unpack("<I", d[8:12])[0]
    off, chunks = 12, {}
    while off + 8 <= min(len(d), total):
        ln, ty = struct.unpack("<II", d[off:off + 8])
        off += 8
        chunks[ty] = d[off:off + ln]
        off += ln
    j = json.loads(chunks[0x4E4F534A].decode("utf-8").rstrip(" \x00"))
    return j, chunks[0x004E4942]


def acc(j, buf, ai):
    a = j["accessors"][ai]
    bv = j["bufferViews"][a["bufferView"]]
    off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    k = NCOMP[a["type"]]
    x = np.frombuffer(buf, dtype=CTYPE[a["componentType"]],
                      count=a["count"] * k, offset=off).reshape(a["count"], k)
    if a.get("normalized"):
        x = x.astype(np.float64) / NORM[a["componentType"]]
    return x


def main():
    g, buf = parse_glb(os.path.join(HERE, "parts_rigged.glb"))
    man = json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))
    prim = g["meshes"][0]["primitives"][0]
    at = prim["attributes"]
    skin = g["skins"][0]
    print("glTF keys:", sorted(k for k in g if k in
          ("skins", "animations", "nodes", "meshes", "materials", "accessors", "bufferViews")))
    print("skin joints=%d  skeleton node=%d  primitive attrs=%s"
          % (len(skin["joints"]), skin.get("skeleton", -1), sorted(at)))

    P = acc(g, buf, at["POSITION"])
    J = acc(g, buf, at["JOINTS_0"])
    W = acc(g, buf, at["WEIGHTS_0"])
    C = acc(g, buf, at["COLOR_0"])
    I = acc(g, buf, prim["indices"]).reshape(-1)
    IBM = acc(g, buf, skin["inverseBindMatrices"])
    print("POSITION %s  JOINTS_0 %s  WEIGHTS_0 %s  COLOR_0 %s  indices %s  IBM %s"
          % (P.shape, J.shape, W.shape, C.shape, I.shape, IBM.shape))
    assert len(P) == len(J) == len(W) == len(C)
    assert J.shape[1] == 4 and W.shape[1] == 4 and IBM.shape[1] == 16
    assert g["accessors"][at["WEIGHTS_0"]].get("normalized") is True
    assert not g["accessors"][at["JOINTS_0"]].get("normalized", False)
    assert J.min() >= 0 and J.max() < len(skin["joints"]), "joint index out of range"
    print("weight sum over 4 slots: min=%.6f max=%.6f" % (W.sum(1).min(), W.sum(1).max()))
    assert np.allclose(W.sum(1), 1.0), "weights must sum to 1"

    # 骨架节点全局平移（沿 children 反推父链累加）
    parent = {}
    for ni, node in enumerate(g["nodes"]):
        for c in node.get("children", []):
            parent[c] = ni
    glob = {}
    for ni in skin["joints"]:
        tr = np.zeros(3)
        cur, guard = ni, 0
        while cur in parent and guard < 100:
            tr += np.asarray(g["nodes"][cur].get("translation", [0, 0, 0]), float)
            cur = parent[cur]
            guard += 1
        if cur == ni or cur in g["scenes"][0]["nodes"]:
            tr += np.asarray(g["nodes"][cur].get("translation", [0, 0, 0]), float)
        glob[ni] = tr
    # IBM 的平移在展平 12/13/14
    ibm_t = IBM[:, 12:15]
    err = max(float(np.max(np.abs(ibm_t[ni - 1] + glob[ni]))) for ni in skin["joints"])
    print("IBM translation + joint global translation, max abs error = %.3e" % err)
    assert err < 1e-6, "inverseBindMatrices 不是 joint 全局变换的逆（bind pose 会变形）"

    # 刚性必要条件：每个三角形三个顶点同一根骨
    tj = J[I.reshape(-1, 3).astype(np.int64), 0]
    n_mixed = int(((tj[:, 0] != tj[:, 1]) | (tj[:, 1] != tj[:, 2])).sum())
    print("triangles with mixed bone assignment: %d / %d" % (n_mixed, len(tj)))
    assert n_mixed == 0

    # bind pose：glTF 的 MAT4 按列主序存 16 个 float，
    # numpy 直接 reshape(4,4) 得到的是它的转置，必须 .T 才是运算用矩阵。
    M = []
    for rank, node in enumerate(skin["joints"]):
        ib = IBM[rank].reshape(4, 4).astype(np.float64).T
        gm = np.eye(4)
        gm[:3, 3] = glob[node]
        M.append(gm @ ib)
    M = np.stack(M)
    dev = float(np.max(np.abs(M - np.eye(4))))
    print("max |G*IBM - I| over all %d joints: %.3e" % (len(M), dev))
    assert dev < 1e-6, "bind pose 矩阵不是单位阵，导入即变形"

    rng = np.random.default_rng(0)
    sample = rng.choice(len(P), 3000, replace=False)
    vv = P[sample].astype(np.float64)
    max_move = 0.0
    for k, s in enumerate(sample):
        j = int(J[s, 0])
        w = float(W[s, 0])
        q = w * (M[j, :3, :3] @ vv[k] + M[j, :3, 3])
        max_move = max(max_move, float(np.max(np.abs(q - vv[k]))))
    print("bind pose 顶点位移 max over 3000 verts: %.3e" % max_move)
    assert max_move < 1e-6, "绑定姿态下顶点被移动了"

    # 与 manifest 交叉核对：骨骼节点名、件数、面数
    assert len(skin["joints"]) == man["part_count"] == 23
    assert sum(p["faces"] for p in man["parts"]) == len(I) // 3
    names = [g["nodes"][n]["name"] for n in skin["joints"]]
    assert names == ["J_%02d" % k for k in range(23)], names[:5]
    print("manifest cross-check OK: 23 bones, %d faces, names J_00..J_22" % (len(I) // 3))

    # preview GLB 也解析一次
    g2, b2 = parse_glb(os.path.join(HERE, "parts_preview.glb"))
    p2 = g2["meshes"][0]["primitives"][0]
    print("preview GLB: attrs=%s  faces=%d" %
          (sorted(p2["attributes"]), g2["accessors"][p2["indices"]]["count"] // 3))
    print("\nALL CHECKS PASSED")


if __name__ == "__main__":
    main()
