#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成 seam_draw.html —— 单文件离线「线段式画割线 → 贴表面 → 后台平滑 → 分割」3D 工具。

v2 相对 v1 的改动（详见 L9-线段式画线推敲与优化.md）
--------------------------------------------------
1. 交互：左键按住拖拽采样  →  单击落锚点 / 橡皮筋直线 / 再单击成段。
2. 补路径：无权 BFS（最少面数，会跳面）  →  弦引导加权 Dijkstra（表面测地 + 不偏离用户所指方向）。
3. 每段可人工改弧度 bulge ∈ [-1,1]：中点沿切平面侧法向偏移 → 投影回表面 → 拆两段测地。
4. 导出 seam_draw/v2：保留 loop_faces 等 v1 字段，split_from_drawing.py 可直接吃；
   新增 anchors / segments / bulge / 弦长-测地长-转折角等可复查指标。
5. demo 分两种：legacy 原样（保证三种补全的实测数字不变），segment 用锚点重算（视觉/新链路自检）。

算法刻意不含任何代价场 / 语义预测 / cut_cost：
真值由人的设计意图直接给出，绕背补全只用几何距离 + 用户约束。

数据：15-新模型画线分割链路/new_model_lod.npz（新 STL 焊接后 90k LOD 代理）
three.js r160 内联，不联网、不读外部文件。
"""
import base64
import json
import os
from collections import defaultdict

import numpy as np
import trimesh

OUT = r"<LOCAL_PATH>\15-新模型画线分割链路"
LAB = r"<LOCAL_PATH>\1-分件建模与模型\15-新模型画线分割链路\new_model_lod.npz"
THREE = r"<LOCAL_PATH>\4-研究调研与文献\09-最小证伪实验\vendor\three.module.js"
os.makedirs(OUT, exist_ok=True)

Q = 100.0
z = np.load(LAB, allow_pickle=True)
V, F, L = z["verts"], z["faces"], z["lab"]
NAMES = [str(x) for x in z["names"]]
NF = len(F)
m = trimesh.Trimesh(vertices=V, faces=F, process=False)
A, EV = m.face_adjacency, m.face_adjacency_edges
NE = len(A)
FN = m.face_normals

# ---- 内联几何：non-indexed 位置 / 对偶边 / 边中点 / 法线 ----
P = V[F].astype(np.float32).reshape(-1)
NRM = np.repeat(FN, 3, axis=0).astype(np.float32)


def b64(a):
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode("ascii")


b64_pos = b64((P * Q).astype(np.int16))
b64_adj = b64(A.astype(np.uint32).reshape(-1))
b64_nrm = b64((NRM * 127).astype(np.int8))
# 每条对偶边对应的「共享网格边中点」：路径点用它比用面心更贴表面、更连续。
# 只影响可视化与平滑输入，不影响后台切分用的面带 faces。
EVMID = ((V[EV[:, 0]] + V[EV[:, 1]]) / 2).astype(np.float32)
b64_evmid = b64((EVMID * Q).astype(np.int16))

# ---- demo：水平切片面带 + 只取正面一段当「人画的线」 ----
Z0 = 50.6
tri = V[F]
seg = []
for fi in range(NF):
    t = tri[fi]
    pts = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        p, q = t[a], t[b]
        if (p[2] - Z0) * (q[2] - Z0) < 0:
            w = (Z0 - p[2]) / (q[2] - p[2])
            pts.append(p + w * (q - p))
        elif abs(p[2] - Z0) < 1e-6:
            pts.append(p)
    if len(pts) == 2:
        seg.append((fi, pts[0], pts[1]))
adj = defaultdict(list)
for i, (fi, p, q) in enumerate(seg):
    a = tuple(np.round(p, 2))
    b = tuple(np.round(q, 2))
    adj[a].append((i, b))
    adj[b].append((i, a))


def walk(start):
    pts, fids, used, cur = [start], [], set(), start
    while True:
        cand = [(i, b) for i, b in adj.get(cur, []) if i not in used]
        if not cand or len(fids) > len(seg) + 2:
            break
        i, b = cand[0]
        used.add(i)
        fids.append(seg[i][0])
        pts.append(b)
        cur = b
    return pts, fids


demo_face_order = np.array([s[0] for s in seg], np.int64)
starts = [s for s in adj if len(adj[s]) == 1] or list(adj.keys())[:20]
pts_chain, fids_chain = max((walk(s) for s in starts), key=lambda x: len(x[1]))
loop_mid = np.array([(np.asarray(pts_chain[i], dtype=np.float64) +
                      np.asarray(pts_chain[i + 1], dtype=np.float64)) / 2
                     for i in range(len(fids_chain))], np.float32)
k = max(12, int(len(fids_chain) * 0.42))
s0 = int(len(fids_chain) * 0.03)
sel = np.arange(s0, s0 + k)
demo_user_faces = [int(fids_chain[i]) for i in sel]
demo_user_points = [[float(x) for x in loop_mid[i]] for i in sel]
demo_loop_points = [[float(x) for x in p] for p in loop_mid]

DATA = dict(
    Q=Q, nf=NF, ne=NE,
    bbox_min=[float(x) for x in V.min(0)], bbox_max=[float(x) for x in V.max(0)],
    center=[float(x) for x in (V.max(0) + V.min(0)) / 2],
    names=NAMES,
    demo=dict(z0=Z0, all_faces=demo_face_order.tolist(),
              loop_points=demo_loop_points,
              user_faces=demo_user_faces,
              user_points=demo_user_points,
              n_slice_faces=int(len(seg)),
              n_contour_faces=int(len(fids_chain))),
)

html = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>画割线 · 线段式 360° 分割</title>
<style>
:root{--bg:#14161c;--panel:#1c1f28;--line:#2e3340;--fg:#e9ecf3;--mut:#98a0b3;
 --cyan:#50cdeb;--yellow:#ffd646;--red:#f55a5a;--warn:#ffb454;--green:#66d79a;--purple:#b48cf2}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--bg);color:var(--fg);
 font:13px/1.6 "Microsoft YaHei",system-ui,sans-serif;overflow:hidden}
#app{display:flex;height:100%}
#side{width:360px;flex:none;background:var(--panel);border-right:1px solid var(--line);
 display:flex;flex-direction:column;overflow:hidden}
#main{flex:1;position:relative;min-width:0}
canvas{display:block;width:100%;height:100%;cursor:crosshair}
.sec{padding:10px 14px;border-bottom:1px solid var(--line)}
h1{margin:0 0 3px;font-size:16px}
.sub{color:var(--mut);font-size:11px;line-height:1.6}
.btn{display:inline-block;background:#242a36;border:1px solid #39414f;color:var(--fg);
 border-radius:5px;padding:6px 10px;margin:3px 3px 3px 0;cursor:pointer;font:12px inherit}
.btn:hover{background:#2f3746}
.btn.on{background:#2b4550;border-color:#4f9fb3;color:#eafff8}
.btn.pri{background:#2d4a56;border-color:#59b0c6;font-weight:600}
.btn:disabled{opacity:.45;cursor:not-allowed}
#stats{padding:8px 14px;border-bottom:1px solid var(--line);font-size:12px}
.kv{display:flex;justify-content:space-between;padding:1px 0;font-variant-numeric:tabular-nums}
.kv span:first-child{color:var(--mut)}
.kv b{font-weight:600}
#msg{padding:8px 14px;font-size:11.5px;line-height:1.6;color:var(--cyan);
 border-bottom:1px solid var(--line);min-height:48px}
#msg.bad{color:var(--red)}
#msg.ok{color:var(--green)}
#help{padding:9px 14px;font-size:11px;color:var(--mut);line-height:1.7;overflow-y:auto;flex:1}
#help b{color:var(--fg)}
.warnbox{margin:8px 14px 10px;padding:8px 10px;border:1px solid #7a5a2a;border-radius:5px;
 background:#2b2418;color:var(--warn);font-size:10.5px;line-height:1.5;flex:none}
#hud{position:absolute;left:14px;top:14px;background:#14161ce8;border:1px solid var(--line);
 border-radius:7px;padding:8px 11px;font-size:11px;color:var(--mut);pointer-events:none;line-height:1.7}
#hud b{color:var(--fg)}
#tip{position:absolute;right:14px;bottom:14px;background:#14161ce8;border:1px solid var(--line);
 border-radius:7px;padding:8px 11px;font-size:11px;color:var(--mut);pointer-events:none;max-width:340px}
input[type=range]{width:100%;accent-color:#50cdeb}
label.ck{display:block;color:var(--mut);font-size:11px;margin-top:4px}
.field{border:1px solid #39414f;border-radius:6px;padding:7px 9px;margin-top:6px;background:#191d26}
.field .t{font-size:11px;color:var(--purple);font-weight:600;margin-bottom:2px}
.row{display:flex;align-items:center;gap:6px}
.row span{color:var(--mut);font-size:11px;white-space:nowrap}
.row b{font-variant-numeric:tabular-nums;font-size:11px}
</style></head><body>
<div id="app">
 <div id="side">
  <div class="sec"><h1>画割线 · 线段式 360°</h1>
   <div class="sub"><b>单击落一个点 → 移动鼠标看直线 → 再单击成一段</b>。<br>
    段会自动贴到模型表面；中点可拖动改弧度；agent 绕背补成闭环后切两件。</div></div>
  <div class="sec">
   <button class="btn" id="bUndo">撤销一点 (Ctrl+Z)</button>
   <button class="btn" id="bClear">清空重画</button>
   <button class="btn" id="bClose">闭合环 (Enter)</button>
   <button class="btn" id="bDemo">载入示例</button><br>
   <button class="btn" id="bShort">补全：最短</button>
   <button class="btn" id="bBack">补全：绕背</button>
   <button class="btn on" id="bPlane">补全：沿画线平面</button><br>
   <button class="btn pri" id="bSplit">▶ 按画线分割</button>
   <button class="btn" id="bExport">导出画线 JSON</button>
  </div>
  <div class="sec">
   <div class="field"><div class="t">选中段的弧度 bulge（拖紫色中点也行）</div>
    <div class="row"><span>-1</span><input type="range" id="rBulge" min="-1" max="1" step="0.01" value="0"
      style="flex:1"><span>+1</span><b id="vBulge">0.00</b></div>
    <button class="btn" id="bBulge0" style="margin-top:4px">弧度归零</button>
    <span id="vSeg" style="color:var(--mut);font-size:10.5px">未选中段</span></div>
   <label class="ck">弦引导权重 λ <input type="range" id="rLambda" min="0" max="4" step="0.1" value="1.2">
    <span id="vLambda">1.2（0 = 纯最短测地）</span></label>
   <label class="ck">面带宽度 <input type="range" id="rBand" min="1" max="3" value="1">
    <span id="vBand">1 圈面</span></label>
   <label class="ck">爆炸间距 <input type="range" id="rExp" min="0" max="60" value="0">
    <span id="vExp">0 mm</span></label>
   <label class="ck"><input type="checkbox" id="cbLoop" checked> 显示补全割线</label>
   <label class="ck"><input type="checkbox" id="cbChord"> 显示两点直线（与表面路径对照）</label>
   <label class="ck"><input type="checkbox" id="cbEdgeMid" checked> 路径点用网格边中点（更贴表面 / 更顺）</label>
   <label class="ck"><input type="checkbox" id="cbParts"> 显示零件语义底色</label>
  </div>
  <div id="stats"></div>
  <div id="msg"></div>
  <div id="help">
   <b>画线</b><br>
   左键<b>单击</b> = 在表面落一个锚点；移动鼠标 = 灰色虚线是两点空间直线（仅示意）、
   橙线是真正贴表面的预览路径；<b>再单击</b> = 提交一段。<br>
   点回起点 / 按 <b>Enter</b> = 闭合环；<b>Ctrl+Z</b> 撤一点；<b>Esc</b> 取消选中。<br>
   右键拖动 = 旋转 · 滚轮 = 缩放 · 中键拖动 = 平移。<br><br>
   <b>改弧度</b><br>
   点中某段的<b>紫色中点</b>选中它，拖动中点或拉侧栏滑块调 <code>bulge ∈ [-1,1]</code>。
   中点沿切平面侧向偏移后<b>投影回表面</b>，段拆成两段测地路径 —— 弧始终贴在模型上。
   <code>bulge=0</code> 就是直线段。<br><br>
   <b>弦引导 λ</b><br>
   路径权重 = 面心距 × (1 + λ · 到两点直线的距离 / 弦长)。
   λ 大 = 更贴着用户指的方向、不绕背；λ=0 = 纯最短测地。
   <b>λ 是显式旋钮，不是藏起来的超参。</b><br><br>
   <b>三种补全</b>（可现场对比）<br>
   最短：只按面心距离接驳，容易抄近路穿过正面。绕背：偏好背对相机一侧。
   沿画线平面（默认）：从点 PCA 拟合平面并惩罚偏离，不共面时（残差 &gt; 6 mm）自动退化。<br><br>
   <b>闭环判据</b><br>
   删掉割线面带后，面图必须<b>恰好断成两大块</b>。只画正面半段时通常仍是 1 块，
   这就是要 agent 补全的原因。<b>闭环成立 ≠ 缝位置对。</b><br><br>
   <b>导出后做什么</b><br>
   JSON(v2) 可直接跑 <code>split_from_drawing.py my_seam.json --cap fan</code>；
   想再消除面心锯齿，先跑 <code>refine_seam.py my_seam.json</code> 得 <code>*_refined.json</code> 再切。<br><br>
   <b>口径</b><br>
   不加载 cut_cost / 不预测语义 / 不自动找接缝。补全只用「面心几何距离 + 弦引导 + 避开已画面」，
   割线来自你的设计意图，这是工具而不是模型。
  </div>
  <div class="warnbox">灰虚线（两点直线）只是示意，<b>后台切的是黄色表面路径</b>。
   平滑只改形状、不改设计意图；平滑后必须重跑闭环判据。</div>
 </div>
 <div id="main"><canvas id="cv"></canvas>
  <div id="hud"></div>
  <div id="tip">单击落点 · 再单击成段 · 右键旋转<br>
   <span style="color:#ffd646">黄 = 表面路径 ·</span>
   <span style="color:#b48cf2">紫 = 弧度手柄 ·</span>
   <span style="color:#50cdeb">青虚线 = agent 补全</span></div>
 </div>
</div>
<script type="module">
__THREE__
/* ==================== 应用层 ==================== */
const DATA = __DATA__;
const Q = DATA.Q, NF = DATA.nf, NE = DATA.ne;
function dec(s){const b=atob(s),u=new Uint8Array(b.length);
 for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return u;}
function b64f32i16(s){const q=new Int16Array(dec(s).buffer),f=new Float32Array(q.length);
 for(let i=0;i<q.length;i++)f[i]=q[i]/Q;return f;}
const POS = b64f32i16("__B64P__");
const ADJ = new Uint32Array(dec("__B64ADJ__").buffer);
const NRMQ = new Int8Array(dec("__B64NRM__").buffer);
const LAB = dec("__B64LAB__");
const EMID = b64f32i16("__B64EVMID__");   // 对偶边 → 共享网格边中点（NE×3）
const CEN = new Float32Array(NF*3);
for(let f=0;f<NF;f++){const o=9*f;
 CEN[3*f]=(POS[o]+POS[o+3]+POS[o+6])/3;
 CEN[3*f+1]=(POS[o+1]+POS[o+4]+POS[o+7])/3;
 CEN[3*f+2]=(POS[o+2]+POS[o+5]+POS[o+8])/3;}

/* ---- 对偶图 CSR ---- */
const OFF = new Uint32Array(NF+1);
for(let e=0;e<NE;e++){OFF[ADJ[2*e]+1]++;OFF[ADJ[2*e+1]+1]++;}
for(let f=0;f<NF;f++)OFF[f+1]+=OFF[f];
const NBR = new Uint32Array(2*NE), EID = new Uint32Array(2*NE);
const WGT = new Float32Array(2*NE);
{const cur=OFF.slice(0,NF);
 for(let e=0;e<NE;e++){
  const a=ADJ[2*e],b=ADJ[2*e+1];
  const dx=CEN[3*a]-CEN[3*b],dy=CEN[3*a+1]-CEN[3*b+1],dz=CEN[3*a+2]-CEN[3*b+2];
  const w=Math.sqrt(dx*dx+dy*dy+dz*dz)+0.05;
  let p=cur[a]++;NBR[p]=b;EID[p]=e;WGT[p]=w;
  p=cur[b]++;NBR[p]=a;EID[p]=e;WGT[p]=w;}}
const PAIR = new Map();
for(let e=0;e<NE;e++){const a=ADJ[2*e],b=ADJ[2*e+1];
 PAIR.set(a<b?a*NF+b:b*NF+a,e);}
function edgeOf(a,b){if(a===b)return -1;const k=a<b?a*NF+b:b*NF+a;
 return PAIR.has(k)?PAIR.get(k):-1;}

/* ---- three 场景（Z-up） ---- */
const cv=document.getElementById("cv");
const renderer=new WebGLRenderer({canvas:cv,antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,2));
const scene=new Scene(); scene.background=new Color(0x14161c);
const camera=new PerspectiveCamera(38,1,0.5,2000); camera.up.set(0,0,1);
const C=new Vector3(...DATA.center);
let theta=-1.05,phi=1.32,rad=205,tgt=C.clone();
function updCam(){camera.position.set(
 tgt.x+rad*Math.sin(phi)*Math.cos(theta),
 tgt.y+rad*Math.sin(phi)*Math.sin(theta),
 tgt.z+rad*Math.cos(phi));camera.lookAt(tgt);camera.updateMatrixWorld();}
scene.add(new AmbientLight(0xffffff,1.15));
const dl=new DirectionalLight(0xffffff,1.5);dl.position.set(90,-120,180);scene.add(dl);
const dl2=new DirectionalLight(0x88aaff,.55);dl2.position.set(-120,80,20);scene.add(dl2);

const geo=new BufferGeometry();
geo.setAttribute("position",new BufferAttribute(new Float32Array(POS),3));
const COL=new Uint8Array(NF*9);
const cattr=new BufferAttribute(COL,3,true);cattr.setUsage(DynamicDrawUsage);
geo.setAttribute("color",cattr);
geo.computeVertexNormals();
const mat=new MeshLambertMaterial({vertexColors:true,side:DoubleSide});
const mesh=new Mesh(geo,mat);scene.add(mesh);
const BASE=[0.60,0.63,0.69];
const PAL=[[.87,.60,.25],[.96,.72,.20],[.42,.75,.48],[.55,.45,.85],[.55,.45,.85],
 [.72,.75,.80],[.35,.62,.80],[.88,.50,.35],[.45,.75,.55],[.82,.72,.35],
 [.55,.42,.82],[.32,.55,.82],[.30,.62,.65],[.85,.50,.65]];
function recolor(groups,band,garr){
 if(groups===-2){
  for(let f=0;f<NF;f++){
   let c=garr[f]===1?[.32,.68,.82]:(garr[f]===2?[.92,.50,.30]:[.30,.32,.38]);
   const r=Math.round(c[0]*255),gg=Math.round(c[1]*255),b=Math.round(c[2]*255);
   for(let v=0;v<3;v++){const o=9*f+3*v;COL[o]=r;COL[o+1]=gg;COL[o+2]=b;}}
  cattr.needsUpdate=true;return;}
 const showParts=document.getElementById("cbParts").checked;
 for(let f=0;f<NF;f++){
  let c=BASE;
  if(showParts){const p=PAL[LAB[f]]||BASE;c=[.30+p[0]*.52,.30+p[1]*.52,.30+p[2]*.52];}
  if(band&&band[f])c=[.95,.82,.28];
  if(groups===0&&!band)c=[.35+.25*p0(f),.45+.20*p0(f),.62];
  if(groups===1&&!band)c=[.90,.48,.30];
  if(groups===2&&!band)c=[.30,.72,.78];
  const r=Math.round(c[0]*255),g=Math.round(c[1]*255),b=Math.round(c[2]*255);
  for(let v=0;v<3;v++){const o=9*f+3*v;COL[o]=r;COL[o+1]=g;COL[o+2]=b;}}
 cattr.needsUpdate=true;}
function p0(f){return ((f*2654435761)>>>0)/4294967296*0.35;}
recolor(-1,null);

/* ---- 图层 ---- */
function mkLine(color,dashed,width){
 const g=new BufferGeometry();g.setAttribute("position",new BufferAttribute(new Float32Array(0),3));
 const mt=dashed?new LineDashedMaterial({color,dashSize:1.8,gapSize:1.3,linewidth:width||1,
   depthTest:false}):new LineBasicMaterial({color,linewidth:width||1,depthTest:false});
 const o=new Line(g,mt);o.renderOrder=10;scene.add(o);return o;}
function mkPts(color,size){
 const g=new BufferGeometry();g.setAttribute("position",new BufferAttribute(new Float32Array(0),3));
 const mt=new PointsMaterial({color,size:size||7,sizeAttenuation:false,depthTest:false});
 const o=new Points(g,mt);o.renderOrder=12;scene.add(o);return o;}
const Luser   = mkLine(0xffd646,false,2);   // 表面路径（真值，后台切它）
const Lrubber = mkLine(0x9aa3b5,true,1);    // 两点空间直线（橡皮筋，仅示意）
const Lpreview= mkLine(0xffa657,false,1);   // 预览的表面路径
const Lchord  = mkLine(0x66707f,true,1);    // 已提交段的两点直线（可选对照）
const Lback   = mkLine(0x50cdeb,true,1);    // agent 绕背补全
const Ldemo   = mkLine(0x66d79a,false,1);   // 真值环
const Panchor = mkPts(0xffffff,7);
const Phandle = mkPts(0xb48cf2,10);
function setPts(o,pts,close){
 const n=pts.length+(close?1:0);
 const a=new Float32Array(Math.max(0,n)*3);
 for(let i=0;i<pts.length;i++){a[3*i]=pts[i][0];a[3*i+1]=pts[i][1];a[3*i+2]=pts[i][2];}
 if(close&&pts.length){a[3*(n-1)]=pts[0][0];a[3*(n-1)+1]=pts[0][1];a[3*(n-1)+2]=pts[0][2];}
 o.geometry.dispose();
 const g=new BufferGeometry();g.setAttribute("position",new BufferAttribute(a,3));o.geometry=g;
 if(o.material.isLineDashedMaterial)o.computeLineDistances();
 o.visible=n>1;}
function setCloud(o,pts){
 const a=new Float32Array(pts.length*3);
 for(let i=0;i<pts.length;i++){a[3*i]=pts[i][0];a[3*i+1]=pts[i][1];a[3*i+2]=pts[i][2];}
 o.geometry.dispose();
 const g=new BufferGeometry();g.setAttribute("position",new BufferAttribute(a,3));o.geometry=g;
 o.visible=pts.length>0;}

/* ---- 几何小工具 ---- */
function distPtSeg(x,y,z,a,b){
 const ux=b[0]-a[0],uy=b[1]-a[1],uz=b[2]-a[2];
 const l2=ux*ux+uy*uy+uz*uz;
 let t=l2>1e-12?((x-a[0])*ux+(y-a[1])*uy+(z-a[2])*uz)/l2:0;
 t=t<0?0:(t>1?1:t);
 const dx=x-(a[0]+t*ux),dy=y-(a[1]+t*uy),dz=z-(a[2]+t*uz);
 return Math.sqrt(dx*dx+dy*dy+dz*dz);}
function guideDist(x,y,z,g){
 let dmin=Infinity;
 for(let i=0;i<g.pts.length-1;i++){
  const d=distPtSeg(x,y,z,g.pts[i],g.pts[i+1]);
  if(d<dmin)dmin=d;}
 return dmin;}
function turningAngle(pts,close){
 if(pts.length<3)return 0;
 const n=pts.length;let s=0;
 const lim=close?n:n-1;
 for(let i=1;i<lim;i++){
  const p=pts[(i-1+n)%n],c=pts[i%n],q=pts[(i+1)%n];
  const ax=c[0]-p[0],ay=c[1]-p[1],az=c[2]-p[2];
  const bx=q[0]-c[0],by=q[1]-c[1],bz=q[2]-c[2];
  const la=Math.hypot(ax,ay,az),lb=Math.hypot(bx,by,bz);
  if(la<1e-6||lb<1e-6)continue;
  let co=(ax*bx+ay*by+az*bz)/(la*lb);
  co=Math.max(-1,Math.min(1,co));
  s+=Math.acos(co)*180/Math.PI;}
 return s;}
/* 面序列 → 表面点序列。
   edgemid：相邻两面共享边的中点（真正在网格表面上，比面心连续）；
   centroid：面心（v1 口径，作为对照）。只影响可视化/平滑输入，不影响 faces 面带。 */
let ptMode="edgemid";
function pathPoints(faces,A,B){
 const out=[A];
 for(let k=0;k<faces.length-1;k++){
  const e=edgeOf(faces[k],faces[k+1]);
  if(ptMode==="edgemid"&&e>=0)out.push([EMID[3*e],EMID[3*e+1],EMID[3*e+2]]);
  else{const f=faces[k+1];out.push([CEN[3*f],CEN[3*f+1],CEN[3*f+2]]);}}
 out.push(B);return out;}

/* ---- 最小堆 + 弦引导加权 Dijkstra（面对偶图，早停，缓冲区按 stamp 复用） ---- */
class Heap{constructor(){this.a=[];}
 push(k,v){const a=this.a;a.push([k,v]);let i=a.length-1;
  while(i>0){const p=(i-1)>>1;if(a[p][0]<=a[i][0])break;[a[p],a[i]]=[a[i],a[p]];i=p;}}
 pop(){const a=this.a,top=a[0],last=a.pop();
  if(a.length){a[0]=last;let i=0;
   for(;;){const l=2*i+1,r=l+1;let s=i;
    if(l<a.length&&a[l][0]<a[s][0])s=l;if(r<a.length&&a[r][0]<a[s][0])s=r;
    if(s===i)break;[a[s],a[i]]=[a[i],a[s]];i=s;}}
  return top;}
 get size(){return this.a.length;}}
const DG=new Float64Array(NF),PG=new Int32Array(NF),SG=new Int32Array(NF),VG=new Int32Array(NF);
let GST=0,lastExpand=0;
function geoPath(fa,fb,guide,lam,maxExpand){
 if(fa<0||fb<0)return [];
 if(fa===fb)return [fa];
 GST++;const st=GST,H=new Heap(),cap=maxExpand||8000;
 SG[fb]=st;DG[fb]=0;PG[fb]=-1;H.push(0,fb);
 let expanded=0,found=false;
 while(H.size&&expanded<cap){
  const top=H.pop(),d=top[0],f=top[1];
  if(VG[f]===st)continue;VG[f]=st;expanded++;
  if(f===fa){found=true;break;}
  for(let p=OFF[f];p<OFF[f+1];p++){
   const g=NBR[p];if(VG[g]===st)continue;
   let w=WGT[p];
   if(guide&&lam>0)w*=1+lam*guideDist(CEN[3*g],CEN[3*g+1],CEN[3*g+2],guide)/(guide.L||1);
   const nd=d+w;
   if(SG[g]!==st||nd<DG[g]){SG[g]=st;DG[g]=nd;PG[g]=f;H.push(nd,g);}}}
 lastExpand=expanded;
 if(!found||VG[fa]!==st)return [];
 const out=[];let x=fa;
 while(x!==fb&&x>=0){out.push(x);x=PG[x];if(out.length>NF)return [];}
 out.push(fb);return out;}

/* ---- 投影回表面：沿 ±n 双向射线，取离目标最近的交点 ---- */
const ray2=new Raycaster();
function projectToSurface(p0,n){
 const R=80;let best=null,bd=1e9;
 for(const sgn of [1,-1]){
  const o=new Vector3(p0[0]+sgn*n[0]*R,p0[1]+sgn*n[1]*R,p0[2]+sgn*n[2]*R);
  const dir=new Vector3(-sgn*n[0],-sgn*n[1],-sgn*n[2]).normalize();
  ray2.set(o,dir);ray2.far=R*2.2;
  const h=ray2.intersectObject(mesh,false);
  if(h.length){const q=h[0].point,d=Math.hypot(q.x-p0[0],q.y-p0[1],q.z-p0[2]);
   if(d<bd){bd=d;best={p:[q.x,q.y,q.z],f:h[0].faceIndex};}}}
 return (best&&bd<40)?best:null;}

/* ---- 交互状态：anchors / segments / pending ---- */
let anchors=[],segs=[],closed=false,pending=null,selSeg=-1;
let legacyUserFaces=null,legacyUserPts=null,demoMode="";
let rotating=false,panning=false,adjusting=-1;
let lastX=0,lastY=0,lastHover=0;
let completion=[],loop=[],band=null,groups=null,splitMode=-1;
let closeMode=2,bandWidth=1,explode=0,planeInfo=null;
let guideLambda=1.2;
const BULGE_K=0.60;
const ray=new Raycaster(),ndc=new Vector2(),hray=new Raycaster();
hray.params.Points.threshold=2.2;

function pickS(ev){
 const r=cv.getBoundingClientRect();
 ndc.set((ev.clientX-r.left)/r.width*2-1,-((ev.clientY-r.top)/r.height*2-1));
 ray.setFromCamera(ndc,camera);
 const h=ray.intersectObject(mesh,false);
 if(!h.length)return null;
 const f=h[0].faceIndex;
 return {p:[h[0].point.x,h[0].point.y,h[0].point.z],f:f,
         n:[NRMQ[9*f]/127,NRMQ[9*f+1]/127,NRMQ[9*f+2]/127]};}
function segCount(){return closed?anchors.length:Math.max(0,anchors.length-1);}
function rebuildAll(){
 const old=segs.slice(),n=segCount();
 segs=new Array(n);
 for(let i=0;i<n;i++)segs[i]=old[i]||{bulge:0};
 for(let i=0;i<n;i++)buildSeg(i);}
function buildSeg(i){
 if(i<0||i>=segCount())return;
 const a=anchors[i],b=anchors[(i+1)%anchors.length];
 const A=a.p,B=b.p;
 const dx=B[0]-A[0],dy=B[1]-A[1],dz=B[2]-A[2];
 const L=Math.hypot(dx,dy,dz);
 if(L<1e-4){segs[i]={a:i,b:(i+1)%anchors.length,bulge:0,faces:[a.f],pts:[A],
   handle:A,chord_len:0,geo_len:0,max_dev_mm:0,guide_lambda:guideLambda,
   proj_ok:false,side:[1,0,0],mid:A,nrm:a.n};return;}
 let n=[a.n[0]+b.n[0],a.n[1]+b.n[1],a.n[2]+b.n[2]];
 let nl=Math.hypot(n[0],n[1],n[2]);
 n=nl<1e-6?[0,0,1]:[n[0]/nl,n[1]/nl,n[2]/nl];
 const d=[dx/L,dy/L,dz/L];
 let s=[n[1]*d[2]-n[2]*d[1],n[2]*d[0]-n[0]*d[2],n[0]*d[1]-n[1]*d[0]];
 let sl=Math.hypot(s[0],s[1],s[2]);
 if(sl<1e-6){
  s=Math.abs(d[2])>0.9?[0,1,0]:[0,0,1];
  const dot=s[0]*d[0]+s[1]*d[1]+s[2]*d[2];
  s=[s[0]-dot*d[0],s[1]-dot*d[1],s[2]-dot*d[2]];
  sl=Math.hypot(s[0],s[1],s[2])||1;}
 s=[s[0]/sl,s[1]/sl,s[2]/sl];
 const M=[(A[0]+B[0])/2,(A[1]+B[1])/2,(A[2]+B[2])/2];
 const bulge=segs[i]?segs[i].bulge:0;
 const off=bulge*L*BULGE_K;
 let H=null,hf=-1,projOK=false;
 if(Math.abs(off)>1e-4){
  const H0=[M[0]+s[0]*off,M[1]+s[1]*off,M[2]+s[2]*off];
  const pr=projectToSurface(H0,n);
  if(pr){H=pr.p;hf=pr.f;projOK=true;}}
 let faces,pts;
 if(H&&hf>=0){
  const L1=Math.hypot(H[0]-A[0],H[1]-A[1],H[2]-A[2]);
  const L2=Math.hypot(B[0]-H[0],B[1]-H[1],B[2]-H[2]);
  const p1=geoPath(a.f,hf,{pts:[A,H],L:L1},guideLambda);
  const p2=geoPath(hf,b.f,{pts:[H,B],L:L2},guideLambda);
  const q1=p1.length?p1:[a.f,hf],q2=p2.length?p2:[hf,b.f];
  faces=q1.concat(q2.slice(1));
  pts=pathPoints(q1,A,H).concat(pathPoints(q2,H,B).slice(1));
 }else{
  const fp=geoPath(a.f,b.f,{pts:[A,B],L:L},guideLambda);
  faces=fp.length?fp:[a.f,b.f];
  pts=pathPoints(faces,A,B);}
 if(faces.length<2){faces=[a.f,b.f];pts=[A,B];}
 let geoLen=0,maxDev=0;
 for(let k=1;k<pts.length;k++){
  const p=pts[k],q=pts[k-1];
  geoLen+=Math.hypot(p[0]-q[0],p[1]-q[1],p[2]-q[2]);}
 for(const p of pts)maxDev=Math.max(maxDev,distPtSeg(p[0],p[1],p[2],A,B));
 segs[i]={a:i,b:(i+1)%anchors.length,bulge:bulge,faces:faces,pts:pts,handle:H||M,
  chord_len:L,geo_len:geoLen,max_dev_mm:maxDev,guide_lambda:guideLambda,
  proj_ok:projOK,side:s,mid:M,nrm:n};}

function userFaces(){
 if(legacyUserFaces)return legacyUserFaces.slice();
 const out=[];
 for(const s of segs)for(const f of s.faces){
  if(!out.length||out[out.length-1]!==f)out.push(f);}
 return out;}
function userPts(){
 if(legacyUserPts)return legacyUserPts.slice();
 const out=[];
 for(const s of segs)for(const p of s.pts){
  if(out.length){const q=out[out.length-1];
   if(Math.abs(q[0]-p[0])+Math.abs(q[1]-p[1])+Math.abs(q[2]-p[2])<1e-6)continue;}
  out.push(p);}
 return out;}
function chordPts(){
 if(legacyUserPts)return [];
 const out=[];
 for(const s of segs){
  if(!out.length)out.push(anchors[s.a].p);
  out.push(anchors[s.b].p);}
 return out;}

function commitAnchor(h){
 legacyUserFaces=null;legacyUserPts=null;demoMode="";Ldemo.visible=false;
 if(closed){anchors=[];segs=[];closed=false;selSeg=-1;}
 if(anchors.length>=3){
  const a0=anchors[0].p;
  const near=Math.hypot(h.p[0]-a0[0],h.p[1]-a0[1],h.p[2]-a0[2]);
  if(near<3.0){closed=true;rebuildAll();refresh(true);return;}}
 const dir=camera.position.clone().sub(tgt).normalize();
 anchors.push({p:h.p,f:h.f,n:h.n,dir:[dir.x,dir.y,dir.z]});
 rebuildAll();restorePos();splitMode=-1;recolor(-1,null);refresh(true);}
function closeLoop(){
 if(anchors.length<3||closed)return;
 closed=true;rebuildAll();restorePos();splitMode=-1;recolor(-1,null);refresh(true);}

/* ---- 事件 ---- */
cv.addEventListener("contextmenu",e=>e.preventDefault());
cv.addEventListener("pointerdown",e=>{
 if(e.button===2){rotating=true;lastX=e.clientX;lastY=e.clientY;cv.setPointerCapture(e.pointerId);return;}
 if(e.button===1){panning=true;lastX=e.clientX;lastY=e.clientY;cv.setPointerCapture(e.pointerId);return;}
 if(e.button!==0)return;
 const r=cv.getBoundingClientRect();
 ndc.set((e.clientX-r.left)/r.width*2-1,-((e.clientY-r.top)/r.height*2-1));
 hray.setFromCamera(ndc,camera);
 const hh=hray.intersectObject(Phandle,false);
 if(hh.length&&segs.length){
  adjusting=hh[0].index;selSeg=adjusting;
  document.getElementById("rBulge").value=segs[adjusting].bulge.toFixed(2);
  document.getElementById("vBulge").textContent=segs[adjusting].bulge.toFixed(2);
  document.getElementById("vSeg").textContent=`第 ${adjusting+1} 段`;
  cv.setPointerCapture(e.pointerId);return;}
 const h=pickS(e);
 if(h)commitAnchor(h);});
cv.addEventListener("pointermove",e=>{
 if(rotating){theta+=(e.clientX-lastX)*0.006;phi=Math.max(.06,Math.min(Math.PI-.06,phi-(e.clientY-lastY)*0.006));
  lastX=e.clientX;lastY=e.clientY;updCam();return;}
 if(panning){const s=rad*0.0016;
  const right=new Vector3(-Math.sin(theta),Math.cos(theta),0),up=new Vector3(0,0,1);
  tgt.addScaledVector(right,-(e.clientX-lastX)*s).addScaledVector(up,(e.clientY-lastY)*s);
  lastX=e.clientX;lastY=e.clientY;updCam();return;}
 if(adjusting>=0&&segs[adjusting]){
  const sg=segs[adjusting],r=cv.getBoundingClientRect();
  ndc.set((e.clientX-r.left)/r.width*2-1,-((e.clientY-r.top)/r.height*2-1));
  hray.setFromCamera(ndc,camera);
  const pl=new Plane().setFromNormalAndCoplanarPoint(
   new Vector3(...sg.nrm),new Vector3(...sg.handle));
  const q=new Vector3();
  if(hray.ray.intersectPlane(pl,q)){
   const v=(q.x-sg.mid[0])*sg.side[0]+(q.y-sg.mid[1])*sg.side[1]+(q.z-sg.mid[2])*sg.side[2];
   const bl=Math.max(-1,Math.min(1,v/(sg.chord_len*BULGE_K)));
   segs[adjusting].bulge=bl;buildSeg(adjusting);
   document.getElementById("rBulge").value=bl.toFixed(2);
   document.getElementById("vBulge").textContent=bl.toFixed(2);
   refresh(false);}
  return;}
 const now=performance.now();if(now-lastHover<70)return;lastHover=now;
 pending=pickS(e);refresh(false);});
cv.addEventListener("pointerup",e=>{
 if(adjusting>=0){adjusting=-1;refresh(true);}
 rotating=false;panning=false;});
cv.addEventListener("wheel",e=>{e.preventDefault();rad=Math.max(45,Math.min(700,rad*(1+e.deltaY*0.0011)));updCam();},{passive:false});
addEventListener("keydown",e=>{
 if(e.key==="Enter"){e.preventDefault();closeLoop();}
 else if(e.key==="Escape"){selSeg=-1;pending=null;refresh(false);}
 else if((e.ctrlKey&&e.key.toLowerCase()==="z")||e.key==="Backspace"){
  e.preventDefault();document.getElementById("bUndo").click();}});

/* ---- 平面拟合（PCA，两次幂迭代 + deflation） ---- */
function eigMax(C,seed){
 let v=seed.slice();
 for(let it=0;it<80;it++){
  const u=[C[0][0]*v[0]+C[0][1]*v[1]+C[0][2]*v[2],
           C[1][0]*v[0]+C[1][1]*v[1]+C[1][2]*v[2],
           C[2][0]*v[0]+C[2][1]*v[1]+C[2][2]*v[2]];
  const L=Math.hypot(u[0],u[1],u[2]);if(L<1e-12)return null;
  v=[u[0]/L,u[1]/L,u[2]/L];}
 return v;}
function fitPlane(){
 const pts=userPts();const n=pts.length;if(n<4)return null;
 let mx=0,my=0,mz=0;for(const p of pts){mx+=p[0];my+=p[1];mz+=p[2];}
 mx/=n;my/=n;mz/=n;
 let xx=0,xy=0,xz=0,yy=0,yz=0,zz=0;
 for(const p of pts){const a=p[0]-mx,b=p[1]-my,c=p[2]-mz;
  xx+=a*a;xy+=a*b;xz+=a*c;yy+=b*b;yz+=b*c;zz+=c*c;}
 const C=[[xx/n,xy/n,xz/n],[xy/n,yy/n,yz/n],[xz/n,yz/n,zz/n]];
 const v1=eigMax(C,[1,.37,.71]);if(!v1)return null;
 const c1=[C[0][0]*v1[0]+C[0][1]*v1[1]+C[0][2]*v1[2],
           C[1][0]*v1[0]+C[1][1]*v1[1]+C[1][2]*v1[2],
           C[2][0]*v1[0]+C[2][1]*v1[1]+C[2][2]*v1[2]];
 const l1=v1[0]*c1[0]+v1[1]*c1[1]+v1[2]*c1[2];
 const C2=C.map((r,i)=>r.map((v,j)=>v-l1*v1[i]*v1[j]));
 let v2=eigMax(C2,[.23,1,.61]);if(!v2)return null;
 const d=v2[0]*v1[0]+v2[1]*v1[1]+v2[2]*v1[2];
 let w=[v2[0]-d*v1[0],v2[1]-d*v1[1],v2[2]-d*v1[2]];
 const wl=Math.hypot(w[0],w[1],w[2]);if(wl<1e-9)return null;
 w=[w[0]/wl,w[1]/wl,w[2]/wl];
 const nrm=[v1[1]*w[2]-v1[2]*w[1],v1[2]*w[0]-v1[0]*w[2],v1[0]*w[1]-v1[1]*w[0]];
 let rms=0;for(const p of pts){
  const a=p[0]-mx,b=p[1]-my,c=p[2]-mz;
  const dd=a*nrm[0]+b*nrm[1]+c*nrm[2];rms+=dd*dd;}
 return {M:[mx,my,mz],n:nrm,rms:Math.sqrt(rms/n),npts:n};}

/* ---- 绕背补全（v1 口径，未改：保证实测数字可比） ---- */
function complete(user,mode){
 if(user.length<3)return [];
 const s=user[0],t=user[user.length-1];
 const forbid=new Uint8Array(NF),near=new Uint8Array(NF);
 for(let i=1;i<user.length-1;i++)forbid[user[i]]=1;
 forbid[s]=0;forbid[t]=0;
 for(const f of user)for(let p=OFF[f];p<OFF[f+1];p++)near[NBR[p]]=1;
 let mx=0,my=0,mz=0;for(const f of user){mx+=CEN[3*f];my+=CEN[3*f+1];mz+=CEN[3*f+2];}
 mx/=user.length;my/=user.length;mz/=user.length;
 let fx=0,fy=0,fz=0;
 if(anchors.length){for(const a of anchors){fx+=a.dir[0];fy+=a.dir[1];fz+=a.dir[2];}}
 else{const v=camera.position.clone().sub(tgt).normalize();fx=v.x;fy=v.y;fz=v.z;}
 const fl=Math.hypot(fx,fy,fz)||1;fx/=fl;fy/=fl;fz/=fl;
 const PL=mode===2?fitPlane():null;
 const usePlane=!!PL&&PL.rms<6.0;
 planeInfo=PL?{rms:PL.rms,active:usePlane,npts:PL.npts}:null;
 const D=new Float64Array(NF).fill(Infinity),P=new Int32Array(NF).fill(-1);
 const VIS=new Uint8Array(NF),H=new Heap();D[t]=0;H.push(0,t);
 while(H.size){
  const [d,f]=H.pop();if(VIS[f])continue;VIS[f]=1;
  if(f===s)break;
  for(let p=OFF[f];p<OFF[f+1];p++){
   const g=NBR[p];if(forbid[g])continue;
   let w=WGT[p]*(1+1.6*near[g]);
   if(mode===1){
    const vx=CEN[3*g]-mx,vy=CEN[3*g+1]-my,vz=CEN[3*g+2]-mz;
    const dot=(vx*fx+vy*fy+vz*fz)/(Math.hypot(vx,vy,vz)+1e-6);
    if(dot<-0.15)w*=0.55;else if(dot>0.25)w*=1.5;}
   if(usePlane){
    const vx=CEN[3*g]-PL.M[0],vy=CEN[3*g+1]-PL.M[1],vz=CEN[3*g+2]-PL.M[2];
    const off=Math.abs(vx*PL.n[0]+vy*PL.n[1]+vz*PL.n[2]);
    w*=1+2.5*Math.min(off,15)/3;}
   const nd=d+w;
   if(nd<D[g]){D[g]=nd;P[g]=f;H.push(nd,g);}}}
 if(P[s]<0)return [];
 const out=[];let x=s;while(x!==t&&x>=0){out.push(x);x=P[x];if(out.length>NF)return [];}
 out.reverse();return out;}

/* ---- 面带 → BFS 分块（同 v1 / 同后台口径） ---- */
function splitByBand(loopFaces){
 const bw=bandWidth,bd=new Uint8Array(NF);
 for(const f of loopFaces)bd[f]=1;
 if(bw>1){let frontier=loopFaces.slice();
  for(let it=1;it<bw;it++){const nx=[];
   for(const f of frontier)for(let p=OFF[f];p<OFF[f+1];p++){
    const g=NBR[p];if(!bd[g]){bd[g]=1;nx.push(g);}}
   frontier=nx;}}
 const lab=new Int32Array(NF).fill(-1),comps=[],q=new Int32Array(NF);
 for(let f=0;f<NF;f++){
  if(bd[f]||lab[f]>=0)continue;
  const id=comps.length;let h=0,t=0;q[t++]=f;lab[f]=id;
  while(h<t){const a=q[h++];
   for(let p=OFF[a];p<OFF[a+1];p++){const g=NBR[p];
    if(bd[g]||lab[g]>=0)continue;lab[g]=id;q[t++]=g;}}
  comps.push(t);}
 const snap=lab.slice(),votes=new Map();
 for(const f of loopFaces){
  if(votes.has(f))continue;
  const cnt=new Map();for(let p=OFF[f];p<OFF[f+1];p++){
   const g=NBR[p];if(snap[g]>=0)cnt.set(snap[g],(cnt.get(snap[g])||0)+1);}
  let best=-1,bv=0;for(const [k,v] of cnt)if(v>bv){bv=v;best=k;}
  votes.set(f,best);}
 for(const [f,best] of votes)lab[f]=best;
 const sizes=new Array(comps.length).fill(0);
 for(let f=0;f<NF;f++)if(lab[f]>=0)sizes[lab[f]]++;
 const order=[...sizes.keys()].sort((a,b)=>sizes[b]-sizes[a]);
 return {lab,comps:sizes,order,band:bd};}

/* ---- 刷新 ---- */
function refresh(recompute){
 const user=userFaces(),up=userPts();
 setPts(Luser,up,closed&&!legacyUserPts);
 setCloud(Panchor,anchors.map(a=>a.p));
 setCloud(Phandle,segs.map(s=>s.handle));
 Phandle.material.color.setHex(0xb48cf2);
 const showChord=document.getElementById("cbChord").checked;
 setPts(Lchord,showChord?chordPts():[],false);
 // 橡皮筋：灰虚线 = 两点空间直线；橙线 = 预览的表面测地路径
 if(pending&&anchors.length&&!closed&&!legacyUserFaces){
  const last=anchors[anchors.length-1];
  setPts(Lrubber,[last.p,pending.p],false);
  const L=Math.hypot(pending.p[0]-last.p[0],pending.p[1]-last.p[1],pending.p[2]-last.p[2]);
  const fp=geoPath(last.f,pending.f,{pts:[last.p,pending.p],L:L},guideLambda,6000);
  const pv=pathPoints(fp.length?fp:[last.f,pending.f],last.p,pending.p);
  setPts(Lpreview,pv,false);
 }else{setPts(Lrubber,[],false);setPts(Lpreview,[],false);}
 const tChord=segs.reduce((s,x)=>s+x.chord_len,0);
 const tGeo=segs.reduce((s,x)=>s+x.geo_len,0);
 const turn=turningAngle(up,closed&&!legacyUserPts);
 document.getElementById("hud").innerHTML=
  `<b>新模型 LOD 89,954 面 · 134,911 对偶边</b><br>毫米口径（源 STL ×100）· 高 101.18 mm · Z-up<br>`+
  `相机 θ=${theta.toFixed(2)} φ=${phi.toFixed(2)} r=${rad.toFixed(0)}<br>`+
  `锚点 ${anchors.length} · 段 ${segs.length}${closed?" · 已闭合":""}`+
  (pending?`<br><span style="color:#ffa657">预览：展开 ${lastExpand} 面</span>`:"");
 if(recompute===false)return;
 completion=(!closed&&user.length>=3)?complete(user,closeMode):[];
 loop=user.concat(completion);
 const cp=[];for(const f of completion){
  const n=[NRMQ[9*f]/127,NRMQ[9*f+1]/127,NRMQ[9*f+2]/127];
  cp.push([CEN[3*f]+n[0]*0.5,CEN[3*f+1]+n[1]*0.5,CEN[3*f+2]+n[2]*0.5]);}
 if(user.length&&cp.length)cp.unshift([CEN[3*user[user.length-1]],
   CEN[3*user[user.length-1]+1],CEN[3*user[user.length-1]+2]]);
 setPts(Lback,cp,false);
 Lback.visible=document.getElementById("cbLoop").checked&&cp.length>1;
 let res=null,nBig=0;
 if(loop.length>=4){res=splitByBand(loop);
  nBig=res.order.filter(i=>res.comps[i]>NF*0.01).length;}
 document.getElementById("stats").innerHTML=
  `<div class="kv"><span>锚点 / 段</span><b>${anchors.length} / ${segs.length}${closed?" (闭合)":""}</b></div>`+
  `<div class="kv"><span>你画的面</span><b>${user.length}</b></div>`+
  `<div class="kv"><span>弦长 → 测地长</span><b>${tChord.toFixed(1)} → ${tGeo.toFixed(1)} mm</b></div>`+
  `<div class="kv"><span>转折角总和</span><b>${turn.toFixed(0)}°</b></div>`+
  `<div class="kv"><span>弦引导 λ</span><b>${guideLambda.toFixed(1)}</b></div>`+
  (planeInfo?`<div class="kv"><span>画线平面残差</span><b>${planeInfo.rms.toFixed(2)} mm `+
   `${planeInfo.active?"✓ 启用":"× 退化"}</b></div>`:"")+
  `<div class="kv"><span>agent 补全面</span><b>${completion.length}</b></div>`+
  `<div class="kv"><span>闭环面带总长</span><b>${loop.length}</b></div>`+
  `<div class="kv"><span>删带后连通块</span><b>${res?res.comps.length:"—"}</b></div>`+
  `<div class="kv"><span>大块数（&gt;1% 面）</span><b>${res?nBig:"—"}</b></div>`+
  `<div class="kv"><span>分割状态</span><b style="color:${user.length<3?"#98a0b3":(nBig===2?"#66d79a":"#ffb454")}">`+
  `${user.length<3?"—":(nBig===2?"闭环成立，可切两块":"未闭合 / 分块异常")}</b></div>`;
 const msg=document.getElementById("msg");
 if(user.length<3){msg.className="";msg.textContent="左键单击在模型表面落第一个点，移动鼠标看直线预览，再单击生成一段。";}
 else if(nBig===2){msg.className="ok";msg.textContent=`闭环成立：删掉 ${loop.length} 个面带后面图断成 ${res.comps.length} 块，其中 2 个大块（${res.comps[res.order[0]]} / ${res.comps[res.order[1]]} 面）。点「按画线分割」看爆炸预览。`;}
 else if(nBig===1){msg.className="bad";msg.textContent="删掉面带后仍是 1 块 → 割线没有绕模型一圈。多画几段、按 Enter 闭合，或切到「补全：绕背」。";}
 else {msg.className="bad";msg.textContent=`删带后得到 ${nBig} 个大块 → 割线可能自交或面带过宽。把面带宽度调回 1，或撤销重画。`;}
 if(splitMode>=0&&res)applySplit(res);}

let splitRes=null;
function applySplit(res){
 const A=res.order[0],B=res.order[1];
 const g=new Int32Array(NF);
 for(let f=0;f<NF;f++)g[f]=res.lab[f]===A?1:(res.lab[f]===B?2:0);
 recolor(-2,null,g);
 const pos=new Float32Array(POS);
 for(let f=0;f<NF;f++){
  const d=g[f]===1?-explode/2:(g[f]===2?explode/2:0);
  for(let v=0;v<3;v++)pos[9*f+3*v+2]+=d;}
 geo.attributes.position.array.set(pos);geo.attributes.position.needsUpdate=true;
 splitRes={A,B,lab:Array.from(res.lab),comps:res.comps};}
function restorePos(){geo.attributes.position.array.set(POS);
 geo.attributes.position.needsUpdate=true;}

/* ---- 按钮 ---- */
document.getElementById("bUndo").onclick=()=>{
 legacyUserFaces=null;legacyUserPts=null;demoMode="";Ldemo.visible=false;
 if(closed){closed=false;segs.pop();}
 else if(anchors.length>0){anchors.pop();}
 selSeg=-1;pending=null;rebuildAll();
 restorePos();splitMode=-1;recolor(-1,null);refresh(true);};
document.getElementById("bClear").onclick=()=>{
 anchors=[];segs=[];closed=false;selSeg=-1;pending=null;
 legacyUserFaces=null;legacyUserPts=null;demoMode="";
 Ldemo.visible=false;Lrubber.visible=false;Lpreview.visible=false;Lchord.visible=false;
 restorePos();splitMode=-1;recolor(-1,null);refresh(true);};
document.getElementById("bClose").onclick=closeLoop;
const MODE_BTNS=["bShort","bBack","bPlane"];
function setMode(m){closeMode=m;
 MODE_BTNS.forEach((id,i)=>document.getElementById(id).classList.toggle("on",i===m));
 restorePos();splitMode=-1;recolor(-1,null);refresh(true);}
document.getElementById("bShort").onclick=()=>setMode(0);
document.getElementById("bBack").onclick=()=>setMode(1);
document.getElementById("bPlane").onclick=()=>setMode(2);
document.getElementById("bSplit").onclick=()=>{
 const user=userFaces();loop=user.concat(completion);
 if(loop.length<4)return;
 const res=splitByBand(loop);
 splitMode=1;applySplit(res);
 document.getElementById("rExp").value=25;explode=25;
 document.getElementById("vExp").textContent="25 mm";applySplit(res);};
document.getElementById("bExport").onclick=()=>{
 const user=userFaces(),lp=user.concat(completion);
 const cut=[];for(let i=0;i<lp.length;i++){
  const e=edgeOf(lp[i],lp[(i+1)%lp.length]);if(e>=0)cut.push(e);}
 const up=userPts();
 const payload={schema:"seam_draw/v2",mode:"polyline_segment",
  mesh:"15-新模型画线分割链路/new_model_lod.npz",
  nf:NF,ne:NE,band_width:bandWidth,close_mode:closeMode,plane_fit:planeInfo,
  guide_lambda:guideLambda,bulge_k:BULGE_K,closed:closed,demo_mode:demoMode||null,
  anchors:anchors.map(a=>({point:a.p,face:a.f,normal:a.n})),
  segments:segs.map(s=>({a:s.a,b:s.b,bulge:+s.bulge.toFixed(4),
   guide_lambda:s.guide_lambda,handle:s.handle,faces:s.faces,pts:s.pts,
   chord_len:+s.chord_len.toFixed(4),geo_len:+s.geo_len.toFixed(4),
   max_dev_mm:+s.max_dev_mm.toFixed(4),projection_ok:s.proj_ok})),
  user_faces:user,completion_faces:completion,loop_faces:lp,cut_edges:cut,
  stats:{n_anchors:anchors.length,n_segments:segs.length,
   n_user:user.length,n_completion:completion.length,n_loop:lp.length,n_cut:cut.length,
   total_chord_mm:+segs.reduce((a,s)=>a+s.chord_len,0).toFixed(3),
   total_geo_mm:+segs.reduce((a,s)=>a+s.geo_len,0).toFixed(3),
   turning_angle_deg:+turningAngle(up,closed).toFixed(3),
   max_dev_mm:+(segs.length?Math.max(...segs.map(s=>s.max_dev_mm)):0).toFixed(3)}};
 const blob=new Blob([JSON.stringify(payload)],{type:"application/json"});
 const a=document.createElement("a");a.href=URL.createObjectURL(blob);
 a.download="my_seam.json";a.click();URL.revokeObjectURL(a.href);
 document.getElementById("msg").className="ok";
 document.getElementById("msg").textContent=`已导出 my_seam.json（v2：${anchors.length} 锚点 / ${segs.length} 段 / ${lp.length} 面环）。可直接跑 split_from_drawing.py，或先跑 refine_seam.py 平滑。`;};
document.getElementById("bDemo").onclick=()=>loadDemo("legacy");
document.getElementById("rBulge").oninput=e=>{
 const v=+e.target.value;document.getElementById("vBulge").textContent=v.toFixed(2);
 if(selSeg<0||!segs[selSeg])return;
 segs[selSeg].bulge=v;buildSeg(selSeg);refresh(true);};
document.getElementById("bBulge0").onclick=()=>{
 if(selSeg<0||!segs[selSeg])return;
 segs[selSeg].bulge=0;buildSeg(selSeg);
 document.getElementById("rBulge").value="0";
 document.getElementById("vBulge").textContent="0.00";refresh(true);};
document.getElementById("rLambda").oninput=e=>{
 guideLambda=+e.target.value;
 document.getElementById("vLambda").textContent=guideLambda.toFixed(1)+
  (guideLambda===0?"（纯最短测地）":"（0 = 纯最短测地）");
 if(anchors.length>1){rebuildAll();refresh(true);}};
document.getElementById("rBand").oninput=e=>{bandWidth=+e.target.value;
 document.getElementById("vBand").textContent=bandWidth+" 圈面";restorePos();splitMode=-1;recolor(-1,null);refresh(true);};
document.getElementById("rExp").oninput=e=>{explode=+e.target.value;
 document.getElementById("vExp").textContent=explode+" mm";
 const user=userFaces();if(user.length>=3&&splitMode>=0)applySplit(splitByBand(user.concat(completion)));};
document.getElementById("cbParts").onchange=()=>{if(splitMode<0)recolor(-1,null);};
document.getElementById("cbLoop").onchange=()=>refresh(true);
document.getElementById("cbChord").onchange=()=>refresh(false);
document.getElementById("cbEdgeMid").onchange=e=>{
 ptMode=e.target.checked?"edgemid":"centroid";
 if(anchors.length>1)rebuildAll();refresh(true);};

/* ---- demo：legacy 保数值可比；segment 走 v2 新链路 ---- */
function loadDemo(mode){
 demoMode=mode||"legacy";
 anchors=[];segs=[];closed=false;selSeg=-1;pending=null;
 const d=DATA.demo;
 const dir=[Math.cos(theta),Math.sin(theta),0];
 if(demoMode==="legacy"){
  legacyUserFaces=d.user_faces.slice();legacyUserPts=d.user_points.slice();
  // 锚点只用于显示（不参与段计算），保证 user 面序列与 v1 完全一致
  const step=Math.max(1,Math.floor(d.user_faces.length/10));
  for(let i=0;i<d.user_faces.length;i+=step){
   const f=d.user_faces[i];
   anchors.push({p:d.user_points[i],f:f,
    n:[NRMQ[9*f]/127,NRMQ[9*f+1]/127,NRMQ[9*f+2]/127],dir:dir});}
  rebuildAll();
 }else{
  legacyUserFaces=null;legacyUserPts=null;
  // 12 个锚点全部走「两点定段 + 弦引导测地」，用于新链路自检与视觉对照
  const nA=12;
  for(let j=0;j<nA;j++){
   const i=Math.round(j*(d.user_faces.length-1)/(nA-1));
   const f=d.user_faces[i];
   anchors.push({p:d.user_points[i],f:f,
    n:[NRMQ[9*f]/127,NRMQ[9*f+1]/127,NRMQ[9*f+2]/127],dir:dir});}
  rebuildAll();}
 setPts(Ldemo,d.loop_points,true);Ldemo.visible=true;
 restorePos();splitMode=-1;recolor(-1,null);refresh(true);
 document.getElementById("msg").className="";
 document.getElementById("msg").textContent=demoMode==="legacy"?
  "示例（legacy 口径）：绿环是完整水平切片真值环，黄线是正面一段，青虚线是 agent 绕背补全。三种补全的实测数字与 v1 一致。":
  "示例（线段式）：把同一段轮廓降成 12 个锚点，每段由两点 + 弦引导测地路径生成 —— 对比黄线的顺滑程度与转折角。";}

function resize(){const r=cv.getBoundingClientRect();
 renderer.setSize(r.width,r.height,false);camera.aspect=r.width/r.height;
 camera.updateProjectionMatrix();updCam();}
addEventListener("resize",resize);resize();updCam();
(function loop(){requestAnimationFrame(loop);renderer.render(scene,camera);})();
const QS=new URLSearchParams(location.search);
if(QS.has("demo")||QS.has("split"))loadDemo("legacy");
if(QS.has("v2demo"))loadDemo("segment");
refresh(true);
if(QS.has("split")){document.getElementById("bSplit").click();}
/* 自检：v1 三种补全 + v2 段生成 / λ 扫描 / bulge / 闭环 */
if(QS.has("selftest")){
 loadDemo("legacy");
 const rows=[];
 for(let m=0;m<3;m++){
  setMode(m);
  const u=userFaces(),res=splitByBand(u.concat(completion));
  const big=res.order.filter(i=>res.comps[i]>NF*0.01);
  rows.push({mode:["short","back","plane"][m],n_user:u.length,
   n_completion:completion.length,n_loop:u.length+completion.length,
   loop_faces:Array.from(u.concat(completion)),
   plane_rms:planeInfo?+planeInfo.rms.toFixed(3):null,
   plane_active:planeInfo?planeInfo.active:null,
   n_big:big.length,sizes:big.slice(0,3).map(i=>res.comps[i])});}
 setMode(2);
 // v2 新链路：λ 扫描
 loadDemo("segment");
 const segRows=[];
 for(const lam of [0,1.2,3.0]){
  guideLambda=lam;rebuildAll();refresh(true);
  const u=userFaces(),up=userPts();
  segRows.push({lambda:lam,n_anchors:anchors.length,n_segments:segs.length,
   n_user_faces:u.length,turning_deg:+turningAngle(up,false).toFixed(2),
   total_chord_mm:+segs.reduce((a,s)=>a+s.chord_len,0).toFixed(2),
   total_geo_mm:+segs.reduce((a,s)=>a+s.geo_len,0).toFixed(2),
   max_dev_mm:+Math.max(...segs.map(s=>s.max_dev_mm)).toFixed(3),
   n_completion:completion.length,
   n_big:(()=>{const r=splitByBand(u.concat(completion));
    return r.order.filter(i=>r.comps[i]>NF*0.01).length;})()});}
 guideLambda=1.2;rebuildAll();refresh(true);
 // 路径点表示 A/B：面心 vs 网格边中点（同一条面带，转折角差多少）
 const ptRows=[];
 for(const pm of ["centroid","edgemid"]){
  ptMode=pm;rebuildAll();
  const up=userPts();
  ptRows.push({mode:pm,n_pts:up.length,
   turning_deg:+turningAngle(up,false).toFixed(2),
   geo_len_mm:+segs.reduce((a,s)=>a+s.geo_len,0).toFixed(2)});}
 ptMode="edgemid";rebuildAll();refresh(true);
 // 导出一份真实前端产出的 v2 JSON，供后台 refine_seam.py 做平滑实测
 const uf=userFaces(),lp2=uf.concat(completion);
 const v2={schema:"seam_draw/v2",mode:"polyline_segment",
  mesh:"15-新模型画线分割链路/new_model_lod.npz",
  nf:NF,ne:NE,band_width:bandWidth,close_mode:closeMode,plane_fit:planeInfo,
  guide_lambda:guideLambda,bulge_k:BULGE_K,closed:closed,demo_mode:"segment",
  anchors:anchors.map(a=>({point:a.p,face:a.f,normal:a.n})),
  segments:segs.map(s=>({a:s.a,b:s.b,bulge:+s.bulge.toFixed(4),
   guide_lambda:s.guide_lambda,handle:s.handle,faces:s.faces,pts:s.pts,
   chord_len:+s.chord_len.toFixed(4),geo_len:+s.geo_len.toFixed(4),
   max_dev_mm:+s.max_dev_mm.toFixed(4),projection_ok:s.proj_ok})),
  user_faces:uf,completion_faces:completion,loop_faces:lp2,
  stats:{n_anchors:anchors.length,n_segments:segs.length,n_user:uf.length,
   n_completion:completion.length,n_loop:lp2.length,
   turning_angle_deg:+turningAngle(userPts(),false).toFixed(3)}};
 document.body.setAttribute("data-v2json",JSON.stringify(v2));
 // bulge 测试：第一段设 0.6，比 faces 内容（不是只看长度）确认弧度真的改了路径
 let bulgeRow=null;
 if(segs.length){
  const before=segs[0].faces.length,beforePts=segs[0].pts.length;
  const beforeFaces=segs[0].faces.join(","),mid0=segs[0].mid;
  segs[0].bulge=0.6;buildSeg(0);refresh(true);
  bulgeRow={bulge:0.6,faces_before:before,faces_after:segs[0].faces.length,
   pts_before:beforePts,pts_after:segs[0].pts.length,
   faces_changed:segs[0].faces.join(",")!==beforeFaces,
   mid:mid0,handle:segs[0].handle,projection_ok:segs[0].proj_ok,
   max_dev_mm:+segs[0].max_dev_mm.toFixed(3)};
  segs[0].bulge=0;buildSeg(0);refresh(true);}
 // 真实 DOM 事件走一遍：两次左键单击应得到 2 锚点 / 1 段（验证 click-place 链路）
 document.getElementById("bClear").click();
 const rc=cv.getBoundingClientRect();
 function clickAt(fx,fy){
  const o={bubbles:true,clientX:rc.left+rc.width*fx,clientY:rc.top+rc.height*fy,
   button:0,pointerId:1,isPrimary:true};
  cv.dispatchEvent(new PointerEvent("pointerdown",o));
  cv.dispatchEvent(new PointerEvent("pointerup",o));}
 clickAt(0.50,0.48);clickAt(0.57,0.47);
 const interaction={n_anchors:anchors.length,n_segments:segs.length,
  n_faces:segs.length?segs[0].faces.length:0,
  chord_mm:segs.length?+segs[0].chord_len.toFixed(3):null,
  geo_mm:segs.length?+segs[0].geo_len.toFixed(3):null,
  n_user_faces:userFaces().length};
 // 回到 legacy 做分割自检，保持与 v1 输出可比
 loadDemo("legacy");setMode(2);
 document.getElementById("bSplit").click();
 const splitOK=!!splitRes&&splitRes.comps.length>0;
 document.body.setAttribute("data-selftest",
  JSON.stringify({rows,segRows,ptRows,bulgeRow,interaction,splitOK,nf:NF,ne:NE}));}
</script></body></html>"""

html = (html.replace("__THREE__", open(THREE, encoding="utf-8").read())
            .replace("__DATA__", json.dumps(DATA, ensure_ascii=False))
            .replace("__B64P__", b64_pos)
            .replace("__B64ADJ__", b64_adj)
            .replace("__B64NRM__", b64_nrm)
            .replace("__B64EVMID__", b64_evmid)
            .replace("__B64LAB__", b64(L.astype(np.uint8))))

out_html = os.path.join(OUT, "seam_draw_new.html")
open(out_html, "w", encoding="utf-8").write(html)
js = html.split('<script type="module">', 1)[1].split("</script>", 1)[0]
open(os.path.join(OUT, "_check_new.mjs"), "w", encoding="utf-8").write(js)

demo_payload = dict(
    schema="seam_draw/v1", mesh="15-新模型画线分割链路/new_model_lod.npz",
    nf=NF, ne=NE, band_width=1, close_mode=2,
    user_faces=DATA["demo"]["user_faces"],
    completion_faces=[],
    loop_faces=DATA["demo"]["all_faces"],
    cut_edges=[],
    strokes=[dict(faces=DATA["demo"]["user_faces"],
                  pts=DATA["demo"]["user_points"])],
    stats=dict(n_user=len(DATA["demo"]["user_faces"]), n_completion=0,
               n_loop=len(DATA["demo"]["all_faces"]), n_cut=0),
    _note="自检样例：完整水平切片环，验证分块链路，不含 agent 补全")
json.dump(demo_payload, open(os.path.join(OUT, "demo_seam_new.json"), "w", encoding="utf-8"),
          ensure_ascii=False)

print(f"写出 {out_html}  ({len(html)/1e6:.2f} MB)")
print(f"demo: 水平切片 z={Z0} 得 {len(seg)} 个跨切面，用户画 {k} 个面")
print(f"对偶边 {NE}, 面 {NF}")
