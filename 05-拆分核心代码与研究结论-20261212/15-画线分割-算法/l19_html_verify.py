#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 画线器自检：不是「文件生成了」，而是把 HTML 内联几何逐字节解码复验。

核对：DATA 元信息、POS/ADJ/NRM/LAB/EMID 五组数组的 dtype/长度/值域，
POS 与 new_model_lod.npz 的 V[F] 一致性，面邻接索引合法性，
以及两份割线 JSON 的面索引是否都在 NF 内。
"""
import base64
import json
import os
import re

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(HERE, "seam_draw_new.html")
s = open(HTML, encoding="utf-8").read()


def extract_b64(pattern):
    m = re.search(pattern, s, re.S)
    assert m, "未找到：" + pattern
    return m.group(1)


def raw(s, dtype):
    return np.frombuffer(base64.b64decode(s), dtype=dtype)


# DATA 用 JSONDecoder 从起始位置解析，避免嵌套花括号截断
i = s.index("const DATA = ") + len("const DATA = ")
DATA, end = json.JSONDecoder().raw_decode(s[i:])
Q, NF, NE = DATA["Q"], DATA["nf"], DATA["ne"]

POS = raw(extract_b64(r'b64f32i16\("([A-Za-z0-9+/=]+)"\)'), np.int16)
EMID = raw(extract_b64(r'EMID = b64f32i16\("([A-Za-z0-9+/=]+)"\)'), np.int16)
ADJ = raw(extract_b64(r'ADJ = new Uint32Array\(dec\("([A-Za-z0-9+/=]+)"\)\.buffer\)'), np.uint32)
NRMQ = raw(extract_b64(r'NRMQ = new Int8Array\(dec\("([A-Za-z0-9+/=]+)"\)\.buffer\)'), np.int8)
LAB = raw(extract_b64(r'LAB = dec\("([A-Za-z0-9+/=]+)"\)'), np.uint8)

# 与源 npz 逐面比对（int16 量化误差 <= 0.01 mm）
z = np.load(os.path.join(HERE, "new_model_lod.npz"), allow_pickle=True)
V, F = z["verts"], z["faces"]
P = POS.reshape(-1, 3).astype(np.float64) / Q
ref = np.asarray(V)[np.asarray(F)].reshape(-1, 3)
pos_dev = float(np.abs(P - ref).max())

# 法线：每 3 个分量一组的模长应接近 127
nrm = NRMQ.reshape(-1, 3).astype(np.float64)
nrm_len = np.linalg.norm(nrm, axis=1)

seams = {}
for fn in ("demo_seam_new.json", "demo_seam_slanted.json"):
    d = json.load(open(os.path.join(HERE, fn), encoding="utf-8"))
    faces = d.get("loop_faces") or d["strokes"][0]["faces"]
    seams[fn] = dict(n_loop_faces=len(faces),
                     all_face_ids_valid=bool(max(faces) < NF and min(faces) >= 0),
                     nf_matches=bool(d.get("nf", NF) == NF),
                     mesh=d.get("mesh"))

checks = {
    "HTML 占位符全部替换": all(x not in s for x in
                          ("__DATA__", "__B64P__", "__B64ADJ__", "__B64NRM__",
                           "__B64EVMID__", "__B64LAB__")),
    "three.js 内联完整": "export {" in s and "REVISION" in s,
    "DATA nf/ne 与 npz 一致": bool(NF == len(F) and NE == len(ADJ) // 2),
    "POS 长度 = NF*9": bool(len(POS) == NF * 9),
    "POS 坐标还原误差 < 0.011 mm": bool(pos_dev < 0.011),
    "ADJ 长度 = NE*2 且索引合法": bool(len(ADJ) == NE * 2 and int(ADJ.max()) < NF
                                   and int(ADJ.min()) >= 0),
    "NRMQ 长度 = NF*9 且为单位法线": bool(len(NRMQ) == NF * 9
                                     and abs(float(nrm_len.mean()) - 127) < 1.5),
    "EMID 长度 = NE*3": bool(len(EMID) == NE * 3),
    "LAB 长度 = NF 且全 0（未伪装分件）": bool(len(LAB) == NF and int(LAB.max()) == 0),
    "HTML 溯源指向新模型": bool("new_model_lod.npz" in s
                          and "04-分件结构分析" not in s),
    "HUD 标出毫米口径与新面数": bool("89,954 面" in s and "101.18 mm" in s),
    "demo 割线面索引合法": all(v["all_face_ids_valid"] and v["nf_matches"]
                          for v in seams.values()),
    "切割非水平（tilt>5°）": bool(json.load(open(os.path.join(HERE,
        "demo_seam_slanted.json"), encoding="utf-8"))["plane_fit"]["tilt_deg"] > 5),
}

rep = dict(
    html=HTML, html_bytes=os.path.getsize(HTML),
    DATA=dict(Q=Q, nf=NF, ne=NE, bbox_min=DATA["bbox_min"],
              bbox_max=DATA["bbox_max"], names=DATA["names"],
              demo=dict(z0=DATA["demo"]["z0"],
                        n_slice_faces=DATA["demo"]["n_slice_faces"],
                        n_contour_faces=DATA["demo"]["n_contour_faces"],
                        n_user_faces=len(DATA["demo"]["user_faces"]))),
    arrays=dict(POS=dict(len=len(POS), dtype="int16", max_dev_mm=pos_dev,
                         coord_min=P.min(0).round(3).tolist(),
                         coord_max=P.max(0).round(3).tolist()),
                ADJ=dict(len=len(ADJ), dtype="uint32", max=int(ADJ.max())),
                NRMQ=dict(len=len(NRMQ), dtype="int8",
                          mean_len=float(nrm_len.mean())),
                EMID=dict(len=len(EMID), dtype="int16"),
                LAB=dict(len=len(LAB), dtype="uint8", unique=np.unique(LAB).tolist())),
    seams=seams, checks=checks, all_ok=all(checks.values()))
json.dump(rep, open(os.path.join(HERE, "l19_html_verify.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(rep, ensure_ascii=False, indent=2), flush=True)
