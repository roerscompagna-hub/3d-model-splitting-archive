#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 曲面分支一键流水线：闭环割线 JSON -> 曲面 cutter -> Blender 布尔 -> 独立复验。

与 l19_pipeline.py（共面平面分支）并列：
  - 割线 closed=false                 -> 仍由平面流水线拒收
  - 割线 closed=true 且共面 RMS<0.5mm  -> 走 l19_pipeline.py（半空间平面布尔）
  - 割线 closed=true 且不共面          -> 走本脚本（Delaunay 高度场膜布尔）
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = r"<LOCAL_PATH>\Edge Download\blender.exe"
CUTTER = os.path.join(HERE, "L19_cutter_from_seam.stl")


def run(cmd, tag, env=None):
    t = time.time()
    e = dict(os.environ)
    if env:
        e.update(env)
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=e, timeout=900)
    return dict(tag=tag, cmd=cmd, returncode=r.returncode, ok=r.returncode == 0,
                elapsed_s=round(time.time() - t, 2),
                stdout_tail=(r.stdout or "")[-700:],
                stderr_tail=(r.stderr or "")[-400:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seam", default=os.path.join(HERE, "demo_seam_curved.json"))
    ap.add_argument("--tag", default="curved")
    a = ap.parse_args()
    d = json.load(open(a.seam, encoding="utf-8"))
    pts = d.get("loop_points") or d["strokes"][0]["pts"]
    errs = []
    if not d.get("closed"):
        errs.append("割线未闭合")
    if len(pts) < 12:
        errs.append("闭环点不足 12")
    rep = dict(seam=a.seam, tag=a.tag, n_loop_points=len(pts),
               closed=bool(d.get("closed")), validation_errors=errs, steps=[])
    if errs:
        rep["status"] = "REJECTED"
        json.dump(rep, open(os.path.join(HERE, f"l19_pipeline_{a.tag}.json"), "w",
                            encoding="utf-8"), ensure_ascii=False, indent=2)
        print("STATUS REJECTED", errs, flush=True)
        return 0

    steps = [
        ("cutter_from_seam", [sys.executable, "l19_cutter_from_seam.py", a.seam], None),
        ("blender_curved_boolean", [BLENDER, "-b", "--python", "l19_curved_cut.py"],
         dict(L19_CUTTER_STL=CUTTER)),
        ("independent_verify", [sys.executable, "l19_verify_curved.py"], None),
    ]
    for tag, cmd, env in steps:
        r = run(cmd, tag, env)
        rep["steps"].append(r)
        print("STEP", tag, "ok", r["ok"], r["elapsed_s"], "s", flush=True)
        if not r["ok"]:
            rep["status"] = "FAILED_AT_" + tag
            break
    else:
        cf = json.load(open(os.path.join(HERE, "l19_cutter_from_seam_report.json"),
                            encoding="utf-8"))
        vf = json.load(open(os.path.join(HERE, "l19_verify_curved.json"),
                            encoding="utf-8"))
        rep["cutter"] = dict(coplanar_rms_mm=cf["coplanar_rms_mm"],
                             usable=cf["usable"], faces=cf["cutter"]["faces"])
        rep["verify_all_ok"] = vf["all_ok"]
        rep["verify_checks"] = vf["checks"]
        rep["volume_relative_error"] = vf["volume_relative_error"]
        rep["cap_z_span_mm"] = vf["curved_cap"]["A"]["z_span"]
        rep["status"] = "SUCCESS" if vf["all_ok"] else "VERIFY_FAILED"

    json.dump(rep, open(os.path.join(HERE, f"l19_pipeline_{a.tag}.json"), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=2)
    print("STATUS", rep["status"], flush=True)
    return 0 if rep["status"] == "SUCCESS" else 1


if __name__ == "__main__":
    sys.exit(main())
