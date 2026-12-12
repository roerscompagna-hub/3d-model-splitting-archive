# -*- coding: utf-8 -*-
"""目标域样本标注工具（零新依赖：trimesh + numpy + 标准库 http.server）。

用法：
    python annotate_server.py --check 模型.stl        # 只体检（规范 §0）
    python annotate_server.py 模型.stl --port 8000    # 起服务，浏览器打开提示的地址

交互模型（规范 §3）：
    浏览器三视图涂选 → 像素反查面 id（z-buffer 软光栅，面中心 splat）
    → 区域生长（距离阈值 + 法向角阈值，已标面不越过）
    → 预览确认 → 提交为某部位 → 全网格覆盖检查 → 导出 labels.json

设计取舍：
  · 软光栅用「面中心 splat + 深度排序 fancy-write」全向量化：
    排序后 np 的重复索引后者胜，天然就是 z-buffer。逐像素遍历 50 万面
    要几分钟，这个方案秒级。代价：小于一像素的面靠中心点代表，
    种子集合由「涂抹区域所有像素」汇总，误差被区域生长容忍。
  · 生长距离用「到种子面集合的欧氏距离」近似测地距离（便宜，注明是近似）。
  · 一个面只能属一个部位：commit 时冲突即报错，不静默覆盖。
  · UNKNOWN 是合法标签（规范 §1：不猜）。
"""

import argparse
import base64
import io
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

VERSION = "annotate_server v0.1"
VIEW_SIZE = 900          # 三视图画布边长（像素）
SPLAT = 2                # 面中心 splat 半径（像素）

# 规范 §1 的固定词表（改词表 = 改 标注规范.md，两边一起改）
VOCAB = ["head", "hair", "face", "neck", "body", "arm_l", "arm_r",
         "hand_l", "hand_r", "leg_l", "leg_r", "foot_l", "foot_r",
         "skirt", "tail", "backpack", "weapon", "wing", "base",
         "other", "UNKNOWN"]

# 部位显示色（未标 = 浅灰）
PART_COLORS = {
    "head": (230, 90, 90), "hair": (60, 60, 80), "face": (250, 200, 160),
    "neck": (200, 160, 120), "body": (90, 140, 230), "arm_l": (120, 200, 120),
    "arm_r": (120, 200, 120), "hand_l": (180, 230, 180), "hand_r": (180, 230, 180),
    "leg_l": (230, 180, 90), "leg_r": (230, 180, 90), "foot_l": (160, 110, 60),
    "foot_r": (160, 110, 60), "skirt": (220, 120, 200), "tail": (150, 100, 200),
    "backpack": (100, 200, 200), "weapon": (240, 240, 100), "wing": (170, 220, 240),
    "base": (120, 120, 120), "other": (200, 200, 200), "UNKNOWN": (255, 255, 255),
}


# ------------------------------------------------------------------ 网格与投影

def load_mesh(path):
    import trimesh
    m = trimesh.load(path, process=False, force="mesh")
    m.merge_vertices()          # 同错误模式编目：不 merge 邻接/水密全是假的
    return m


def health_check(path):
    """规范 §0 的体检。返回 dict；ok=False 时按规范处理（拒收或换算）。"""
    m = load_mesh(path)
    import hashlib
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
    d = m.bounds[1] - m.bounds[0]
    bbox_max = float(max(d))
    from trimesh.graph import connected_components
    ncomp = len(connected_components(m.face_adjacency, min_len=1))
    ok_single = ncomp == 1
    unit_ok = 50.0 <= bbox_max <= 600.0
    return dict(file=os.path.basename(path), sha256=sha,
                faces=len(m.faces), vertices=len(m.vertices),
                components=ncomp, single_shell=ok_single,
                watertight=bool(m.is_watertight),
                bbox_mm=[round(float(v), 2) for v in d], bbox_max=bbox_max,
                unit_plausible=unit_ok,
                verdict=("OK" if ok_single and unit_ok else
                         "拒收：多壳" if not ok_single else
                         "单位可疑：先换算成 mm 再标（换算依据记进 meta）"))


class View:
    """一个正交视图：投影 + 深度排序 splat 出 face-id buffer。"""

    # 每个视图用哪两个屏幕轴、深度轴、以及屏幕 y 是否翻转
    SPECS = {
        "front": dict(ax=(0, 1), depth=2, flip=True),
        "side":  dict(ax=(2, 1), depth=0, flip=True),
        "top":   dict(ax=(0, 2), depth=1, flip=False),
    }

    def __init__(self, mesh, name, size=VIEW_SIZE):
        self.mesh, self.name, self.size = mesh, name, size
        spec = self.SPECS[name]
        centers = mesh.triangles.mean(axis=1)          # (F,3) 面中心
        self.centers = centers
        xs = centers[:, spec["ax"][0]]
        ys = centers[:, spec["ax"][1]]
        zs = centers[:, spec["depth"]]
        lo = np.array([xs.min(), ys.min(), zs.min()])
        hi = np.array([xs.max(), ys.max(), zs.max()])
        span = np.maximum(hi - lo, 1e-9)
        pad = 0.04
        self.px = ((xs - lo[0]) / span[0] * (1 - 2 * pad) + pad) * (size - 1)
        py = ((ys - lo[1]) / span[1] * (1 - 2 * pad) + pad) * (size - 1)
        if spec["flip"]:
            py = (size - 1) - py
        self.py = py
        self.depth = zs
        # 深度排序（远 → 近）：远先写、近后写，np 重复索引后者胜 = z-buffer
        self.order = np.argsort(self.depth, kind="stable")
        self.buf = None

    def render(self):
        """返回 (id_buf int32 (size,size), color_rgb uint8 (size,size,3))。
        id = 面 id + 1（0 = 背景）。"""
        buf = np.zeros((self.size, self.size), dtype=np.int32)
        col = np.full((self.size, self.size, 3), 245, dtype=np.uint8)
        xi = np.clip(np.round(self.px[self.order]).astype(int), 0, self.size - 1)
        yi = np.clip(np.round(self.py[self.order]).astype(int), 0, self.size - 1)
        fid = self.order.astype(np.int32) + 1
        buf[yi, xi] = fid                     # 远的先写，近的覆盖
        self.buf = buf
        return buf, col

    def faces_at(self, pixels):
        """像素 → 面 id 集合。pixels: [[x,y],...]（画布坐标）。"""
        if self.buf is None:
            self.render()
        out = set()
        for x, y in pixels:
            x, y = int(round(x)), int(round(y))
            if 0 <= x < self.size and 0 <= y < self.size:
                v = int(self.buf[y, x])
                if v > 0:
                    out.add(v - 1)
        return sorted(out)

    def color_image(self, label_of_face, candidate=None):
        """按当前标签重渲（供预览）。label_of_face: (F,) int32，-1=未标。"""
        buf, _ = self.render()
        img = np.full((self.size, self.size, 3), 245, dtype=np.uint8)
        mask = buf > 0
        fid = buf[mask] - 1
        colors = np.full((len(fid), 3), 210, dtype=np.uint8)   # 未标浅灰
        for part, rgb in PART_COLORS.items():
            pass
        # 向量化上色：按 label id 查色表
        lab = label_of_face[fid]
        pal = np.array([PART_COLORS[v] for v in VOCAB], dtype=np.uint8)
        lut = np.full((len(VOCAB), 3), 210, dtype=np.uint8)
        for i, v in enumerate(VOCAB):
            lut[i] = PART_COLORS[v]
        idx = np.where(lab >= 0, lab, 0)
        colors = lut[idx]
        if candidate is not None and len(candidate):
            cand = np.zeros(len(self.mesh.faces), dtype=bool)
            cand[np.asarray(candidate, dtype=int)] = True
            colors[cand[fid]] = (255, 140, 0)                  # 候选生长面 = 橙
        img[mask] = colors
        return img


def png_b64(arr):
    from PIL import Image  # 标注预览图用 PIL 省事；没有就退回 PPM
    im = Image.fromarray(arr)
    b = io.BytesIO()
    im.save(b, format="PNG")
    return base64.b64encode(b.getvalue()).decode()


# ------------------------------------------------------------------ 区域生长

def grow(mesh, seeds, dist_mm=8.0, normal_deg=45.0, blocked=None,
         max_faces=200000):
    """从种子面集 BFS 扩张。停止条件（任一）：
      · 面中心到种子集合的欧氏距离 > dist_mm（近似测地，注明）
      · 与来源面法向夹角 > normal_deg
      · 该面已被其他部位占用（blocked）
    返回面 id 列表（含种子）。
    """
    from scipy.spatial import cKDTree
    seeds = sorted(set(int(s) for s in seeds))
    if not seeds:
        return []
    centers = mesh.triangles.mean(axis=1)
    normals = mesh.face_normals
    tree = cKDTree(centers[seeds])
    adj = mesh.face_adjacency
    # 邻接表（numpy → python dict 太慢；用 CSR 风格的排序数组）
    src = np.concatenate([adj[:, 0], adj[:, 1]])
    dst = np.concatenate([adj[:, 1], adj[:, 0]])
    o = np.argsort(src, kind="stable")
    src, dst = src[o], dst[o]
    starts = np.searchsorted(src, np.arange(len(mesh.faces) + 1))
    nbrs = lambda f: dst[starts[f]:starts[f + 1]]

    blocked = set(int(b) for b in (blocked or []))
    seen = set(seeds)
    frontier = list(seeds)
    cos_lim = np.cos(np.deg2rad(normal_deg))
    while frontier and len(seen) < max_faces:
        nxt = []
        for f in frontier:
            fn = normals[f]
            for g in nbrs(f):
                g = int(g)
                if g in seen or g in blocked:
                    continue
                seen.add(g)
                d = float(np.linalg.norm(centers[g] - centers[f]))
                # 到种子集合的真实距离用 KDTree（一步查全，不用逐源 BFS 距离）
                dseed = float(tree.query(centers[g])[0])
                ang = float(abs(np.dot(normals[g], fn)))
                if dseed > dist_mm or ang < cos_lim:
                    continue
                nxt.append(g)
        frontier = nxt
    return sorted(seen)


# ------------------------------------------------------------------ 会话

class Session:
    def __init__(self, path, scale=1.0):
        self.path = path
        self.scale = float(scale)
        self.mesh = load_mesh(path)
        if self.scale != 1.0:
            # 单位换算（如 dm→mm 用 10）：换算依据由调用方给出，
            # 写进 labels.json 的 meta.scale——没有依据的换算比不换算更糟。
            self.mesh.apply_scale(self.scale)
        self.views = {n: View(self.mesh, n) for n in View.SPECS}
        self.labels = {}                    # part -> [face ids]
        self.face_owner = np.full(len(self.mesh.faces), -1, dtype=np.int32)
        self.vocab_idx = {v: i for i, v in enumerate(VOCAB)}
        # 默认生长距离自适应网格密度：固定 mm 值在 0.01mm 面间距的
        # AIGC 密网格上要么一片要么没有（实测 cand-02：5mm = 25 万面）。
        # 取 30 倍中位边长——粗网格够大、密网格够小，用户再在此基础上调。
        try:
            self.median_edge = float(np.median(mesh.edges_unique_length))
        except Exception:  # noqa: BLE001
            self.median_edge = 0.05
        self.params = dict(dist_mm=round(30.0 * self.median_edge, 4),
                           normal_deg=45.0)
        self.unit_note = None
        hc = health_check(path)
        if not (hc["single_shell"] and hc["unit_plausible"]):
            self.unit_note = hc["verdict"]
        for v in self.views.values():
            v.render()

    def blocked_faces(self):
        out = set()
        for faces in self.labels.values():
            out.update(int(f) for f in faces)
        return out

    def owner_array(self):
        arr = np.full(len(self.mesh.faces), -1, dtype=np.int32)
        for part, faces in self.labels.items():
            arr[np.asarray(faces, dtype=int)] = self.vocab_idx.get(part, -1)
        return arr

    def commit(self, part, faces):
        faces = [int(f) for f in faces]
        if part not in VOCAB:
            raise ValueError(f"不在词表里：{part}")
        blocked = self.blocked_faces()
        clash = sorted(blocked.intersection(faces))
        if clash:
            raise ValueError(f"{len(clash)} 个面已属于其他部位"
                             f"（如 face #{clash[0]}）；先橡皮再标")
        self.labels.setdefault(part, [])
        self.labels[part] = sorted(set(self.labels[part]) | set(faces))
        return len(self.labels[part])

    def erase(self, part, faces):
        faces = set(int(f) for f in faces)
        if part in self.labels:
            self.labels[part] = [f for f in self.labels[part] if f not in faces]
            if not self.labels[part]:
                del self.labels[part]
        return True

    def export(self, out_path, meta_extra=None):
        import hashlib
        sha = hashlib.sha256(open(self.path, "rb").read()).hexdigest()
        n_faces = len(self.mesh.faces)
        covered = self.blocked_faces()
        doc = dict(
            model=os.path.basename(self.path), sha256=sha,
            at=time.strftime("%Y-%m-%dT%H:%M:%S"), tool=VERSION,
            params=dict(self.params),
            labels={k: v for k, v in sorted(self.labels.items())},
            meta=dict(unit="mm",
                      components=1,
                      faces=n_faces,
                      covered=len(covered),
                      uncovered=n_faces - len(covered),
                      scale=self.scale,
                      **(meta_extra or {})))
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)
        return doc


# ------------------------------------------------------------------ HTTP

HTML = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8"><title>标注工具</title>
<style>
body{font-family:system-ui;margin:0;background:#f5f6f8;color:#222}
header{padding:10px 16px;background:#fff;border-bottom:1px solid #ddd;font-size:14px}
main{display:flex;gap:12px;padding:12px}
#views{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;flex:1}
canvas{border:1px solid #ccc;background:#fff;cursor:crosshair;width:100%}
.panel{width:280px;background:#fff;border:1px solid #ddd;padding:12px;font-size:13px}
label{display:block;margin:8px 0 2px;font-weight:600}
input,select,button{width:100%;box-sizing:border-box;padding:6px;margin-bottom:6px}
button{cursor:pointer;border:1px solid #888;background:#fff;border-radius:4px}
button.primary{background:#2b6cb0;color:#fff;border-color:#2b6cb0}
.row{display:flex;gap:6px}.row>*{flex:1}
ul{list-style:none;padding:0;margin:6px 0;max-height:220px;overflow:auto}
li{display:flex;justify-content:space-between;padding:3px 6px;border-bottom:1px solid #eee}
.tag{font-size:11px;color:#666}
#status{margin-top:8px;padding:8px;background:#f0f4f8;border-radius:4px;white-space:pre-wrap}
</style></head><body>
<header><b>目标域标注</b> <span id="model"></span>
<span class="tag">涂选 → 生长预览 → 提交；一个面只能属一个部位</span></header>
<main>
<div id="views">
  <div><div class="tag">前视图</div><canvas id="c-front" width="900" height="900"></canvas></div>
  <div><div class="tag">侧视图</div><canvas id="c-side" width="900" height="900"></canvas></div>
  <div><div class="tag">顶视图</div><canvas id="c-top" width="900" height="900"></canvas></div>
</div>
<div class="panel">
  <label>部位（词表固定，改词表改规范）</label>
  <select id="part"></select>
  <label>距离阈值 dist_mm（到种子的欧氏距离，近似测地）</label>
  <input id="dist" type="number" value="8" step="1">
  <label>法向角阈值 normal_deg（超过则认为是边界）</label>
  <input id="nang" type="number" value="45" step="5">
  <div class="row">
    <button id="grow">生长预览</button>
    <button id="commit" class="primary">提交该部位</button>
  </div>
  <div class="row">
    <button id="erase">橡皮（从该部位移除涂抹面）</button>
  </div>
  <label>已标部位</label>
  <ul id="parts"></ul>
  <div class="row">
    <button id="save">导出 labels.json</button>
    <button id="refresh">刷新视图</button>
  </div>
  <div id="status">就绪</div>
</div>
</main>
<script>
const S = {cand: [], strokes: {}, vocab: null};
const views = ["front", "side", "top"];
const cvs = {};
views.forEach(v => { cvs[v] = document.getElementById("c-" + v); });
let st_vocab = null;

function b64img(b64){ return new Image(); }
async function refresh(){
  const st = await (await fetch("/api/state")).json();
  st_vocab = st.vocab || null;
  fill_vocab(st.vocab);
  document.getElementById("dist").value = st.params.dist_mm;
  document.getElementById("nang").value = st.params.normal_deg;
  document.getElementById("model").textContent =
    st.model + " · " + st.faces + " 面 · 中位边长 " +
    (st.median_edge ? st.median_edge.toFixed(4) + "mm" : "?");
  for (const v of views){
    const r = await (await fetch("/api/view/" + v)).json();
    const im = new Image();
    im.onload = () => { const c = cvs[v].getContext("2d");
      c.drawImage(im, 0, 0, c.canvas.width, c.canvas.height); };
    im.src = "data:image/png;base64," + r.png;
  }
  const ul = document.getElementById("parts");
  ul.innerHTML = "";
  for (const [p, n] of Object.entries(st.labels)){
    const li = document.createElement("li");
    li.innerHTML = "<b>" + p + "</b><span>" + n + " 面</span>";
    ul.appendChild(li);
  }
  document.getElementById("status").textContent =
    "已覆盖 " + st.covered + " / " + st.faces +
    (st.covered < st.faces ? "（未标面会挡住后续标注，请清零或标 UNKNOWN）" : "（全覆盖）") +
    (st.unit_warning ? "\\n⚠ 单位告警：" + st.unit_warning : "");
}
views.forEach(v => {
  const c = cvs[v]; let painting = false; let pts = [];
  const pos = e => { const r = c.getBoundingClientRect();
    return [ (e.clientX - r.left) * c.width / r.width,
             (e.clientY - r.top) * c.height / r.height ]; };
  c.addEventListener("mousedown", e => { painting = true; pts = [pos(e)]; });
  c.addEventListener("mousemove", e => { if (painting) pts.push(pos(e)); });
  c.addEventListener("mouseup", async () => {
    painting = false;
    if (!pts.length) return;
    S.strokes = {view: v, pixels: pts};
    document.getElementById("status").textContent = "已涂 " + pts.length + " 像素，点「生长预览」";
  });
});
async function grow(){
  if (!S.strokes.pixels){ alert("先在某个视图上涂抹"); return; }
  const body = {view: S.strokes.view, pixels: S.strokes.pixels,
    dist_mm: +document.getElementById("dist").value,
    normal_deg: +document.getElementById("nang").value};
  const r = await (await fetch("/api/grow", {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body)})).json();
  if (r.error){ document.getElementById("status").textContent = "错误：" + r.error; return; }
  S.cand = r.faces;
  document.getElementById("status").textContent =
    "候选 " + r.n_faces + 面（已标面不会越过；距离/法向阈值可调再预览）";
}
async function commit(){
  const part = document.getElementById("part").value;
  if (!S.cand.length){ alert("先生长预览"); return; }
  const r = await (await fetch("/api/commit", {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({part, faces: S.cand})})).json();
  if (r.error){ document.getElementById("status").textContent = "错误：" + r.error; return; }
  S.cand = []; await refresh();
}
async function erase(){
  const part = document.getElementById("part").value;
  if (!S.strokes.pixels){ alert("先涂抹要擦除的区域"); return; }
  const r = await (await fetch("/api/erase", {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({part, view: S.strokes.view, pixels: S.strokes.pixels})})).json();
  if (r.error){ document.getElementById("status").textContent = "错误：" + r.error; return; }
  await refresh();
}
document.getElementById("grow").onclick = grow;
document.getElementById("commit").onclick = commit;
document.getElementById("erase").onclick = erase;
document.getElementById("refresh").onclick = refresh;
document.getElementById("save").onclick = async () => {
  const r = await (await fetch("/api/save", {method: "POST"})).json();
  document.getElementById("status").textContent =
    r.error ? ("错误：" + r.error) :
    ("已导出 " + r.path + "（覆盖 " + r.covered + "/" + r.faces + " 面）");
};
const sel = document.getElementById("part");
function fill_vocab(vocab){
  if (sel.options.length || !vocab) return;
  vocab.forEach(v => { const o = document.createElement("option"); o.value = v;
    o.textContent = v; sel.appendChild(o); });
}
refresh();
</script></body></html>"""


def make_handler(session_getter):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, obj, code=200):
            b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode("utf-8")) if n else {}

        def do_GET(self):
            s = session_getter()
            if self.path == "/":
                b = HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            if self.path.startswith("/api/view/"):
                v = self.path.rsplit("/", 1)[-1]
                if v not in s.views:
                    return self._json(dict(error=f"没有视图 {v}"), 404)
                img = s.views[v].color_image(s.owner_array())
                return self._json(dict(png=png_b64(img)))
            if self.path == "/api/state":
                covered = len(s.blocked_faces())
                return self._json(dict(
                    model=os.path.basename(s.path),
                    faces=len(s.mesh.faces), covered=covered,
                    labels={k: len(v) for k, v in sorted(s.labels.items())},
                    params=s.params, vocab=VOCAB,
                    unit_warning=s.unit_note, scale=s.scale,
                    median_edge=s.median_edge))
            return self._json(dict(error="not found"), 404)

        def do_POST(self):
            s = session_getter()
            try:
                body = self._body()
            except Exception as e:  # noqa: BLE001
                return self._json(dict(error=f"请求体不是 JSON：{e}"), 400)
            if self.path == "/api/grow":
                view = s.views.get(body.get("view"))
                if view is None:
                    return self._json(dict(error="视图名无效"))
                seeds = view.faces_at(body.get("pixels") or [])
                if not seeds:
                    return self._json(dict(error="涂抹处没有面（涂到背景了）"))
                # 缺省回退到**当前** params（自适应密度后的值），
                # 不是硬编码 8.0——那个坑会让不传参数的客户端直接爆 20 万面。
                s.params = dict(
                    dist_mm=float(body.get("dist_mm", s.params["dist_mm"])),
                    normal_deg=float(body.get("normal_deg",
                                              s.params["normal_deg"])))
                faces = grow(s.mesh, seeds,
                             dist_mm=s.params["dist_mm"],
                             normal_deg=s.params["normal_deg"],
                             blocked=s.blocked_faces())
                img = view.color_image(s.owner_array(), candidate=faces)
                return self._json(dict(faces=faces, n_faces=len(faces),
                                       png=png_b64(img)))
            if self.path == "/api/commit":
                try:
                    n = s.commit(body.get("part"), body.get("faces") or [])
                except ValueError as e:
                    return self._json(dict(error=str(e)))
                return self._json(dict(ok=True, n_faces=n))
            if self.path == "/api/erase":
                view = s.views.get(body.get("view"))
                seeds = view.faces_at(body.get("pixels") or []) if view else []
                s.erase(body.get("part"), seeds)
                return self._json(dict(ok=True))
            if self.path == "/api/save":
                out = os.path.splitext(s.path)[0] + ".labels.json"
                doc = s.export(out)
                return self._json(dict(ok=True, path=out,
                                       covered=doc["meta"]["covered"],
                                       faces=doc["meta"]["faces"]))
            return self._json(dict(error="not found"), 404)
    return H


# ------------------------------------------------------------------ 入口

def main():
    ap = argparse.ArgumentParser(description="目标域样本标注工具")
    ap.add_argument("model", nargs="?", help="STL/OBJ/GLB 模型路径")
    ap.add_argument("--check", action="store_true", help="只体检，不起服务")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--scale", type=float, default=1.0,
                    help="单位换算系数：模型坐标 × scale 后使用"
                         "（如 dm→mm 传 10）。换算依据记进 labels.json 的 meta.scale")
    a = ap.parse_args()

    if not a.model:
        ap.error("要给模型路径（--check 可只体检）")

    if a.check:
        rep = health_check(a.model)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["single_shell"] and rep["unit_plausible"] else 2

    print(f"加载 {a.model} …")
    t0 = time.time()
    sess_holder = []

    def getter():
        return sess_holder[0]

    sess_holder.append(Session(a.model, scale=a.scale))
    s = sess_holder[0]
    if s.unit_note:
        print(f"  ⚠ 单位/壳体告警：{s.unit_note}")
    if a.scale != 1.0:
        print(f"  已按 --scale {a.scale} 换算（记入 meta.scale）")
    print(f"  {len(s.mesh.faces)} 面，{time.time() - t0:.1f}s；"
          f"三视图预渲染…")
    t0 = time.time()
    for v in s.views.values():
        v.render()
    print(f"  预渲染 {time.time() - t0:.1f}s")

    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(getter))
    print(f"\n浏览器打开  htt<LOCAL_PATH>}/  开始标注")
    print(f"导出文件将写到模型旁边：<模型名>.labels.json")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
