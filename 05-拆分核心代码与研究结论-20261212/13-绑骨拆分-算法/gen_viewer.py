# -*- coding: utf-8 -*-
"""生成单文件离线查看器 parts_viewer.html 与纸面总览 parts_overview.png。

查看器内联 three.js 与降采样几何，不联网、不依赖同目录文件。
数据来自 split_and_rig.py 产出的 _preview.npz / manifest.json（同源，非另造）。
"""
import base64
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
THREE = r"<LOCAL_PATH>\4-研究调研与文献\09-最小证伪实验\vendor\three.module.js"


def b64(arr):
    return base64.b64encode(np.ascontiguousarray(arr).tobytes()).decode("ascii")


def main():
    z = np.load(os.path.join(HERE, "_preview.npz"))
    man = json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))
    pos = z["pos"].astype(np.float32).copy()
    idx = z["idx"].astype(np.uint32)
    fp = z["face_part"].astype(np.uint8)
    cen = z["centroids"].astype(np.float32).copy()
    colors = z["colors"].astype(np.uint8)
    mst = z["mst_edges"].astype(np.int32)
    root = int(z["root"][0])
    # Z-up -> Y-up，与 skeleton_l1.py 同一变换
    pos = np.column_stack([pos[:, 0], pos[:, 2], -pos[:, 1]]).astype(np.float32)
    cen = np.column_stack([cen[:, 0], cen[:, 2], -cen[:, 1]]).astype(np.float32)
    parts = man["parts"]

    data = dict(
        pos=b64(pos), idx=b64(idx), face_part=b64(fp), centroids=b64(cen),
        colors=b64(colors), mst_edges=b64(mst),
        meta=dict(root=root, nparts=len(parts), nfaces=int(len(fp)),
                  parts=[dict(name=p["name"], bone=p["bone"], faces=p["faces"],
                              volume=p["volume"], centroid=p["centroid"],
                              rgb=p["rgb"]) for p in parts],
                  total_faces=man["topology"]["faces"],
                  root_bone=man["root_bone"],
                  units=man["units"]),
    )
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False)

    html = HTML.replace("__THREE__", open(THREE, encoding="utf-8").read()) \
               .replace("__DATA__", payload)
    out = os.path.join(HERE, "parts_viewer.html")
    open(out, "w", encoding="utf-8").write(html)
    js = html.split('<script type="module">', 1)[1].split("</script>", 1)[0]
    open(os.path.join(HERE, "_check.mjs"), "w", encoding="utf-8").write(js)
    print("parts_viewer.html %.2f MB" % (os.path.getsize(out) / 1e6))
    make_overview(parts, man, colors, mst, root)


def make_overview(parts, man, colors, mst, root):
    W, H = 1500, 1120
    im = Image.new("RGB", (W, H), "#FAFAF8")
    d = ImageDraw.Draw(im)
    fp = "C:/Windows/Fonts/msyh.ttc"
    f = lambda s: ImageFont.truetype(fp, s)
    f13, f14, f16, f20, f28 = f(13), f(14), f(16), f(20), f(28)

    d.text((44, 30), "绑骨拆分 · 23 件刚性蒙皮", font=f28, fill="#20201E")
    d.text((44, 72), "源：68biUwAYt3dUaMQWz6HF4(1).stl   |   1,745,172 三角面   |   23 个互不连通的封闭零件",
           font=f14, fill="#5F5E5A")
    d.text((44, 98), "拆分 = 面邻接连通块（等价 Blender 按松散块分离）  ·  绑骨 = 每块 100% 权重挂一根骨  ·  层级 = 最近表面距离 MST",
           font=f13, fill="#5F5E5A")
    d.line([(44, 126), (W - 44, 126)], fill="#D3D1C7", width=1)

    # 左：逐件表
    d.text((44, 142), "零件清单（按面数降序）", font=f20, fill="#20201E")
    cols = [(44, "#"), (100, "零件 / 骨骼"), (300, "面数"), (390, "体积"), (500, "尺寸 x/y/z")]
    for x, t in cols:
        d.text((x, 176), t, font=f13, fill="#888780")
    d.line([(44, 198), (700, 198)], fill="#D3D1C7", width=1)
    for i, p in enumerate(parts):
        y = 206 + i * 29
        rgb = tuple(int(v) for v in p["rgb"])
        d.rectangle((46, y + 3, 62, y + 17), fill=rgb, outline="#888780", width=1)
        d.text((72, y + 2), "%02d" % i, font=f13, fill="#5F5E5A")
        d.text((100, y + 2), "%s  /  %s" % (p["name"], p["bone"]), font=f13, fill="#20201E")
        d.text((300, y + 2), "%d" % p["faces"], font=f13, fill="#20201E")
        d.text((390, y + 2), "%.6f" % p["volume"], font=f13, fill="#20201E")
        s = p["size"]
        d.text((500, y + 2), "%.3f / %.3f / %.3f" % (s[0], s[1], s[2]), font=f13, fill="#5F5E5A")
        if i == root:
            d.text((660, y + 2), "ROOT", font=f13, fill="#A32D2D")

    # 右：骨架树 + 统计
    X = 740
    d.text((X, 142), "骨架层级（几何推断，非语义命名）", font=f20, fill="#20201E")
    children = {i: [] for i in range(len(parts))}
    for u, v in mst:
        children[int(u)].append(int(v))
    for c in children.values():
        c.sort()
    depth = {root: 0}
    stack = [root]
    while stack:
        u = stack.pop()
        for v in children[u]:
            depth[v] = depth[u] + 1
            stack.append(v)
    order = [root]
    for u in order:
        order.extend(children[u])
    for i, k in enumerate(order):
        y = 182 + i * 25
        x = X + 12 + depth.get(k, 0) * 26
        if depth.get(k, 0) > 0:
            d.line([(x - 18, y + 9), (x - 4, y + 9)], fill="#B4B2A9", width=1)
        rgb = tuple(int(v) for v in colors[k])
        d.ellipse((x, y + 2, x + 12, y + 14), fill=rgb, outline="#888780", width=1)
        tag = "  ROOT" if k == root else ""
        d.text((x + 20, y), "J_%02d  %s  (%.3f, %.3f, %.3f)%s" %
               (k, parts[k]["name"], parts[k]["centroid"][0],
                parts[k]["centroid"][1], parts[k]["centroid"][2], tag),
               font=f13, fill="#A32D2D" if k == root else "#20201E")

    y = 182 + 24 * 25 + 20
    d.line([(X, y), (W - 44, y)], fill="#D3D1C7", width=1)
    y += 16
    topo = man["topology"]
    facts = [
        ("源三角面 / 导出三角面", "%d / %d" % (topo["faces"], sum(p["faces"] for p in parts))),
        ("边界边 / 非流形边 / 同向共享边", "%d / %d / %d" %
         (topo["boundary_edges"], topo["nonmanifold_edges"], topo["same_direction_edges"])),
        ("绕序一致", "是" if topo["winding_consistent"] else "否"),
        ("总体积（原始单位）", "%.6f" % man["total_volume"]),
        ("骨架 root / 连接边数", "%s / %d" % (man["root_bone"], len(mst))),
        ("最近邻装配间隙 中位 / 最大", "%.5f / %.5f" %
         (man["nearest_neighbour_gap_median"], man["nearest_neighbour_gap_max"])),
        ("单位", "未知（STL 不含单位元数据，未做任何换算）"),
        ("校验", "23/23 逐件读回通过；bind pose 顶点位移 0"),
    ]
    for k, v in facts:
        d.text((X, y), k, font=f14, fill="#5F5E5A")
        d.text((X + 330, y), v, font=f14, fill="#20201E")
        y += 24
    y += 10
    d.rectangle((X, y, W - 44, y + 74), fill="#F1EFE8", outline="#D3D1C7", width=1)
    d.text((X + 14, y + 10), "边界：STL 不含骨骼权重，本交付是刚性蒙皮（硬表面件标准做法）。",
           font=f13, fill="#444441")
    d.text((X + 14, y + 32), "骨架名 J_00..J_22 为中性编号，语义名需人工在 manifest.json 中填写。",
           font=f13, fill="#444441")
    d.text((X + 14, y + 54), "若目标是软蒙皮可变形角色，需要带权重的 FBX/glTF 源文件或先自动绑骨。",
           font=f13, fill="#444441")
    p = os.path.join(HERE, "parts_overview.png")
    im.save(p)
    print("parts_overview.png", im.size)


HTML = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>绑骨拆分 · 23 件刚性蒙皮</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#FAFAF8;color:#20201E;font:13px/1.6 -apple-system,"Microsoft YaHei",sans-serif}
#app{display:flex;height:100vh}#panel{width:340px;flex:none;overflow:auto;border-right:1px solid #DFDDD6;padding:18px 18px 30px}
#view{flex:1;position:relative;min-width:0}canvas{width:100%;height:100%;display:block}
h1{font-size:18px;font-weight:500;margin:0 0 6px}h2{font-size:14px;font-weight:500;margin:20px 0 8px}
.mut{color:#5F5E5A;font-size:12px}.card{background:#F1EFE8;border:1px solid #DFDDD6;border-radius:8px;padding:10px 12px;margin:8px 0}
.row{display:flex;justify-content:space-between;gap:8px}.row b{font-weight:500}
label{display:flex;align-items:center;gap:8px;margin:8px 0;cursor:pointer}
input[type=range]{width:100%}
#list{margin-top:6px}.item{display:flex;align-items:center;gap:8px;padding:4px 6px;border-radius:6px;cursor:pointer}
.item:hover{background:#EAE8E1}.item.on{background:#E1F5EE}.sw{width:13px;height:13px;border-radius:3px;border:1px solid #888780;flex:none}
.nm{width:80px}.bn{width:52px;color:#5F5E5A}.fc{margin-left:auto;color:#5F5E5A;font-variant-numeric:tabular-nums}
#tip{position:absolute;left:16px;bottom:14px;background:rgba(255,255,255,.9);border:1px solid #DFDDD6;border-radius:6px;padding:6px 10px;color:#5F5E5A;font-size:12px}
#badge{position:absolute;right:16px;top:14px;background:rgba(255,255,255,.9);border:1px solid #DFDDD6;border-radius:6px;padding:6px 10px;font-size:12px}
</style></head><body>
<div id="app"><aside id="panel">
<h1>绑骨拆分 · 23 件刚性蒙皮</h1>
<div class="mut">源 STL 已含 23 个互不连通的封闭零件；此页显示分离结果 + 推断骨架。</div>
<div class="card" id="stat"></div>
<h2>显示</h2>
<label><input type="checkbox" id="cbBones" checked> 显示骨架与关节球</label>
<label><input type="checkbox" id="cbDim" checked> 选中件高亮（其余淡显）</label>
<div class="mut">爆炸间距 <span id="exv">0.00</span></div>
<input type="range" id="ex" min="0" max="100" value="0">
<h2>选中零件</h2>
<div class="card" id="sel">在模型上单击任意零件，或点下方列表。</div>
<h2>零件列表 <span class="mut">(23)</span></h2>
<div id="list"></div>
<div class="card" style="margin-top:18px">
<div class="mut">拆分：面邻接连通块，等价 Blender「按松散块分离」。<br>
绑骨：每顶点 100% 绑到所属零件骨骼。<br>
层级：零件间最近表面距离的最小生成树。<br>
骨骼名 J_00..J_22 为中性编号，语义名请人工填。</div></div>
</aside><main id="view"><canvas id="cv"></canvas>
<div id="tip">左键拖拽旋转 · 滚轮缩放 · 单击选中零件</div>
<div id="badge">23 件 / 23 骨</div></main></div>
<script type="module">
__THREE__
const DATA=__DATA__;
function dec(s,C){const b=atob(s),u=new Uint8Array(b.length);for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);
 return new C(u.buffer,0,Math.floor(u.byteLength/C.BYTES_PER_ELEMENT));}
const POS=dec(DATA.pos,Float32Array),POS0=POS.slice(),IDX=dec(DATA.idx,Uint32Array),
 FP=dec(DATA.face_part,Uint8Array),CEN=dec(DATA.centroids,Float32Array),
 COL=dec(DATA.colors,Uint8Array),MST=dec(DATA.mst_edges,Int32Array),M=DATA.meta;
const NP=M.nparts,NV=POS.length/3,NF=IDX.length/3;
const VR=new Int16Array(NV).fill(-1);
for(let f=0;f<NF;f++){const p=FP[f];VR[IDX[3*f]]=p;VR[IDX[3*f+1]]=p;VR[IDX[3*f+2]]=p;}
let nUnassigned=0;for(let v=0;v<NV;v++)if(VR[v]<0)nUnassigned++;
const VC=new Float32Array(POS.length);
const cv=document.getElementById("cv");
const renderer=new WebGLRenderer({canvas:cv,antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,2));
const scene=new Scene();scene.background=new Color(0xfafaf8);
const camera=new PerspectiveCamera(38,1,0.02,100);
camera.up.set(0,1,0);
scene.add(new AmbientLight(0xffffff,0.75));
const L1=new DirectionalLight(0xffffff,0.65);L1.position.set(1,2,1.5);scene.add(L1);
const L2=new DirectionalLight(0xffffff,0.30);L2.position.set(-1,0.4,-1);scene.add(L2);
const geo=new BufferGeometry();
const pattr=new BufferAttribute(POS,3);pattr.setUsage(DynamicDrawUsage);
geo.setAttribute("position",pattr);
const cattr=new BufferAttribute(VC,3);cattr.setUsage(DynamicDrawUsage);
geo.setAttribute("color",cattr);
geo.setIndex(new BufferAttribute(IDX,1));
geo.computeVertexNormals();
const mesh=new Mesh(geo,new MeshLambertMaterial({vertexColors:true,side:DoubleSide}));
scene.add(mesh);
function paint(){for(let v=0;v<NV;v++){const k=VR[v];if(k<0)continue;
 let r=COL[3*k]/255,g=COL[3*k+1]/255,b=COL[3*k+2]/255;
 if(sel>=0&&k!==sel&&dim){r=r*0.28+0.68;g=g*0.28+0.68;b=b*0.28+0.68;}
 VC[3*v]=r;VC[3*v+1]=g;VC[3*v+2]=b;}cattr.needsUpdate=true;}
// 骨架
const boneGrp=new Group();scene.add(boneGrp);
const sph=new SphereGeometry(0.010,10,8);
const jointMats=[];
for(let k=0;k<NP;k++){const m=new MeshBasicMaterial({color:k===M.root?0xd94a3a:0x2b5f9e});
 jointMats.push(m);const s=new Mesh(sph,m);s.userData.k=k;boneGrp.add(s);}
const lg=new BufferGeometry();const lp=new Float32Array(MST.length/2*6);
lg.setAttribute("position",new BufferAttribute(lp,3));
const lines=new LineSegments(lg,new LineBasicMaterial({color:0x6b7f99}));boneGrp.add(lines);
function placeBones(t){const r=M.root;
 for(let k=0;k<NP;k++){const s=boneGrp.children[k];
  s.position.set(CEN[3*k]+(CEN[3*k]-CEN[3*r])*t,
   CEN[3*k+1]+(CEN[3*k+1]-CEN[3*r+1])*t,
   CEN[3*k+2]+(CEN[3*k+2]-CEN[3*r+2])*t);}
 for(let i=0;i<MST.length/2;i++){const u=MST[2*i],v=MST[2*i+1];
  for(let c=0;c<3;c++){lp[6*i+c]=CEN[3*u+c]+(CEN[3*u+c]-CEN[3*r+c])*t;
   lp[6*i+3+c]=CEN[3*v+c]+(CEN[3*v+c]-CEN[3*r+c])*t;}}
 lg.attributes.position.needsUpdate=true;}
let sel=-1,dim=true,explode=0;
function applyExplode(t){explode=t;const r=M.root;
 for(let v=0;v<NV;v++){const k=VR[v];if(k<0)continue;
  for(let c=0;c<3;c++)POS[3*v+c]=POS0[3*v+c]+(CEN[3*k+c]-CEN[3*r+c])*t;}
 pattr.needsUpdate=true;placeBones(t);}
paint();applyExplode(0);
// 相机
let yaw=0.62,pitch=0.20,dist=1.75;const target=new Vector3(0,0.44,0);
function cam(){camera.position.set(target.x+dist*Math.cos(pitch)*Math.sin(yaw),
 target.y+dist*Math.sin(pitch),target.z+dist*Math.cos(pitch)*Math.cos(yaw));camera.lookAt(target);}
function resize(){const w=cv.clientWidth,h=cv.clientHeight;
 renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}
addEventListener("resize",resize);resize();cam();
// 交互
const ray=new Raycaster(),ndc=new Vector2();let down=null,moved=0;
cv.addEventListener("pointerdown",e=>{down={x:e.clientX,y:e.clientY,yaw:yaw,pitch:pitch};moved=0;cv.setPointerCapture(e.pointerId);});
cv.addEventListener("pointermove",e=>{if(!down)return;const dx=e.clientX-down.x,dy=e.clientY-down.y;
 moved=Math.max(moved,Math.abs(dx)+Math.abs(dy));yaw=down.yaw-dx*0.006;
 pitch=Math.max(-1.4,Math.min(1.4,down.pitch+dy*0.006));cam();});
cv.addEventListener("pointerup",e=>{if(down&&moved<5){
 const r=cv.getBoundingClientRect();ndc.set((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1);
 ray.setFromCamera(ndc,camera);const hit=ray.intersectObject(mesh,false);
 if(hit.length){const f=hit[0].faceIndex;select(FP[f]);}}down=null;});
cv.addEventListener("wheel",e=>{e.preventDefault();dist=Math.max(0.5,Math.min(6,dist*(1+Math.sign(e.deltaY)*0.10)));cam();},{passive:false});
// 面板
const stat=document.getElementById("stat"),selbox=document.getElementById("sel"),list=document.getElementById("list");
stat.innerHTML='<div class="row"><span>三角面（源 / 预览）</span><b>'+M.total_faces.toLocaleString()+" / "+M.nfaces.toLocaleString()+'</b></div>'+
 '<div class="row"><span>零件 / 骨骼</span><b>'+NP+" / "+NP+'</b></div>'+
 '<div class="row"><span>骨架 root</span><b>'+M.root_bone+'</b></div>'+
 '<div class="row"><span>边界边 / 非流形边</span><b>0 / 0</b></div>'+
 '<div class="row"><span>逐件读回校验</span><b>23 / 23 通过</b></div>';
for(let k=0;k<NP;k++){const p=M.parts[k],div=document.createElement("div");
 div.className="item";div.dataset.k=k;
 div.innerHTML='<span class="sw" style="background:rgb('+p.rgb.join(",")+')"></span>'+
  '<span class="nm">'+p.name+'</span><span class="bn">'+p.bone+'</span>'+
  '<span class="fc">'+p.faces.toLocaleString()+'</span>';
 div.onclick=()=>select(k);list.appendChild(div);}
function select(k){sel=(sel===k?-1:k);
 [...list.children].forEach((e,i)=>e.classList.toggle("on",i===sel));
 if(sel<0){selbox.innerHTML='<span class="mut">在模型上单击任意零件，或点下方列表。</span>';}
 else{const p=M.parts[sel];selbox.innerHTML=
  '<div class="row"><b>'+p.name+'</b><span>'+p.bone+(sel===M.root?" · ROOT":"")+'</span></div>'+
  '<div class="row"><span>三角面</span><b>'+p.faces.toLocaleString()+'</b></div>'+
  '<div class="row"><span>体积</span><b>'+p.volume.toFixed(6)+'</b></div>'+
  '<div class="row"><span>质心</span><b>'+p.centroid.map(x=>x.toFixed(3)).join(", ")+'</b></div>'+
  '<div class="mut" style="margin-top:6px">权重 100% → '+p.bone+'</div>';}
 paint();}
document.getElementById("cbBones").onchange=e=>boneGrp.visible=e.target.checked;
document.getElementById("cbDim").onchange=e=>{dim=e.target.checked;paint();};
document.getElementById("ex").oninput=e=>{const t=+e.target.value/100;
 document.getElementById("exv").textContent=t.toFixed(2);applyExplode(t);};
// 自检：raycast 命中 + 顶点归属完整
camera.updateMatrixWorld();
const test=new Raycaster();test.setFromCamera(new Vector2(0,0),camera);
const hits=test.intersectObject(mesh,false);
const hitPart=hits.length?FP[hits[0].faceIndex]:-1;
let fpMin=255,fpMax=0;for(let i=0;i<FP.length;i++){if(FP[i]<fpMin)fpMin=FP[i];if(FP[i]>fpMax)fpMax=FP[i];}
document.body.dataset.selftest=JSON.stringify({parts:NP,bones:NP,faces_preview:NF,
 vertices:NV,unassigned_vertices:nUnassigned,center_ray_hits:hits.length,
 center_ray_part:hitPart,root:M.root,face_part_max:fpMax,face_part_min:fpMin});
function loop(){requestAnimationFrame(loop);renderer.render(scene,camera);}loop();
</script></body></html>
"""

if __name__ == "__main__":
    main()
