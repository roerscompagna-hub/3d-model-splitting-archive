# -*- coding: utf-8 -*-
"""错误模式编目：把「被判定错的模型」变成「可命名的错误类型」。

背景（2026-11-11 用户裁决）：`<LOCAL_PATH>` 下 01~15 目录约 170 个历史模型
是错误模型，只能作错误示例。但「错」本身不是语料——**知道每个错在哪才是**。
本脚本对黑名单目录里的每个 STL 做零成本几何体检，输出可索引的错误类型。

体检项（全部本地计算，不联网、不训练、不改动被检文件）：
  faces / vertices      规模
  watertight            边界边是否为 0（非水密 = 孔洞/未封闭）
  components            连通块数（>1 = 多壳/碎块，违反「单网格」铁律）
  degenerate_faces      面积 0 的退化面
  bbox_max              包围盒最大边长（mm 假定下的单位线索）
  volume                体积（仅水密件有意义）

单位线索只标「推测」：AIGC/历史资产常混 mm/cm/m，包围盒是启发式，不判死。

用法：
    python 错误模式编目.py                 # 扫台账黑名单，写 错误模式编目.csv + 摘要
    python 错误模式编目.py --dir 04-分件结构分析   # 只扫一个目录
"""

import csv
import glob
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)

# 台账黑名单目录（与 模型可用性台账.md 第二节一致；改台账先改这里）
BLACKLIST = [
    "01-ColorPartsKit-彩色手办建模", "02-AstronautKid-宇航员",
    "03-Minecraft-角色", "04-分件结构分析", "08-杂项",
    "09-最小证伪实验", "11-分件打印交付包", "12-交互式画线分割",
    "13-绑骨拆分-23件刚性蒙皮", "15-新模型画线分割链路",
]
MODEL_EXTS = (".stl", ".obj", ".fbx", ".glb", ".3mf", ".ply")
OUT_CSV = os.path.join(BASE, "错误模式编目.csv")
OUT_SUM = os.path.join(BASE, "错误模式编目-摘要.md")


def unit_hint(bbox_max):
    """包围盒最大边长的单位线索。只提示，不判死。"""
    if bbox_max is None:
        return "未知"
    if bbox_max < 1.0:
        return "推测米制（<1）"
    if bbox_max < 10.0:
        return "推测分米/厘米制（1~10）"
    if bbox_max <= 600.0:
        return "推测毫米制（10~600）"
    return "超大（>600）：大模型或毫米制场景"


def error_tags(row):
    """从体检行提炼可命名的错误类型（可多选）。"""
    tags = []
    if not row["watertight"]:
        tags.append("非水密")
    if row["components"] > 1:
        tags.append(f"多壳({row['components']})")
    if row["degenerate_faces"] > 0:
        tags.append(f"退化面({row['degenerate_faces']})")
    if row["faces"] == 0:
        tags.append("空网格")
    if row["bbox_max"] is not None and row["bbox_max"] > 600:
        tags.append("尺度超大")
    if not tags:
        tags.append("几何合格(但仍是错误模型：错在语义/用法，不在几何)")
    return tags


def probe(path):
    import trimesh
    row = dict(file=os.path.relpath(path, ROOT), faces=0, vertices=0,
               watertight=None, components=None, degenerate_faces=None,
               bbox_max=None, bbox="", volume=None, size_mb=0, note="")
    try:
        row["size_mb"] = round(os.path.getsize(path) / 1048576.0, 2)
        m = trimesh.load(path, process=False, force="mesh")
        if m is None or len(m.faces) == 0:
            row["note"] = "空或不可解析"
            row["faces"] = 0
            return row
        row["faces"] = len(m.faces)
        row["vertices"] = len(m.vertices)
        # 坑（实测踩过）：STL 每个三角形独立存顶点，同一个角点重复存 N 次。
        # process=False 直接判 is_watertight 会**全假阴性**（边匹配不上），
        # face_adjacency 也会是空的（连通块全变 0）。
        # 必须先 merge_vertices 再判——这是本脚本第一版 183/183 非水密的来源。
        m.merge_vertices()
        row["vertices_merged"] = len(m.vertices)
        row["watertight"] = bool(m.is_watertight)
        try:
            import numpy as np
            row["degenerate_faces"] = int((m.area_faces <= 1e-12).sum())
        except Exception:  # noqa: BLE001
            row["degenerate_faces"] = -1
        try:
            from trimesh.graph import connected_components
            cc = connected_components(m.face_adjacency, min_len=1)
            row["components"] = len(cc)
        except Exception:  # noqa: BLE001
            row["components"] = -1
        try:
            d = m.bounds[1] - m.bounds[0]
            row["bbox"] = "x".join(f"{v:.1f}" for v in d)
            row["bbox_max"] = round(float(max(d)), 2)
        except Exception:  # noqa: BLE001
            pass
        if row["watertight"]:
            try:
                row["volume"] = round(float(m.volume), 1)
            except Exception:  # noqa: BLE001
                row["volume"] = None
    except Exception as e:  # noqa: BLE001
        row["note"] = f"{type(e).__name__}: {str(e)[:80]}"
    return row


def main():
    only = None
    argv = sys.argv[1:]
    if "--dir" in argv:
        only = argv[argv.index("--dir") + 1]
        BLACKLIST_USE = [only]
    else:
        BLACKLIST_USE = BLACKLIST

    rows, skipped = [], []
    for d in BLACKLIST_USE:
        base = os.path.join(ROOT, d)
        if not os.path.isdir(base):
            continue
        for p in sorted(glob.glob(os.path.join(base, "**", "*"), recursive=True)):
            if not os.path.isfile(p):
                continue
            ext = os.path.splitext(p)[1].lower()
            if ext == ".stl":
                rows.append(probe(p))
            elif ext in MODEL_EXTS:
                skipped.append(dict(file=os.path.relpath(p, ROOT),
                                    size_mb=round(os.path.getsize(p) / 1048576.0, 2),
                                    note=f"{ext} 非 STL，本编目只体检 STL"))

    for r in rows:
        r["unit_hint"] = unit_hint(r["bbox_max"])
        r["error_tags"] = "|".join(error_tags(r))

    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=[
            "file", "faces", "vertices", "vertices_merged", "watertight",
            "components", "degenerate_faces", "bbox", "bbox_max", "unit_hint",
            "volume", "size_mb", "error_tags", "note"])
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in w.fieldnames})

    # ---- 摘要 ----
    from collections import Counter
    tag_c = Counter()
    for r in rows:
        for t in r["error_tags"].split("|"):
            tag_c[t.split("(")[0]] += 1
    by_dir = Counter(r["file"].split(os.sep)[0] for r in rows)
    lines = [
        "# 错误模式编目·摘要（自动生成，勿手改）",
        "",
        f"- 体检 STL **{len(rows)}** 个；跳过非 STL 模型 {len(skipped)} 个",
        f"- 明细：`错误模式编目.csv`（含每个文件的几何指标与错误标签）",
        "",
        "## 错误类型分布（一个文件可中多签）",
        "",
        "| 错误类型 | 文件数 |",
        "|---|---|",
    ]
    for t, c in tag_c.most_common():
        lines.append(f"| {t} | {c} |")
    lines += ["", "## 按目录", "", "| 目录 | STL 数 |", "|---|---|"]
    for d, c in sorted(by_dir.items()):
        lines.append(f"| {d} | {c} |")
    lines += [
        "",
        "## 读法",
        "",
        "- 「几何合格」≠ 模型可用：这些文件被用户判定为错误模型，错在语义/用法",
        "  （不能当目标域输入/真值/训练），不在几何。几何体检只是把「能说的错」",
        "  先命名出来；说不清的那部分以用户判定为准，脚本不臆测。",
        "- 单位线索是启发式：bbox 只给线索，判单位要人工确认。",
        "- 本编目是 B 线（错误记忆）的语料底稿：每条命名错误类型将来可对应到",
        "  「再遇到同类能认出」的判据；当前先落索引，不进 planner。",
    ]
    with open(OUT_SUM, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"体检 {len(rows)} 个 STL，跳过 {len(skipped)} 个非 STL")
    print(f"明细 → {OUT_CSV}")
    print(f"摘要 → {OUT_SUM}")
    for t, c in tag_c.most_common(8):
        print(f"  {t}: {c}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
