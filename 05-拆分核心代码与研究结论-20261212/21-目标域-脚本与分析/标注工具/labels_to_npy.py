# -*- coding: utf-8 -*-
"""labels.json → face_labels.npy（与 18 仓 truth/ 的 per-face 标签格式对齐）。

    python labels_to_npy.py 模型.labels.json -o face_labels.npy

输出：int32 数组，长度 = 面数，值 = 词表索引（-1 = 未标/UNKNOWN 之外的无主面）。
UNKNOWN 是合法标签（诚实），用词表里它的索引，不并进 -1。
"""

import argparse
import json
import sys

VOCAB = ["head", "hair", "face", "neck", "body", "arm_l", "arm_r",
         "hand_l", "hand_r", "leg_l", "leg_r", "foot_l", "foot_r",
         "skirt", "tail", "backpack", "weapon", "wing", "base",
         "other", "UNKNOWN"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("labels_json")
    ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()

    doc = json.load(open(a.labels_json, encoding="utf-8"))
    n_faces = doc["meta"]["faces"]
    labels = doc["labels"]
    arr = None
    try:
        import numpy as np
        arr = np.full(n_faces, -1, dtype=np.int32)
    except ImportError:
        print("需要 numpy", file=sys.stderr)
        return 1

    idx = {v: i for i, v in enumerate(VOCAB)}
    owner = [-1] * n_faces
    for part, faces in labels.items():
        if part not in idx:
            print(f"警告：{part} 不在词表，跳过（词表以 标注规范.md 为准）",
                  file=sys.stderr)
            continue
        for f in faces:
            if owner[f] != -1 and owner[f] != idx[part]:
                print(f"错误：面 {f} 同时属于两个部位——标注工具本该拦住的",
                      file=sys.stderr)
                return 2
            owner[f] = idx[part]
    arr[:] = owner
    np.save(a.out, arr)

    from collections import Counter
    c = Counter(owner)
    named = {VOCAB[i]: n for i, n in sorted(c.items()) if i >= 0}
    unlabeled = c.get(-1, 0)
    print(f"写出 {a.out}：{n_faces} 面")
    print(f"  部位分布：{named}")
    print(f"  无主面（-1）：{unlabeled}")
    if unlabeled:
        print("  ⚠ 有未标面：按规范需清零或标 UNKNOWN，否则评估会把它算漏分")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
