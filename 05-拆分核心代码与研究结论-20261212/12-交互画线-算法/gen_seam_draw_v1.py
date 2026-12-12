#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成 seam_draw.html —— 单文件离线「画割线 → agent 补全 → 分割」3D 工具。

设计要点
--------
人只画**看得见的那一段**，agent 在对偶图上把两端绕背面连成闭环，
再把闭环面带从面图中删掉，BFS 分成两块，实时爆炸预览并导出。

闭环是否成立有可检验判据：删掉面带后面图是否恰好断成两大块。
不是「画完就算切开了」。

算法刻意不含任何代价场 / 语义预测 / cut_cost：
真值由人的设计意图直接给出，绕背补全只用几何距离 + 用户约束。
这是对 L1~L8 硬阻塞的路线切换，不是又一轮阈值打磨。

数据：04-分件结构分析/parts_struct/_labels.npz（V/F/L，9 万面）
three.js r160 内联，不联网、不读外部文件。
"""
import base64
import json
import math
import os

import numpy as np
import trimesh

OUT = r"<LOCAL_PATH>\12-交互式画线分割"
LAB = r"<LOCAL_PATH>\1-分件建模与模型\04-分件结构分析\parts_struct\_labels.npz"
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

# ---- demo：水平切片面带 + 只取正面一段当「人画的线」 ----
# 用真实切片求交线段，得到一圈可闭合的割线；再截一段给 agent 补。
Z0 = 71.0
tri = V[F]                                   # (NF,3,3)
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
# 按交线段端点把切片轮廓串成真正的环（不能按面质心极角排序：
# 头部截面含头发/脸/头盔多个区域，极角排序会前后跳线画成一团）
from collections import defaultdict

demo_face_order = np.array([s[0] for s in seg], np.int64)   # 全部跨切面面，供自检分割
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
<title>画割线 · 360° 分割演示</title>
<style>
:root{--bg:#14161c;--panel:#1c1f28;--line:#2e3340;--fg:#e9ecf3;--mut:#98a0b3;
 --cyan:#50cdeb;--yellow:#ffd646;--red:#f55a5a;--warn:#ffb454;--green:#66d79a;--purple:#b48cf2}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--bg);color:var(--fg);
 font:13px/1.6 "Microsoft YaHei",system-ui,sans-serif;overflow:hidden}
#app{display:flex;height:100%}
#side{width:344px;flex:none;background:var(--panel);border-right:1px solid var(--line);
 display:flex;flex-direction:column;overflow:hidden}
#main{flex:1;position:relative;min-width:0}
canvas{display:block;width:100%;height:100%;cursor:crosshair}
.sec{padding:11px 14px;border-bottom:1px solid var(--line)}
h1{margin:0 0 3px;font-size:16px}
.sub{color:var(--mut);font-size:11px;line-height:1.6}
.btn{display:inline-block;background:#242a36;border:1px solid #39414f;color:var(--fg);
 border-radius:5px;padding:6px 10px;margin:3px 3px 3px 0;cursor:pointer;font:12px inherit}
.btn:hover{background:#2f3746}
.btn.on{background:#2b4550;border-color:#4f9fb3;color:#eafff8}
.btn.pri{background:#2d4a56;border-color:#59b0c6;font-weight:600}
.btn:disabled{opacity:.45;cursor:not-allowed}
#stats{padding:9px 14px;border-bottom:1px solid var(--line);font-size:12px}
.kv{display:flex;justify-content:space-between;padding:1px 0;font-variant-numeric:tabular-nums}
.kv span:first-child{color:var(--mut)}
.kv b{font-weight:600}
#msg{padding:9px 14px;font-size:11.5px;line-height:1.6;color:var(--cyan);
 border-bottom:1px solid var(--line);min-height:52px}
#msg.bad{color:var(--red)}
#msg.ok{color:var(--green)}
#help{padding:9px 14px;font-size:11px;color:var(--mut);line-height:1.75;overflow-y:auto;flex:1}
#help b{color:var(--fg)}
.warnbox{margin:8px 14px 12px;padding:8px 10px;border:1px solid #7a5a2a;border-radius:5px;
 background:#2b2418;color:var(--warn);font-size:10.5px;line-height:1.5;flex:none}
#hud{position:absolute;left:14px;top:14px;background:#14161ce8;border:1px solid var(--line);
 border-radius:7px;padding:8px 11px;font-size:11px;color:var(--mut);pointer-events:none;line-height:1.7}
#hud b{color:var(--fg)}
#tip{position:absolute;right:14px;bottom:14px;background:#14161ce8;border:1px solid var(--line);
 border-radius:7px;padding:8px 11px;font-size:11px;color:var(--mut);pointer-events:none;max-width:330px}
input[type=range]{width:100%;accent-color:#50cdeb}
label.ck{display:block;color:var(--mut);font-size:11px;margin-top:4px}
</style></head><body>
<div id="app">
 <div id="side">
  <div class="sec"><h1>画割线 · 360° 分割</h1>
   <div class="sub">左键在模型表面画你想要的分割线，只画看得见的一段就行。<br>
    agent 在对偶图上把两端<b>绕背面连成闭环</b>，再按这条线把模型切成两块。</div></div>
  <div class="sec">
   <button class="btn" id="bUndo">撤销一段</button>
   <button class="btn" id="bClear">清空重画</button>
   <button class="btn" id="bDemo">载入示例</button><br>
   <button class="btn" id="bShort">补全：最短</button>
   <button class="btn" id="bBack">补全：绕背</button>
   <button class="btn on" id="bPlane">补全：沿画线平面</button><br>
   <button class="btn pri" id="bSplit">▶ 按画线分割</button>
   <button class="btn" id="bExport">导出画线 JSON</button>
   <label class="ck">面带宽度 <input type="range" id="rBand" min="1" max="3" value="1">
    <span id="vBand">1 圈面</span></label>
   <label class="ck">爆炸间距 <input type="range" id="rExp" min="0" max="60" value="0">
    <span id="vExp">0 mm</span></label>
   <label class="ck"><input type="checkbox" id="cbLoop" checked> 显示补全割线</label>
   <label class="ck"><input type="checkbox" id="cbParts"> 显示零件语义底色</label>
  </div>
  <div id="stats"></div>
  <div id="msg"></div>
  <div id="help">
   <b>操作</b><br>
   左键拖动 = 在表面画线（可分段画，转个角度接着画）<br>
   右键拖动 = 旋转 · 滚轮 = 缩放 · 中键拖动 = 平移<br><br>
   <b>三种补全（可现场对比）</b><br>
   <b>最短</b>：只按面心距离接驳，容易抄近路穿过正面。<br>
   <b>绕背</b>：偏好背对相机的一侧。<br>
   <b>沿画线平面</b>（默认）：从你画的点 PCA 拟合平面，惩罚偏离；画线不共面时自动退化。<br>
   绿线是示例里的完整真值环，青虚线是 agent 补的 —— 两者差多少一眼可见。<br><br>
   <b>闭环判据</b><br>
   删掉割线经过的面带后，面图必须<b>恰好断成两大块</b>才算切开。
   只画正面半段时通常仍是 1 块 —— 这就是要 agent 补全的原因。<br><br>
   <b>建议</b>：转视角多画几段，让 agent 只做短距离接驳；补全路径越长越不可信。<br><br>
   <b>导出后做什么</b><br>
   JSON 交给同目录 <code>split_from_drawing.py</code>，后台生成两件 STL/GLB、封盖与装配报告。<br><br>
   <b>口径</b><br>
   补全只用「面心几何距离 + 避开你已画的面」，不含任何代价场、语义预测或自动找缝；
   割线来自你的设计意图，这是工具而不是模型。
  </div>
  <div class="warnbox">不加载 cut_cost / 不预测语义 / 不自动找接缝。闭环分块是几何事实，
   但「这条缝是不是好缝」仍需下游可装配指标或人工判断。</div>
 </div>
 <div id="main"><canvas id="cv"></canvas>
  <div id="hud"></div>
  <div id="tip">左键画线 · 右键旋转 · 滚轮缩放<br>
   <span style="color:#ffb454">黄 = 你画的 · 青虚线 = agent 绕背补全</span></div>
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
/* 面配对偶边 id */
const PAIR = new Map();
for(let e=0;e<NE;e++){const a=ADJ[2*e],b=ADJ[2*e+1];
 PAIR.set(a<b?a*NF+b:b*NF+a,e);}
function edgeOf(a,b){if(a===b)return -1;return PAIR.has(a<b?a*NF+b:b*NF+a)?
 PAIR.get(a<b?a*NF+b:b*NF+a):-1;}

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
// 位置单独复制一份：爆炸预览要改顶点，POS 必须保持原始值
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
function recolor(groups,band){
 const showParts=document.getElementById("cbParts").checked;
 for(let f=0;f<NF;f++){
  let c=BASE;
  if(showParts){
   const p=PAL[LAB[f]]||BASE;c=[.30+p[0]*.52,.30+p[1]*.52,.30+p[2]*.52];}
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
 const mt=dashed?new LineDashedMaterial({color,dashSize:2.0,gapSize:1.4,linewidth:width||1,
   depthTest:false}):new LineBasicMaterial({color,linewidth:width||1,depthTest:false});
 const o=new Line(g,mt);o.renderOrder=10;scene.add(o);return o;}
const Luser=mkLine(0xffd646,false), Lback=mkLine(0x50cdeb,true), Ldemo=mkLine(0x66d79a,false);
function setPts(o,pts,close){
 const n=pts.length+(close?1:0);
 const a=new Float32Array(n*3);
 for(let i=0;i<pts.length;i++){a[3*i]=pts[i][0];a[3*i+1]=pts[i][1];a[3*i+2]=pts[i][2];}
 if(close){a[3*(n-1)]=pts[0][0];a[3*(n-1)+1]=pts[0][1];a[3*(n-1)+2]=pts[0][2];}
 o.geometry.dispose();
 const g=new BufferGeometry();g.setAttribute("position",new BufferAttribute(a,3));o.geometry=g;
 if(o.material.isLineDashedMaterial)o.computeLineDistances();
 o.visible=n>1;}

/* ---- 交互状态 ---- */
let strokes=[];           // [{faces:[...], pts:[[x,y,z],...], dir:[x,y,z]}]
let cur=null, dragging=false, rotating=false, panning=false;
let lastX=0,lastY=0,lastPick=0;
let completion=[], loop=[], band=null, groups=null, splitMode=-1;
let closeMode=2, bandWidth=1, explode=0, planeInfo=null;
/* mode: 0=最短 1=绕背 2=沿画线拟合平面 */
const ray=new Raycaster(), ndc=new Vector2();

function pick(ev){
 const r=cv.getBoundingClientRect();
 ndc.set((ev.clientX-r.left)/r.width*2-1,-((ev.clientY-r.top)/r.height*2-1));
 ray.setFromCamera(ndc,camera);
 const h=ray.intersectObject(mesh,false);
 return h.length?h[0]:null;}
function facePath(a,b,maxd){           // 局部 BFS 把两次命中之间的面补齐
 if(a===b)return [];
 const prev=new Int32Array(NF).fill(-1), q=new Int32Array(NF);
 let h=0,t=0;q[t++]=a;prev[a]=a;let found=false;
 while(h<t&&t<NF){
  const f=q[h++];
  for(let p=OFF[f];p<OFF[f+1];p++){
   const g=NBR[p];if(prev[g]>=0)continue;prev[g]=f;
   if(g===b){found=true;h=t;break;}
   q[t++]=g;}
  if(found)break;
  if(t>maxd)break;}
 if(prev[b]<0)return [];
 const out=[];let x=b;while(x!==a){out.push(x);x=prev[x];if(out.length>maxd)return [];}
 return out.reverse();}
function addHit(hit){
 if(!cur)return;
 const f=hit.faceIndex;
 const p=[hit.point.x,hit.point.y,hit.point.z];
 const last=cur.faces[cur.faces.length-1];
 if(f===last){cur.pts[cur.pts.length-1]=p;return;}
 const lp=cur.pts[cur.pts.length-1];
 if(lp){const d=Math.hypot(p[0]-lp[0],p[1]-lp[1],p[2]-lp[2]);
  if(d<0.9&&f===last)return;}
 const mid=facePath(last,f,40);
 for(const g of mid){cur.faces.push(g);cur.pts.push([CEN[3*g],CEN[3*g+1],CEN[3*g+2]]);}
 cur.faces.push(f);cur.pts.push(p);
 const dir=camera.position.clone().sub(tgt).normalize();
 cur.dir=[dir.x,dir.y,dir.z];
 refresh(false);}

cv.addEventListener("contextmenu",e=>e.preventDefault());
cv.addEventListener("pointerdown",e=>{
 if(e.button===0){const h=pick(e);if(!h)return;
  cur={faces:[h.faceIndex],pts:[[h.point.x,h.point.y,h.point.z]],dir:[0,0,1]};
  dragging=true;cv.setPointerCapture(e.pointerId);refresh();}
 else if(e.button===2){rotating=true;lastX=e.clientX;lastY=e.clientY;cv.setPointerCapture(e.pointerId);}
 else if(e.button===1){panning=true;lastX=e.clientX;lastY=e.clientY;cv.setPointerCapture(e.pointerId);}});
cv.addEventListener("pointermove",e=>{
 if(rotating){theta+=(e.clientX-lastX)*0.006;phi=Math.max(.06,Math.min(Math.PI-.06,phi-(e.clientY-lastY)*0.006));
  lastX=e.clientX;lastY=e.clientY;updCam();return;}
 if(panning){const s=rad*0.0016;
  const right=new Vector3(-Math.sin(theta),Math.cos(theta),0);
  const up=new Vector3(0,0,1);
  tgt.addScaledVector(right,-(e.clientX-lastX)*s).addScaledVector(up,(e.clientY-lastY)*s);
  lastX=e.clientX;lastY=e.clientY;updCam();return;}
 if(dragging){const now=performance.now();if(now-lastPick<16)return;lastPick=now;
  const h=pick(e);if(h)addHit(h);}});
cv.addEventListener("pointerup",e=>{
 if(dragging){if(cur&&cur.faces.length>1)strokes.push(cur);cur=null;dragging=false;refresh(true);}
 rotating=false;panning=false;});
cv.addEventListener("wheel",e=>{e.preventDefault();rad=Math.max(45,Math.min(700,rad*(1+e.deltaY*0.0011)));updCam();},{passive:false});

/* ---- 最小堆 Dijkstra ---- */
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

function allUserFaces(){
 const out=[];for(const s of strokes)for(const f of s.faces){
  if(!out.length||out[out.length-1]!==f)out.push(f);}
 return out;}

/* 从人画的点拟合最佳平面（PCA）：两次幂迭代 + deflation 取最小特征方向。
   只用于「补全：沿画线平面」，是几何外推，不是语义预测。 */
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
 const pts=[];for(const s of strokes)for(const p of s.pts)pts.push(p);
 if(cur)for(const p of cur.pts)pts.push(p);
 const n=pts.length;if(n<4)return null;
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

function complete(user,mode){
 if(user.length<3)return [];
 const s=user[0],t=user[user.length-1];
 const forbid=new Uint8Array(NF),near=new Uint8Array(NF);
 for(let i=1;i<user.length-1;i++)forbid[user[i]]=1;
 forbid[s]=0;forbid[t]=0;
 // 已画面的 1 环邻居标 near（避免补全贴着正面走）
 for(const f of user)for(let p=OFF[f];p<OFF[f+1];p++)near[NBR[p]]=1;
 let mx=0,my=0,mz=0;for(const f of user){mx+=CEN[3*f];my+=CEN[3*f+1];mz+=CEN[3*f+2];}
 mx/=user.length;my/=user.length;mz/=user.length;
 let fx=0,fy=0,fz=0;for(const st of strokes){fx+=st.dir[0];fy+=st.dir[1];fz+=st.dir[2];}
 const fl=Math.hypot(fx,fy,fz)||1;fx/=fl;fy/=fl;fz/=fl;
 // 平面模式：画线明显不共面时自动退化为最短路径，不硬套
 const PL=mode===2?fitPlane():null;
 const usePlane=!!PL&&PL.rms<6.0;
 planeInfo=PL?{rms:PL.rms,active:usePlane,npts:PL.npts}:null;
 // Float64Array + visited 位图：float32 累积误差会让「d > D[f]+1e-6」误杀所有节点
 const D=new Float64Array(NF).fill(Infinity),P=new Int32Array(NF).fill(-1);
 const VIS=new Uint8Array(NF);
 const H=new Heap();D[t]=0;H.push(0,t);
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

/* ---- 面带 → BFS 分块 ---- */
function splitByBand(loopFaces){
 const bw=bandWidth;
 const bd=new Uint8Array(NF);
 for(const f of loopFaces)bd[f]=1;
 if(bw>1){let frontier=loopFaces.slice();
  for(let it=1;it<bw;it++){const nx=[];
   for(const f of frontier)for(let p=OFF[f];p<OFF[f+1];p++){
    const g=NBR[p];if(!bd[g]){bd[g]=1;nx.push(g);}}
   frontier=nx;}}
 const lab=new Int32Array(NF).fill(-1),comps=[];
 const q=new Int32Array(NF);
 for(let f=0;f<NF;f++){
  if(bd[f]||lab[f]>=0)continue;
  const id=comps.length;let h=0,t=0;q[t++]=f;lab[f]=id;
  while(h<t){const a=q[h++];
   for(let p=OFF[a];p<OFF[a+1];p++){const g=NBR[p];
    if(bd[g]||lab[g]>=0)continue;lab[g]=id;q[t++]=g;}}
  comps.push(t);}
 // 带面回分配：先按【分配前的快照】统计选票，再统一写回。
 // 顺序依赖会让前端与后台 split_from_drawing.py 差几十个面。
 const snap=lab.slice(),votes=new Map();
 for(const f of loopFaces){
  if(votes.has(f))continue;
  const cnt=new Map();for(let p=OFF[f];p<OFF[f+1];p++){
   const g=NBR[p];if(snap[g]>=0)cnt.set(snap[g],(cnt.get(snap[g])||0)+1);}
  let best=-1,bv=0;for(const [k,v] of cnt)if(v>bv){bv=v;best=k;}
  votes.set(f,best);}
 for(const [f,best] of votes)lab[f]=best;
 // 回分配后重算块大小：与后台同口径（含带面）
 const sizes=new Array(comps.length).fill(0);
 for(let f=0;f<NF;f++)if(lab[f]>=0)sizes[lab[f]]++;
 const order=[...sizes.keys()].sort((a,b)=>sizes[b]-sizes[a]);
 return {lab,comps:sizes,order,band:bd};}

/* ---- 刷新：拖动中只更新黄线，松手才跑 Dijkstra / 分块 ---- */
function userWithCur(){
 const out=allUserFaces();
 if(cur)for(const f of cur.faces)if(out[out.length-1]!==f)out.push(f);
 return out;}
function refresh(recompute){
 const user=userWithCur();
 // 用户段黄线（贴合命中点）
 const up=[];for(const s of strokes)for(const p of s.pts)up.push(p);
 if(cur)for(const p of cur.pts)up.push(p);
 setPts(Luser,up,false);
 document.getElementById("hud").innerHTML=
  `<b>9 万面 · 13.5 万对偶边</b><br>模型高 100 mm · Z-up<br>`+
  `相机 θ=${theta.toFixed(2)} φ=${phi.toFixed(2)} r=${rad.toFixed(0)}`+
  (dragging?`<br><span style="color:#ffd646">正在画线：${user.length} 个面</span>`:"");
 if(recompute===false)return;          // 拖动中：不重跑 9 万节点最短路
 completion=user.length>=3?complete(user,closeMode):[];
 loop=user.concat(completion);
 // 补全段青虚线（面心外推 0.5mm）
 const cp=[];for(const f of completion){
  const n=[NRMQ[9*f]/127,NRMQ[9*f+1]/127,NRMQ[9*f+2]/127];
  cp.push([CEN[3*f]+n[0]*0.5,CEN[3*f+1]+n[1]*0.5,CEN[3*f+2]+n[2]*0.5]);}
 if(user.length&&cp.length)cp.unshift([CEN[3*user[user.length-1]],
   CEN[3*user[user.length-1]+1],CEN[3*user[user.length-1]+2]]);
 setPts(Lback,cp,false);
 Lback.visible=document.getElementById("cbLoop").checked&&cp.length>1;
 // 闭环判据：删面带后面图是否恰好断成两大块
 let res=null,nBig=0;
 if(loop.length>=4){res=splitByBand(loop);
  nBig=res.order.filter(i=>res.comps[i]>NF*0.01).length;}
 const st=document.getElementById("stats");
 st.innerHTML=`<div class="kv"><span>你画的面</span><b>${user.length}</b></div>`+
  `<div class="kv"><span>补全模式</span><b>${["最短","绕背","沿画线平面"][closeMode]}</b></div>`+
  (planeInfo?`<div class="kv"><span>画线平面残差</span><b>${planeInfo.rms.toFixed(2)} mm `+
   `${planeInfo.active?"✓ 启用":"× 退化"}</b></div>`:"")+
  `<div class="kv"><span>agent 补全面</span><b>${completion.length}</b></div>`+
  `<div class="kv"><span>闭环面带总长</span><b>${loop.length}</b></div>`+
  `<div class="kv"><span>删带后连通块</span><b>${res?res.comps.length:"—"}</b></div>`+
  `<div class="kv"><span>大块数（&gt;1% 面）</span><b>${res?nBig:"—"}</b></div>`+
  `<div class="kv"><span>分割状态</span><b style="color:${user.length<3?"#98a0b3":(nBig===2?"#66d79a":"#ffb454")}">`+
  `${user.length<3?"—":(nBig===2?"闭环成立，可切两块":"未闭合 / 分块异常")}</b></div>`;
 const msg=document.getElementById("msg");
 if(user.length<3){msg.className="";msg.textContent="左键在模型表面拖动画一段线。可以转视角分几段画，agent 会把首尾绕背面连起来。";}
 else if(nBig===2){msg.className="ok";msg.textContent=`闭环成立：删掉 ${loop.length} 个面带后面图断成 ${res.comps.length} 块，其中 2 个大块（${res.comps[res.order[0]]} / ${res.comps[res.order[1]]} 面）。点「按画线分割」看爆炸预览。`;}
 else if(nBig===1){msg.className="bad";msg.textContent="删掉面带后仍是 1 块 → 割线没有绕模型一圈。试着多画一些、或切到「补全：绕背」。";}
 else {msg.className="bad";msg.textContent=`删带后得到 ${nBig} 个大块 → 割线可能自交或面带过宽。把面带宽度调回 1，或撤销重画。`;}
 if(splitMode>=0&&res)applySplit(res);
}

let splitRes=null;
function applySplit(res){
 const A=res.order[0],B=res.order[1];
 const g=new Int32Array(NF);
 for(let f=0;f<NF;f++)g[f]=res.lab[f]===A?1:(res.lab[f]===B?2:0);
 recolor(-2,null, g);
 // 爆炸：按组给顶点偏移（直接改 position，保留原值）
 const pos=new Float32Array(POS);
 for(let f=0;f<NF;f++){
  const d=g[f]===1?-explode/2:(g[f]===2?explode/2:0);
  for(let v=0;v<3;v++)pos[9*f+3*v+2]+=d;}
 geo.attributes.position.array.set(pos);geo.attributes.position.needsUpdate=true;
 splitRes={A,B,lab:Array.from(res.lab),comps:res.comps};}
function restorePos(){geo.attributes.position.array.set(POS);
 geo.attributes.position.needsUpdate=true;}

/* recolor 扩展：分组模式 */
const _recolor=recolor;
recolor=function(mode,_band,garr){
 if(mode===-2){
  for(let f=0;f<NF;f++){
   let c=garr[f]===1?[.32,.68,.82]:(garr[f]===2?[.92,.50,.30]:[.30,.32,.38]);
   const r=Math.round(c[0]*255),gg=Math.round(c[1]*255),b=Math.round(c[2]*255);
   for(let v=0;v<3;v++){const o=9*f+3*v;COL[o]=r;COL[o+1]=gg;COL[o+2]=b;}}
  cattr.needsUpdate=true;return;}
 _recolor(mode,_band);};

/* ---- 按钮 ---- */
document.getElementById("bUndo").onclick=()=>{if(cur){cur=null;dragging=false;}
 else strokes.pop();restorePos();splitMode=-1;refresh();};
document.getElementById("bClear").onclick=()=>{strokes=[];cur=null;dragging=false;
 Ldemo.visible=false;restorePos();splitMode=-1;recolor(-1,null);refresh();};
const MODE_BTNS=["bShort","bBack","bPlane"];
function setMode(m){closeMode=m;
 MODE_BTNS.forEach((id,i)=>document.getElementById(id).classList.toggle("on",i===m));
 restorePos();splitMode=-1;recolor(-1,null);refresh();}
document.getElementById("bShort").onclick=()=>setMode(0);
document.getElementById("bBack").onclick=()=>setMode(1);
document.getElementById("bPlane").onclick=()=>setMode(2);
document.getElementById("bSplit").onclick=()=>{
 const user=allUserFaces();loop=user.concat(completion);
 if(loop.length<4)return;
 const res=splitByBand(loop);const nBig=res.order.filter(i=>res.comps[i]>NF*0.01).length;
 splitMode=1;applySplit(res);
 document.getElementById("rExp").value=25;explode=25;
 document.getElementById("vExp").textContent="25 mm";applySplit(res);};
document.getElementById("bExport").onclick=()=>{
 const user=allUserFaces();const lp=user.concat(completion);
 const cut=[];for(let i=0;i<lp.length;i++){
  const e=edgeOf(lp[i],lp[(i+1)%lp.length]);if(e>=0)cut.push(e);}
 const payload={schema:"seam_draw/v1",mesh:"04-分件结构分析/parts_struct/_labels.npz",
  nf:NF,ne:NE,band_width:bandWidth,close_mode:closeMode,plane_fit:planeInfo,
  user_faces:user,completion_faces:completion,loop_faces:lp,cut_edges:cut,
  strokes:strokes.map(s=>({faces:s.faces,pts:s.pts})),
  stats:{n_user:user.length,n_completion:completion.length,n_loop:lp.length,n_cut:cut.length}};
 const blob=new Blob([JSON.stringify(payload)],{type:"application/json"});
 const a=document.createElement("a");a.href=URL.createObjectURL(blob);
 a.download="my_seam.json";a.click();URL.revokeObjectURL(a.href);
 document.getElementById("msg").className="ok";
 document.getElementById("msg").textContent=`已导出 my_seam.json（${lp.length} 面环 / ${cut.length} 条割边）。运行 split_from_drawing.py my_seam.json 生成两件 STL。`;};
document.getElementById("bDemo").onclick=()=>loadDemo();
document.getElementById("rBand").oninput=e=>{bandWidth=+e.target.value;
 document.getElementById("vBand").textContent=bandWidth+" 圈面";restorePos();splitMode=-1;recolor(-1,null);refresh();};
document.getElementById("rExp").oninput=e=>{explode=+e.target.value;
 document.getElementById("vExp").textContent=explode+" mm";
 const user=allUserFaces();if(user.length>=3&&splitMode>=0)applySplit(splitByBand(user.concat(completion)));};
document.getElementById("cbParts").onchange=()=>{if(splitMode<0)recolor(-1,null);};
document.getElementById("cbLoop").onchange=()=>refresh();

function loadDemo(){
 strokes=[];cur=null;dragging=false;Luser.visible=false;Lback.visible=false;
 const d=DATA.demo;
 // 把示例面序列拆成若干「用户笔划」
 const fs=d.user_faces,pts=d.user_points;
 strokes.push({faces:fs,pts:pts,dir:[Math.cos(theta),Math.sin(theta),0]});
 // 绿线 = 完整切片轮廓（几何真值参照）；黄线 = 只交给人的正面一段
 setPts(Ldemo,d.loop_points,true);Ldemo.visible=true;
 restorePos();splitMode=-1;recolor(-1,null);refresh();
 document.getElementById("msg").className="";
 document.getElementById("msg").textContent="示例：绿线是完整一圈水平割线，只把其中正面一段交给人画（黄线），其余交给 agent 绕背补全（青虚线）。";}

function resize(){const r=cv.getBoundingClientRect();
 renderer.setSize(r.width,r.height,false);camera.aspect=r.width/r.height;
 camera.updateProjectionMatrix();updCam();}
addEventListener("resize",resize);resize();updCam();
(function loop(){requestAnimationFrame(loop);renderer.render(scene,camera);})();
const QS=new URLSearchParams(location.search);
if(QS.has("demo")||QS.has("split"))loadDemo();
refresh();
if(QS.has("split")){document.getElementById("bSplit").click();}
/* 自检：三种补全模式 + 分割按钮，结果写进 data-selftest 供无头浏览器抓取 */
if(QS.has("selftest")){
 loadDemo();
 const rows=[];
 for(let m=0;m<3;m++){
  setMode(m);
  const u=allUserFaces(),res=splitByBand(u.concat(completion));
  const big=res.order.filter(i=>res.comps[i]>NF*0.01);
  rows.push({mode:["short","back","plane"][m],n_user:u.length,
   n_completion:completion.length,n_loop:u.length+completion.length,
   loop_faces:Array.from(u.concat(completion)),
   plane_rms:planeInfo?+planeInfo.rms.toFixed(3):null,
   plane_active:planeInfo?planeInfo.active:null,
   n_big:big.length,sizes:big.slice(0,3).map(i=>res.comps[i])});}
 setMode(2);
 document.getElementById("bSplit").click();
 const splitOK=!!splitRes&&splitRes.comps.length>0;
 document.body.setAttribute("data-selftest",
  JSON.stringify({rows,splitOK,nf:NF,ne:NE}));}
</script></body></html>"""

html = (html.replace("__THREE__", open(THREE, encoding="utf-8").read())
            .replace("__DATA__", json.dumps(DATA, ensure_ascii=False))
            .replace("__B64P__", b64_pos)
            .replace("__B64ADJ__", b64_adj)
            .replace("__B64NRM__", b64_nrm)
            .replace("__B64LAB__", b64(L.astype(np.uint8))))

out_html = os.path.join(OUT, "seam_draw.html")
open(out_html, "w", encoding="utf-8").write(html)
# 供 node --check 抽取
js = html.split('<script type="module">', 1)[1].split("</script>", 1)[0]
open(os.path.join(OUT, "_check.mjs"), "w", encoding="utf-8").write(js)

# demo 自检数据（供 Python 后台脚本直接跑，不必开浏览器）
demo_payload = dict(
    schema="seam_draw/v1", mesh="04-分件结构分析/parts_struct/_labels.npz",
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
json.dump(demo_payload, open(os.path.join(OUT, "demo_seam.json"), "w", encoding="utf-8"),
          ensure_ascii=False)

print(f"写出 {out_html}  ({len(html)/1e6:.2f} MB)")
print(f"demo: 水平切片 z={Z0} 得 {len(seg)} 个跨切面，用户画 {k} 个面")
print(f"对偶边 {NE}, 面 {NF}")
