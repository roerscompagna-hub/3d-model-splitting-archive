# -*- coding: utf-8 -*-
"""R1 收尾：用 Blender DECIMATE 的**闭合曲面 LOD** 生成单文件离线查看器。
替换掉旧版「抽面 LOD」（5.25% 面、留孔洞 → 颗粒感主因之一）。

数据同源：parts_lod.glb（Blender 导出，23 个独立闭合网格，104,688 面）
         + manifest.json（配色 / 骨架层级 / 逐件量测）
法线：直接用 LOD 网格的平滑顶点法线，不再 computeVertexNormals。
另产出 光滑外壳对照总览.png（flat / smooth / bevel / exploded 四联 + 实测数字）。
"""
import base64
import json
import os
import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
THREE = r"<LOCAL_PATH>\4-研究调研与文献\09-最小证伪实验\vendor\three.module.js"


def b64(a):
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode("ascii")


def font(sz):
    for p in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            pass
    return ImageFont.load_default()


def make_overview():
    f13, f16, f20 = font(13), font(16), font(20)
    panels = [("blender_flat.png", "① Flat Shading（源 STL 口径）", "use_smooth=0%，颗粒/棱面感"),
              ("blender_smooth.png", "② Shade Smooth + Weighted Normal", "仅改着色，轮廓未动"),
              ("blender_bevel.png", "③ 尖锐边倒圆角 Bevel", "width 被 clamp 钳死，收益 0.95%"),
              ("blender_exploded.png", "④ 爆炸态（23 件分离）", "闭合 LOD 无抽面孔洞")]
    W, H = 2 * 560 + 30, 2 * (560 + 56) + 250
    im = Image.new("RGB", (W, H), "#F7F6F2")
    d = ImageDraw.Draw(im)
    d.text((20, 12), "光滑外壳 · 四联对照（Blender 4.4.3 / Eevee Next / 同相机同灯光）",
           font=f20, fill="#1E1E1C")
    d.text((20, 42), "源 STL 1,745,172 面 · 23 个封闭零件 · 装配间隙中位 0.00021（原始单位）",
           font=f13, fill="#6A6862")
    for i, (fn, title, sub) in enumerate(panels):
        p = os.path.join(HERE, fn)
        if not os.path.exists(p):
            continue
        pic = Image.open(p).convert("RGB").resize((560, 560), Image.LANCZOS)
        x, y = 15 + (i % 2) * 570, 72 + (i // 2) * 616
        im.paste(pic, (x, y))
        d.text((x + 4, y + 564), title, font=f16, fill="#1E1E1C")
        d.text((x + 4, y + 586), sub, font=f13, fill="#7A7870")
    y0 = 72 + 2 * 616 + 6
    d.line([(20, y0), (W - 20, y0)], fill="#D5D3CA", width=1)
    y0 += 12
    lines = [
        "实测：flat↔smooth 平均像素差 0.0962（仅 0.97% 像素），smooth↔bevel 0.0713（0.95%）",
        "→ 着色平滑与倒圆角都不是「棱角」的主因；主因是显示链路（抽面孔洞/点云渲染）",
        "→ 分色按连通块硬赋值，边界只能沿三角网格边走，故呈折线而非平滑曲线",
        "修复：闭合曲面 LOD（DECIMATE 104,688 面，23/23 闭合流形，无抽面孔洞）+ 平滑顶点法线",
    ]
    for t in lines:
        d.text((20, y0), t, font=f13, fill="#3A3834")
        y0 += 22
    out = os.path.join(HERE, "光滑外壳-四联对照.png")
    im.save(out)
    print("overview", out, os.path.getsize(out), "B")


def main():
    import sys
    glb = sys.argv[1] if len(sys.argv) > 1 else "parts_lod.glb"
    out_name = sys.argv[2] if len(sys.argv) > 2 else "parts_viewer_lod.html"
    skip_overview = "--no-overview" in sys.argv
    man = json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))
    parts = man["parts"]
    s = trimesh.load(os.path.join(HERE, glb), force="scene")
    # geometry 名形如 part_00_mesh.001，按数字排序对齐 rank
    keys = sorted(s.geometry.keys(), key=lambda k: int(k.split("_")[1].split(".")[0]))
    assert len(keys) == len(parts) == 23, len(keys)
    pv, pn, pc, pf, fp = [], [], [], [], []
    watertight = []
    voff = 0
    for i, k in enumerate(keys):
        g = s.geometry[k]
        V = np.asarray(g.vertices, np.float32)
        F = np.asarray(g.faces, np.int64)
        N = np.asarray(g.vertex_normals, np.float32)
        rgb = np.asarray(parts[i]["rgb"], np.uint8)
        pv.append(V)
        pn.append(N)
        pc.append(np.tile(rgb, (len(V), 1)))
        pf.append((F + voff).astype(np.uint32))
        fp.append(np.full(len(F), i, np.uint8))
        watertight.append(bool(g.is_watertight))
        voff += len(V)
    POS = np.concatenate(pv)
    NRM = np.concatenate(pn)
    COL = np.concatenate(pc).astype(np.uint8)
    IDX = np.concatenate(pf).reshape(-1)
    FP = np.concatenate(fp)
    NF = len(FP)
    # 闭合性硬校验：每条无向边恰好 2 面
    e = np.concatenate([np.stack([IDX[0::3], IDX[1::3]], 1),
                        np.stack([IDX[1::3], IDX[2::3]], 1),
                        np.stack([IDX[2::3], IDX[0::3]], 1)])
    e.sort(axis=1)
    code = e[:, 0].astype(np.int64) * voff + e[:, 1].astype(np.int64)
    cnt = np.unique(code, return_counts=True)[1]
    n_boundary = int((cnt == 1).sum())
    n_nonmanifold = int((cnt > 2).sum())
    print("LOD: verts=%d faces=%d  watertight=%d/23  boundary_edges=%d  nonmanifold=%d" % (
        len(POS), NF, sum(watertight), n_boundary, n_nonmanifold))
    # 质心 Z-up -> Y-up
    cen = np.array([p["centroid"] for p in parts], np.float32)
    cen = np.column_stack([cen[:, 0], cen[:, 2], -cen[:, 1]]).astype(np.float32)
    # 骨架 MST 边（rank 索引）
    r2i = {b["name"]: i for i, b in enumerate(man["bones"])}
    mst = []
    for i, b in enumerate(man["bones"]):
        if b["parent"]:
            mst.append([r2i[b["parent"]], i])
    MST = np.asarray(mst, np.int32)

    data = dict(
        pos=b64(POS), nrm=b64(NRM), col=b64(COL), idx=b64(IDX),
        face_part=b64(FP), centroids=b64(cen), mst_edges=b64(MST),
        meta=dict(nparts=23, nfaces=NF, nverts=len(POS),
                  watertight_parts=int(sum(watertight)),
                  boundary_edges=n_boundary, nonmanifold_edges=n_nonmanifold,
                  total_faces=man["topology"]["faces"],
                  lod_ratio=round(NF / man["topology"]["faces"], 5),
                  root_bone=man["root_bone"],
                  parts=[dict(name=p["name"], bone=p["bone"], faces=p["faces"],
                              volume=p["volume"], rgb=p["rgb"]) for p in parts]),
    )
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    html = HTML.replace("__THREE__", open(THREE, encoding="utf-8").read()) \
               .replace("__DATA__", payload)
    out = os.path.join(HERE, out_name)
    open(out, "w", encoding="utf-8").write(html)
    js = html.split('<script type="module">', 1)[1].split("</script>", 1)[0]
    open(os.path.join(HERE, "_check_lod.mjs"), "w", encoding="utf-8").write(js)
    print("viewer", out, "%.2f MB" % (os.path.getsize(out) / 1e6))
    if not skip_overview:
        make_overview()
    json.dump(dict(glb=glb, lod_faces=NF, lod_verts=len(POS),
                   watertight_parts=int(sum(watertight)),
                   boundary_edges=n_boundary, nonmanifold_edges=n_nonmanifold,
                   old_preview_faces=91610, old_preview_ratio=91610 / man["topology"]["faces"]),
              open(os.path.join(HERE, "lod_viewer_report_" + glb.replace(".glb", "") + ".json"),
                   "w", encoding="utf-8"), ensure_ascii=False, indent=2)


HTML = r"""<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<title>23 件 · 光滑外壳查看器（闭合 LOD）</title>
<style>
*{box-sizing:border-box}body{margin:0;font:14px/1.6 -apple-system,"Microsoft YaHei",sans-serif;color:#20201e;background:#fafaf8}
#wrap{display:flex;height:100vh}
aside{width:330px;padding:18px;overflow:auto;border-right:1px solid #e3e1d9;background:#fff}
h1{font-size:17px;margin:0 0 4px}h2{font-size:14px;margin:18px 0 8px}
.mut{color:#88857c;font-size:12px}
.card{background:#f5f4ef;border:1px solid #e6e4dc;border-radius:8px;padding:10px 12px;margin:10px 0}
#stats{font-variant-numeric:tabular-nums}
#stats b{font-size:15px}
#list div{padding:3px 6px;border-radius:5px;cursor:pointer;display:flex;align-items:center;gap:7px}
#list div:hover{background:#f0efe9}#list div.on{background:#e8ecf5}
.sw{width:11px;height:11px;border-radius:3px;flex:none}
main{flex:1;position:relative;min-width:0}
canvas{display:block;width:100%;height:100%}
#tip{position:absolute;left:14px;bottom:14px;background:rgba(255,255,255,.9);
 border:1px solid #e3e1d9;padding:6px 10px;border-radius:6px;font-size:12px;color:#55524a}
#badge{position:absolute;right:14px;top:14px;background:rgba(255,255,255,.9);
 border:1px solid #e3e1d9;padding:6px 10px;border-radius:6px;font-size:12px}
#sel{position:absolute;left:14px;top:14px;background:#fff;border:1px solid #e3e1d9;
 padding:8px 12px;border-radius:6px;font-size:12px;display:none}
</style></head><body><div id="wrap">
<aside>
<h1>23 件 · 光滑外壳</h1>
<div class="mut">闭合曲面 LOD（DECIMATE），非抽面；无孔洞</div>
<div class="card" id="stats"></div>
<h2>零件列表 <span class="mut">(23)</span></h2><div id="list"></div>
<div class="card" style="margin-top:18px"><div class="mut">
法线：LOD 平滑顶点法线（来自 Blender）。<br>
分色：按连通块硬赋值，边界沿网格边 → 折线。<br>
骨架：23 骨刚性绑定，层级由几何 MST 推断。<br>
单位未知，保持源 STL 原始坐标。</div></div>
</aside>
<main><canvas id="cv"></canvas>
<div id="tip">左键拖拽旋转 · 滚轮缩放 · 单击选中零件 · 按 F 切平面/光滑着色</div>
<div id="badge">23 件 / 23 骨</div><div id="sel"></div></main></div>
<script type="module">
__THREE__
const DATA=__DATA__;
function dec(s,C){const b=atob(s),u=new Uint8Array(b.length);for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);
 return new C(u.buffer,0,Math.floor(u.byteLength/C.BYTES_PER_ELEMENT));}
const POS=dec(DATA.pos,Float32Array),NRM=dec(DATA.nrm,Float32Array),COL=dec(DATA.col,Uint8Array),
 IDX=dec(DATA.idx,Uint32Array),FP=dec(DATA.face_part,Uint8Array),
 CEN=dec(DATA.centroids,Float32Array),MST=dec(DATA.mst_edges,Int32Array),M=DATA.meta;
const NP=M.nparts,NF=M.nfaces,NV=M.nverts;
const cv=document.getElementById("cv");
const renderer=new WebGLRenderer({canvas:cv,antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,2));
renderer.outputColorSpace=SRGBColorSpace;
const scene=new Scene();scene.background=new Color(0xf3f3f0);
const camera=new PerspectiveCamera(34,1,0.001,100);
const target=new Vector3(0,0.44,0);
let yaw=0.62,pitch=0.18,dist=2.35;
const geo=new BufferGeometry();
geo.setAttribute("position",new BufferAttribute(POS,3));
geo.setAttribute("normal",new BufferAttribute(NRM,3));
const cfl=new Float32Array(NV*3);
for(let i=0;i<NV*3;i++)cfl[i]=COL[i]/255;
geo.setAttribute("color",new BufferAttribute(cfl,3));
geo.setIndex(new BufferAttribute(IDX,1));
geo.computeBoundingSphere();
const mat=new MeshPhongMaterial({vertexColors:true,shininess:42,
 specular:new Color(0x3a3a3a),side:DoubleSide,flatShading:false});
const mesh=new Mesh(geo,mat);scene.add(mesh);
scene.add(new AmbientLight(0xffffff,0.62));
const l1=new DirectionalLight(0xffffff,0.85);l1.position.set(1.2,1.8,1.4);scene.add(l1);
const l2=new DirectionalLight(0xffffff,0.32);l2.position.set(-1.3,0.6,-1.0);scene.add(l2);
// 骨架连线
const bp=[];for(let e=0;e<MST.length;e+=2){const a=MST[e],b=MST[e+1];
 bp.push(CEN[3*a],CEN[3*a+1],CEN[3*a+2],CEN[3*b],CEN[3*b+1],CEN[3*b+2]);}
const bg=new BufferGeometry();bg.setAttribute("position",new BufferAttribute(new Float32Array(bp),3));
const bones=new LineSegments(bg,new LineBasicMaterial({color:0x8892a6,transparent:true,opacity:0.75}));
scene.add(bones);
// 统计
document.getElementById("stats").innerHTML=
 "<b>"+NP+"</b> 件 / <b>"+NF.toLocaleString()+"</b> 面<br>"+
 "<span class='mut'>完整模型 "+M.total_faces.toLocaleString()+" 面 · LOD "+(100*M.lod_ratio).toFixed(2)+"%<br>"+
 "闭合零件 <b>"+M.watertight_parts+"/23</b> · 边界边 "+M.boundary_edges+
 " · 非流形 "+M.nonmanifold_edges+"<br>旧抽面预览 91,610 面（留孔洞）→ 本版 0 孔洞</span>";
const list=document.getElementById("list");
M.parts.forEach((p,i)=>{const el=document.createElement("div");el.dataset.i=i;
 const c=p.rgb.map(x=>x.toString(16).padStart(2,"0")).join("");
 el.innerHTML="<span class='sw' style='background:#"+c+"'></span>"+p.name+
   " <span class='mut'>"+p.faces.toLocaleString()+" 面 · "+p.bone+"</span>";
 el.onclick=()=>selectPart(i,el);list.appendChild(el);});
let sel=-1;
function selectPart(i,el){sel=i;
 document.querySelectorAll("#list div").forEach(x=>x.classList.remove("on"));
 if(el)el.classList.add("on");
 const box=document.getElementById("sel");box.style.display="block";
 const p=M.parts[i];box.innerHTML="<b>"+p.name+"</b> · "+p.bone+"<br>"+
  p.faces.toLocaleString()+" 面 · 体积 "+p.volume.toFixed(6);}
// 交互
let drag=false,lx=0,ly=0;
cv.addEventListener("pointerdown",e=>{drag=true;lx=e.clientX;ly=e.clientY;});
window.addEventListener("pointerup",()=>drag=false);
cv.addEventListener("pointermove",e=>{if(!drag)return;
 yaw+=(e.clientX-lx)*0.006;pitch=Math.max(-1.3,Math.min(1.3,pitch+(e.clientY-ly)*0.006));
 lx=e.clientX;ly=e.clientY;});
cv.addEventListener("wheel",e=>{e.preventDefault();dist=Math.max(0.7,Math.min(6,dist*(1+Math.sign(e.deltaY)*0.08)));},{passive:false});
let downX=0,downY=0;
cv.addEventListener("pointerdown",e=>{downX=e.clientX;downY=e.clientY;});
cv.addEventListener("click",e=>{if(Math.hypot(e.clientX-downX,e.clientY-downY)>4)return;
 const r=new Raycaster();const rc=cv.getBoundingClientRect();
 r.setFromCamera(new Vector2(((e.clientX-rc.left)/rc.width)*2-1,
                             -((e.clientY-rc.top)/rc.height)*2+1),camera);
 const h=r.intersectObject(mesh,false);
 if(h.length){const i=FP[h[0].faceIndex];selectPart(i,document.querySelector("#list div[data-i='"+i+"']"));}
 else {sel=-1;document.getElementById("sel").style.display="none";
  document.querySelectorAll("#list div").forEach(x=>x.classList.remove("on"));}});
window.addEventListener("keydown",e=>{if(e.key==="f"||e.key==="F"){mat.flatShading=!mat.flatShading;mat.needsUpdate=true;}});
function frame(){requestAnimationFrame(frame);
 const cx=target.x+dist*Math.cos(pitch)*Math.sin(yaw),
       cy=target.y+dist*Math.sin(pitch),
       cz=target.z+dist*Math.cos(pitch)*Math.cos(yaw);
 camera.position.set(cx,cy,cz);camera.lookAt(target);
 const w=cv.clientWidth,h=cv.clientHeight;
 if(cv.width!==Math.floor(w*renderer.getPixelRatio())||cv.height!==Math.floor(h*renderer.getPixelRatio())){
  renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}
 renderer.render(scene,camera);}
frame();
// 自检
const test=new Raycaster();
camera.position.set(target.x+dist*Math.cos(pitch)*Math.sin(yaw),target.y+dist*Math.sin(pitch),
 target.z+dist*Math.cos(pitch)*Math.cos(yaw));camera.lookAt(target);camera.updateMatrixWorld();
test.setFromCamera(new Vector2(0,0),camera);
const hits=test.intersectObject(mesh,false);
document.body.dataset.selftest=JSON.stringify({parts:NP,faces:NF,verts:NV,
 watertight_parts:M.watertight_parts,boundary_edges:M.boundary_edges,
 nonmanifold_edges:M.nonmanifold_edges,central_ray_hit:hits.length>0,
 lod_ratio:M.lod_ratio,flat_shading_default:mat.flatShading});
</script></body></html>"""


if __name__ == "__main__":
    main()
