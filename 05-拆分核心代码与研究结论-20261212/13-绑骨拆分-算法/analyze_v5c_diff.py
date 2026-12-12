"""L14 可见性量化 + 差异区域自动放大。

不凭观感判定：用像素差量化「加强筋」与「柔化」各自带来多少变化，
并把变化最密集的区域自动框出来放大，做成能直接看的证据图。
"""
import os
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import uniform_filter

HERE = os.path.dirname(os.path.abspath(__file__))


def load(tag, view="closeup"):
    return np.asarray(Image.open(os.path.join(HERE, f"v5c_{tag}_{view}.png"))
                      .convert("RGB")).astype(np.int16)


def diff_stats(a, b, thr=12):
    d = np.abs(a - b).sum(2)
    m = d > thr
    return dict(changed_px=int(m.sum()), changed_frac=round(float(m.mean()), 6),
                max_diff=int(d.max()), mean_diff=round(float(d.mean()), 4),
                p99_diff=int(np.percentile(d, 99)),
                mean_luma_delta=round(float((b.mean(2) - a.mean(2)).mean()), 4)), m, d


def edge_metrics(a):
    """相邻像素硬跳变统计：柔化应让高幅度跳变减少、过渡变宽。"""
    af = a.astype(float)
    dx = np.abs(np.diff(af, axis=1)).sum(2)
    dy = np.abs(np.diff(af, axis=0)).sum(2)
    h = np.concatenate([dx.ravel(), dy.ravel()])
    return dict(hard_gt60=int((h > 60).sum()), hard_gt120=int((h > 120).sum()),
                hard_gt180=int((h > 180).sum()), mean=round(float(h.mean()), 4),
                p95=round(float(np.percentile(h, 95)), 2),
                p99=round(float(np.percentile(h, 99)), 2),
                max=int(h.max()))


def peak_crop(mask, size=230):
    """找差异像素密度最高的方形区域。"""
    den = uniform_filter(mask.astype(float), size=size, mode="constant")
    k = size // 2
    den[:k, :] = -1
    den[-k:, :] = -1
    den[:, :k] = -1
    den[:, -k:] = -1
    y, x = np.unravel_index(np.argmax(den), den.shape)
    h, w = mask.shape
    x0, x1 = max(0, x - size // 2), min(w, x + size // 2)
    y0, y1 = max(0, y - size // 2), min(h, y + size // 2)
    return (x0, y0, x1, y1), float(den[y, x])


base = load("base")
detail = load("detail")
soft = load("soft")
both = load("both")

s_detail, m_detail, d_detail = diff_stats(base, detail)
s_soft, m_soft, d_soft = diff_stats(base, soft)
s_both, m_both, _ = diff_stats(base, both)
print("DIFF detail", json.dumps(s_detail), flush=True)
print("DIFF soft  ", json.dumps(s_soft), flush=True)
print("DIFF both  ", json.dumps(s_both), flush=True)
print("EDGE base  ", json.dumps(edge_metrics(base)), flush=True)
print("EDGE soft  ", json.dumps(edge_metrics(soft)), flush=True)
print("EDGE detail", json.dumps(edge_metrics(detail)), flush=True)

out = dict(detail_vs_base=s_detail, soft_vs_base=s_soft, both_vs_base=s_both,
           edge_base=edge_metrics(base), edge_soft=edge_metrics(soft),
           edge_detail=edge_metrics(detail), edge_both=edge_metrics(both))
json.dump(out, open(os.path.join(HERE, "v5c_visibility_metrics.json"), "w",
                    encoding="utf-8"), ensure_ascii=False, indent=2)

# ---- 差异放大证据图 ----
f1 = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 23)
f2 = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
panels = []
for title, mask, a, b, stat in [
        ("结构加强筋", m_detail, base, detail, s_detail),
        ("分色边界柔化", m_soft, base, soft, s_soft)]:
    box, dens = peak_crop(mask)
    ca = Image.fromarray(a.astype(np.uint8)).crop(box).convert("RGB")
    cb = Image.fromarray(b.astype(np.uint8)).crop(box).convert("RGB")
    # 差异热力叠加
    dm = (np.abs(a - b).sum(2)[box[1]:box[3], box[0]:box[2]])
    heat = np.zeros((*dm.shape, 3), dtype=np.uint8)
    heat[..., 0] = np.clip(dm * 3, 0, 255)
    heat[..., 2] = np.clip(dm, 0, 90)
    hm = Image.fromarray(heat).convert("RGB")
    cc = Image.blend(cb, Image.blend(cb, hm, 0.75), 0.55)
    S = 420
    panels.append((title, [ca, cb, cc],
                   f"变化像素 {stat['changed_px']} ({100*stat['changed_frac']:.2f}%)  "
                   f"峰值密度 {dens:.3f}  crop={box}", S))

W = 3 * 420 + 4 * 12
H = 60 + len(panels) * (420 + 66 + 12) + 12
im = Image.new("RGB", (W, H), (22, 25, 34))
d = ImageDraw.Draw(im)
d.text((16, 14), "v5b 细节层 · 差异最密集区域放大（中：开；右：差异叠加热力）",
       fill=(238, 240, 247), font=f1)
for k, (title, imgs, sub, S) in enumerate(panels):
    y = 60 + k * (S + 66 + 12)
    for c, pic in enumerate(imgs):
        im.paste(pic.resize((S, S), Image.LANCZOS), (12 + c * (S + 12), y))
    d.text((16, y + S + 4), f"{title} · 左：基线 / 中：开启 / 右：差异热力",
           fill=(232, 236, 245), font=f2)
    d.text((16, y + S + 28), sub, fill=(170, 182, 200), font=f2)
im.save(os.path.join(HERE, "v5c-差异区域放大证据.png"))
print("SAVED v5c-差异区域放大证据.png", im.size, flush=True)
