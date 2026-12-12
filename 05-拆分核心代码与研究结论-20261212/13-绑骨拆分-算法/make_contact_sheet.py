"""把 23 张单件缩略图拼成带编号/颜色/面数的对照表。"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
m = json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))
info = {p["rank"]: p for p in m["parts"]}

CELL = 300
HEAD = 62
COLS = 5
ROWS = 5
PAD = 12
TITLE = 62

W = PAD + COLS * (CELL + PAD)
H = TITLE + PAD + ROWS * (CELL + HEAD + PAD)
img = Image.new("RGB", (W, H), (24, 27, 36))
d = ImageDraw.Draw(img)

def font(sz, bold=False):
    for p in (r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
              r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

f_title = font(26, True)
f_name = font(19, True)
f_meta = font(14)

d.text((PAD + 4, 14), "23 件零件编号对照表 · 统一斜视角 · 颜色即 Blender 里的材质色",
       fill=(235, 238, 245), font=f_title)

for i in range(23):
    r, c = divmod(i, COLS)
    x = PAD + c * (CELL + PAD)
    y = TITLE + PAD + r * (CELL + HEAD + PAD)
    p = info[i]
    rgb = tuple(p["rgb"])
    d.rectangle([x, y, x + CELL, y + CELL + HEAD], fill=(36, 40, 52),
                outline=(70, 76, 92), width=1)
    f = os.path.join(HERE, "thumbs", f"part_{i:02d}.png")
    if os.path.exists(f):
        thumb = Image.open(f).convert("RGB").resize((CELL, CELL), Image.LANCZOS)
        img.paste(thumb, (x, y))
    d.rectangle([x + 6, y + CELL + 6, x + 30, y + CELL + 30], fill=rgb,
                outline=(220, 220, 220), width=1)
    d.text((x + 38, y + CELL + 3), f"part_{i:02d}   {p['bone']}",
           fill=(240, 242, 248), font=f_name)
    d.text((x + 6, y + CELL + 34),
           f"faces {p['faces']:,}   rgb {rgb}   ctr x={p['centroid'][0]:+.3f} z={p['centroid'][2]:.3f}",
           fill=(168, 178, 196), font=f_meta)

out = os.path.join(HERE, "23件编号对照表.png")
img.save(out)
print("SAVED", out, img.size)
