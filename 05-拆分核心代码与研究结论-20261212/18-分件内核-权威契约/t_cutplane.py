# -*- coding: utf-8 -*-
"""cut_plane + parts_available 联调：直接调实现与校验器，不经过完整内核链
（其它环节还是桩，链跑不通；这里只证明「切割那一步」能真做、能被独立复算）。

平面来源：nezha.skel.json 里实测的脖子截面
  c = 头心 + axis * neck_off，n = axis
  截面半宽取 section_needR（修正后的实测值 0.3568，旧的 0.254 少报了 v 方向）
再从归一化空间换回原始单位：p_orig = center + p_norm / scale

四组：
  A 刀太小（R = 0.5×截面）      → 期望 CUT_NOT_THROUGH
  B 有限刀片（R = 1.03×截面）   → 期望 CUT_NOT_SINGLE_BODY（B 侧 3 块）
  C 半空间刀（不给 R）          → 期望 ok，且校验器从磁盘重算也 ok
  D 故意把 part_ids 改成 head/body → 期望校验器拒（cut_plane 产物不许语义命名）
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PACK = os.path.join(HERE, "packs", "split3d")
sys.path.insert(0, PACK)
sys.path.insert(0, HERE)

import split3d_impl as IMP      # noqa: E402
import split3d_verify as VER   # noqa: E402

SKEL = r"D:/workbd/2026-11-12-15-24-58/plane-cut-prototype/models/nezha.skel.json"
SRC = r"D:/workbd/2026-11-12-15-24-58/plane-cut-prototype/models/nezha.stl"
OUT = os.path.join(HERE, "runs_cut", "parts")

sk = json.load(open(SKEL, encoding="utf-8"))
center, scale = sk["center"], sk["scale"]
head = [p for p in sk["parts"] if p["kind"] == "sphere"][0]

n = list(head["axis"])
c_norm = [head["c"][i] + n[i] * head["neck_off"] for i in range(3)]
needR = float(head.get("section_needR") or max(head["neck_ext"]))

def to_orig(p):
    return [center[i] + p[i] / scale for i in range(3)]

c_orig = to_orig(c_norm)
needR_orig = needR / scale

print("平面：c_norm=%s  n=%s  截面半宽(归一化)=%.4f → 原始单位 %.5f"
      % ([round(x, 4) for x in c_norm], n, needR, needR_orig))

def make_inp(R):
    return dict(
        params=dict(src=SRC, out_dir=OUT, branch="plane",
                    plane=dict(n=n, c=c_orig, R=R)),
        instance=None,
        task=dict(task_id="t-cutplane", inputs={}),
        world=dict(values=dict(lod_path=SRC), facts=["input_ok", "lod_ready"]),
        artifacts={},
        run_dir=os.path.join(HERE, "runs_cut"),
        workspace=HERE, step=1,
    )

report = {}

# ---- A 刀太小 ----
t0 = time.time()
ra = IMP.cut_plane(make_inp(needR_orig * 0.5))
print("\n[A 小刀 R=0.5×截面] ok=%s reason=%s  %.2fs" % (ra.get("ok"), ra.get("reason_code"), time.time() - t0))
print("   ", ra.get("message"))
report["A_knife_too_small"] = ra

# ---- B 有限刀片刚好覆盖 ----
t0 = time.time()
rb = IMP.cut_plane(make_inp(needR_orig * 1.03))
print("\n[B 有限刀片 R=1.03×截面] ok=%s reason=%s  %.2fs"
      % (rb.get("ok"), rb.get("reason_code"), time.time() - t0))
print("   ", rb.get("message"))
report["B_finite_knife"] = rb

# ---- C 半空间刀 ----
inp = make_inp(None)
inp["params"]["plane"].pop("R")
t0 = time.time()
res = IMP.cut_plane(inp)
print("\n[C 半空间刀] ok=%s  %.2fs" % (res.get("ok"), time.time() - t0))
if not res.get("ok"):
    print("   reason=%s  %s" % (res.get("reason_code"), res.get("message")))
    sys.exit(1)
print("   ", res["message"])
v = res["values"]
print("    part_ids:", v["part_ids"])
print("    vol_pieces:", {k: round(x, 6) for k, x in v["vol_pieces"].items()},
      " vol_rel_err=%.2g" % v["vol_rel_err"])
print("    artifacts:", [(a["role"], a["part"], a["bytes"]) for a in res["artifacts"]])
report["C_halfspace"] = res

manifest = json.load(open(os.path.join(PACK, "manifest.json"), encoding="utf-8"))
payload = dict(fact="parts_available", instance=None, values=v, artifacts=res["artifacts"],
               world=dict(values=v, facts=["input_ok", "lod_ready", "route_known"]),
               const=manifest["const"],
               task=dict(task_id="t-cutplane", inputs={}),
               run_dir=inp["run_dir"], workspace=HERE)
t0 = time.time()
vr = VER.parts_available(payload)
print("\n[parts_available 独立复算] ok=%s  %.2fs" % (vr["ok"], time.time() - t0))
print("   why:", vr["why"])
for k in ("vol_sum", "vol_src", "vol_rel_err", "eps", "bbox_union_gap", "plane_from", "R"):
    if k in vr["detail"]:
        print("   ", k, "=", vr["detail"][k])
report["C_verify"] = vr

# ---- D 语义命名应被拒 ----
badp = json.loads(json.dumps(payload))
badp["values"]["part_ids"] = ["head", "body"]
vr2 = VER.parts_available(badp)
print("\n[D 语义命名] ok=%s  why=%s" % (vr2["ok"], vr2["why"]))
report["D_semantic_name"] = vr2

# ---- E 语义命名要真的被「命名规则」拦住（而不是先被文件清单拦住）----
import shutil
d2 = os.path.join(HERE, "runs_cut", "parts_semantic_name")
os.makedirs(d2, exist_ok=True)
shutil.copy(os.path.join(OUT, "piece_a.stl"), os.path.join(d2, "head.stl"))
shutil.copy(os.path.join(OUT, "piece_b.stl"), os.path.join(d2, "body.stl"))
p2 = json.loads(json.dumps(payload))
p2["values"]["part_ids"] = ["head", "body"]
p2["values"]["parts_dir"] = d2
vr3 = VER.parts_available(p2)
print("\n[E 语义命名·文件对齐] ok=%s  why=%s" % (vr3["ok"], vr3["why"]))
report["E_semantic_name_aligned"] = vr3

os.makedirs(os.path.join(HERE, "runs_cut"), exist_ok=True)
json.dump(report, open(os.path.join(HERE, "runs_cut", "t_cutplane.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n报告 →", os.path.join(HERE, "runs_cut", "t_cutplane.json"))

ok = (ra.get("reason_code") == "CUT_NOT_THROUGH"
      and rb.get("reason_code") == "CUT_NOT_SINGLE_BODY"
      and res.get("ok") and vr["ok"] and not vr2["ok"] and not vr3["ok"])
print("五组全中：", ok)
sys.exit(0 if ok else 1)
