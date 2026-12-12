#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 一键流水线：画线器导出的割线 JSON -> 后台真切割 -> 独立复验。

不信任 JSON 里自带的 plane_fit：从割线点重新做 PCA 最小二乘拟合。
只有「已闭合 + 足量点 + 共面(RMS<0.5mm) + 面索引合法」才允许进入布尔切割；
否则明确拒收并写明原因（非共面割线需要曲面切割，本版不支持）。

用法：
  python l19_pipeline.py                      # 默认跑闭环斜割线，端到端
  python l19_pipeline.py --seam <json> --tag <名>   # 跑任意一份导出
"""
import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = r"<LOCAL_PATH>\Edge Download\blender.exe"
LOD_NF = 89954
COPLANAR_RMS_MM = 0.5   # 相对模型高 101.18 mm 约 0.5%，超过则说明割线明显不在平面上
MIN_LOOP_POINTS = 12


def fit_plane(pts):
    cent = pts.mean(0)
    _, _, vh = np.linalg.svd(pts - cent, full_matrices=False)
    n = vh[-1]
    if n[2] < 0:
        n = -n
    resid = (pts - cent) @ n
    return dict(n=[float(x) for x in n], c=[float(x) for x in cent],
                rms_mm=float(np.sqrt((resid ** 2).mean())),
                max_dev_mm=float(np.abs(resid).max()),
                tilt_deg=float(np.degrees(np.arccos(float(np.clip(n[2], -1, 1))))))


def validate(path):
    d = json.load(open(path, encoding="utf-8"))
    errs = []
    nf = d.get("nf")
    if nf != LOD_NF:
        errs.append(f"nf={nf} 与当前 LOD {LOD_NF} 不符")
    faces = d.get("loop_faces") or (d.get("strokes") or [{}])[0].get("faces") or []
    if not faces:
        errs.append("没有 loop_faces")
    elif max(faces) >= LOD_NF or min(faces) < 0:
        errs.append("loop_faces 含越界面索引")
    if not d.get("closed"):
        errs.append("割线未闭合（closed=false），后台无法定义切割体内外")
    # 前端 v2 把点放在 segments[].pts，后台示例放在 loop_points；两种都认
    pts = d.get("loop_points") or (d.get("strokes") or [{}])[0].get("pts") or []
    src_field = "loop_points/strokes"
    if not pts:
        seg_pts = [p for sg in (d.get("segments") or []) for p in (sg.get("pts") or [])]
        if seg_pts:
            pts, src_field = seg_pts, "segments[].pts"
    if not pts:
        anc = [x.get("point") for x in (d.get("anchors") or []) if x.get("point")]
        if anc:
            pts, src_field = anc, "anchors[].point"
    P = np.asarray(pts, dtype=np.float64)
    if len(P) < MIN_LOOP_POINTS:
        errs.append(f"闭环点仅 {len(P)} 个，少于 {MIN_LOOP_POINTS}")
    fit = fit_plane(P) if len(P) >= 3 else None
    if fit and fit["rms_mm"] >= COPLANAR_RMS_MM:
        errs.append(f"割线非共面 RMS={fit['rms_mm']:.3f}mm >= {COPLANAR_RMS_MM}mm，"
                    "平面布尔不适用，需曲面切割")
    return d, dict(ok=not errs, errors=errs, n_points=len(P), n_faces=len(faces),
                   points_field=src_field, refit_plane=fit,
                   declared_plane=d.get("plane_fit"))


def run(cmd, tag, env=None):
    t = time.time()
    e = dict(os.environ)
    if env:
        e.update(env)
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=e, timeout=900)
    ok = r.returncode == 0
    return dict(tag=tag, cmd=cmd, returncode=r.returncode, ok=ok,
                elapsed_s=round(time.time() - t, 2),
                stdout_tail=(r.stdout or "")[-1200:],
                stderr_tail=(r.stderr or "")[-600:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seam", default=os.path.join(HERE, "demo_seam_slanted.json"))
    ap.add_argument("--tag", default="slanted")
    a = ap.parse_args()

    d, v = validate(a.seam)
    print("VALIDATE", json.dumps(v, ensure_ascii=False), flush=True)
    rep = dict(seam=a.seam, tag=a.tag, validation=v, steps=[],
               criteria=dict(coplanar_rms_mm=COPLANAR_RMS_MM,
                             min_loop_points=MIN_LOOP_POINTS, lod_nf=LOD_NF))

    if not v["ok"]:
        rep["status"] = "REJECTED"
        rep["reason"] = "割线不满足平面布尔切割前置条件；未执行任何切割，已有产物保持不变"
        out = os.path.join(HERE, f"l19_pipeline_{a.tag}.json")
        json.dump(rep, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("STATUS REJECTED", json.dumps(v["errors"], ensure_ascii=False), flush=True)
        return 0

    # 用「重算的」平面写中间文件，Blender 只依赖它，不依赖预设常数
    plane_file = os.path.join(HERE, "l19_pipeline_plane.json")
    json.dump(dict(schema="l19/plane_from_seam", source=a.seam,
                   nf=LOD_NF, stats=d.get("stats"),
                   plane_fit=v["refit_plane"], loop_faces=d.get("loop_faces")),
              open(plane_file, "w", encoding="utf-8"), ensure_ascii=False)
    rep["refit_plane_file"] = plane_file

    steps = [
        ("blender_boolean_cut", [BLENDER, "-b", "--python", "l19_cut.py"],
         dict(L19_SEAM_JSON=plane_file)),
        ("cleanup_scraps", [sys.executable, "l19_cleanup.py"], None),
        ("independent_verify", [sys.executable, "l19_verify_cut.py"], None),
    ]
    for tag, cmd, env in steps:
        r = run(cmd, tag, env)
        rep["steps"].append(r)
        print("STEP", tag, "ok", r["ok"], r["elapsed_s"], "s", flush=True)
        if not r["ok"]:
            rep["status"] = "FAILED_AT_" + tag
            break
    else:
        vf = json.load(open(os.path.join(HERE, "l19_verify_cut.json"), encoding="utf-8"))
        rep["status"] = "SUCCESS" if vf.get("all_ok") else "VERIFY_FAILED"
        rep["verify_all_ok"] = vf.get("all_ok")
        rep["verify_checks"] = vf.get("checks")
        rep["volume_relative_error"] = vf.get("volume_relative_error")

    json.dump(rep, open(os.path.join(HERE, f"l19_pipeline_{a.tag}.json"), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=2)
    print("STATUS", rep["status"], flush=True)
    return 0 if rep["status"] == "SUCCESS" else 1


if __name__ == "__main__":
    sys.exit(main())
