#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19：用 Edge 无头模式真的加载 seam_draw_new.html，读页面自检结果。

页面加载时会同步跑一段自检（测地补全 / bulge / 平滑 / 分块），
把结果写进 document.body 的 data-selftest 属性。拿到它 = JS 全链路在新几何上跑通。
拿不到就如实报告环境限制，绝不伪造。
"""
import html as html_lib
import json
import os
import pathlib
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(HERE, "seam_draw_new.html")
EDGE = r"<LOCAL_PATH> Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = os.path.join(HERE, "_edge_profile_l19")

uri = pathlib.Path(HTML).as_uri() + "?selftest=1"
cmd = [EDGE, "--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
       "--use-gl=swiftshader", "--enable-unsafe-swiftshader",
       "--user-data-dir=" + PROFILE,
       "--virtual-time-budget=60000", "--dump-dom", uri]
print("URI", uri, flush=True)
print("EDGE exists", os.path.isfile(EDGE), flush=True)

try:
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180)
    dom = r.stdout or ""
    print("returncode", r.returncode, "dom_chars", len(dom), flush=True)
    print("stderr_tail", (r.stderr or "")[-800:], flush=True)
except Exception as ex:
    dom = ""
    print("LAUNCH_ERROR", repr(ex), flush=True)

def grab_attr(name):
    m = re.search(r'data-' + name + r'="([^"]*)"', dom)
    if not m:
        return None, None
    raw = html_lib.unescape(m.group(1))
    try:
        return json.loads(raw), raw
    except Exception as ex:
        return dict(parse_error=repr(ex), raw_prefix=raw[:500]), raw


selftest, _ = grab_attr("selftest")
v2json, v2raw = grab_attr("v2json")
if v2json and "parse_error" not in v2json:
    vp = os.path.join(HERE, "frontend_seam_v2.json")
    json.dump(v2json, open(vp, "w", encoding="utf-8"), ensure_ascii=False)
    print("WROTE frontend v2 JSON", vp, len(v2raw), flush=True)

# 附带检查页面是否真的渲染出 canvas / 是否残留错误提示
extra = dict(has_canvas="<canvas" in dom,
             has_hud='id="hud"' in dom,
             dom_has_body="<body" in dom,
             dom_saved_bytes=0,
             v2json_found=bool(v2raw is not None))
out_path = os.path.join(HERE, "l19_browser_dom_dump.html")
open(out_path, "w", encoding="utf-8").write(dom)
extra["dom_saved_bytes"] = os.path.getsize(out_path)

rep = dict(html=uri, edge=EDGE, selftest_found=bool(selftest is not None),
           selftest=selftest, v2json_summary=(
               {k: v2json[k] for k in ("schema", "nf", "ne", "closed", "stats")}
               if v2json and "parse_error" not in v2json else None),
           page=extra,
           note=("拿到 data-selftest 说明 JS 自检在新几何上跑到底"
                 if selftest else
                 "无头浏览器未产出自检属性；如实记录，不把它当作通过"))
json.dump(rep, open(os.path.join(HERE, "l19_browser_verify.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(rep, ensure_ascii=False, indent=2)[:6000], flush=True)
