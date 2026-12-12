"""零依赖软光栅预览：三视图 + 组件着色 + 法向光照。
用法: python render_preview.py <stl> <out.png> [每组件采样点数]
"""
import sys
import numpy as np
import trimesh
from PIL import Image

PALETTE = np.array([
    (31, 119, 180), (255, 127, 14), (44, 160, 44), (214, 39, 40),
    (148, 103, 189), (140, 86, 75), (227, 119, 194), (127, 127, 127),
    (188, 189, 34), (23, 190, 207), (174, 199, 232), (255, 152, 150),
    (152, 223, 138), (197, 176, 213), (196, 156, 148), (247, 182, 210),
    (219, 219, 141), (158, 218, 229), (16, 60, 90), (120, 40, 10),
], dtype=float)

LIGHT = np.array([-0.35, 0.55, 0.76])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


def render(ax_u, ax_v, ax_d, pts, nrm, comp, W=700):
    """ax_u/ax_v/ax_d: 点云在该视图下的 u(横) v(纵) depth(深) 轴下标。"""
    u, v, d = pts[:, ax_u], pts[:, ax_v], pts[:, ax_d]
    nu, nv, nd = nrm[:, ax_u], nrm[:, ax_v], nrm[:, ax_d]
    umin, umax = u.min(), u.max()
    vmin, vmax = v.min(), v.max()
    span = max(umax - umin, vmax - vmin, 1e-9)
    pad = span * 0.03
    H = W
    px = ((u - (umin - pad)) / (span + 2 * pad) * (W - 1)).astype(int)
    py = ((vmax + pad - v) / (span + 2 * pad) * (H - 1)).astype(int)
    np.clip(px, 0, W - 1, out=px)
    np.clip(py, 0, H - 1, out=py)

    shade = 0.35 + 0.65 * np.clip(nu * LIGHT[0] + nd * LIGHT[1] + nv * LIGHT[2], 0, 1)
    base = PALETTE[comp % len(PALETTE)]
    col = np.clip(base * shade[:, None], 0, 255)

    img = np.full((H, W, 3), 245, dtype=float)
    order = np.argsort(-d)          # 远的先画，近的后画（后者覆盖）
    img[py[order], px[order]] = col[order]
    return Image.fromarray(img.astype(np.uint8))


def main():
    src, out = sys.argv[1], sys.argv[2]
    nsample = int(sys.argv[3]) if len(sys.argv) > 3 else 6000
    m = trimesh.load(src)
    comps = m.split(only_watertight=False)
    pts_all, nrm_all, comp_all = [], [], []
    for i, c in enumerate(comps):
        p, fid = trimesh.sample.sample_surface(c, nsample)
        pts_all.append(p)
        nrm_all.append(c.face_normals[fid])
        comp_all.append(np.full(len(p), i, dtype=int))
    pts = np.vstack(pts_all)
    nrm = np.vstack(nrm_all)
    comp = np.concatenate(comp_all)

    imgs = [render(0, 2, 1, pts, nrm, comp),    # 正视图 u=x v=z 深=y
            render(1, 2, 0, pts, nrm, comp),    # 侧视图 u=y v=z 深=x
            render(0, 1, 2, pts, nrm, comp)]    # 顶视图 u=x v=y 深=z
    W = imgs[0].width
    canvas = Image.new("RGB", (W * 3 + 40, imgs[0].height + 30), (255, 255, 255))
    labels = ["front X-Z", "side Y-Z", "top X-Y"]
    from PIL import ImageDraw
    dr = ImageDraw.Draw(canvas)
    for k, im in enumerate(imgs):
        canvas.paste(im, (k * (W + 20), 24))
        dr.text((k * (W + 20) + 6, 6), labels[k], fill=(0, 0, 0))
    canvas.save(out)
    print("saved", out, "components:", len(comps))


if __name__ == "__main__":
    main()
