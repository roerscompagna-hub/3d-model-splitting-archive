"""生成分色 3MF 与单文件离线 3D 打印手册。

产出：
- astronaut_kid_14parts.3mf   14 个独立 object + 14 色 basematerials，供切片软件分色导入
- print_manual.html            单文件离线（内联 three.js / 简化网格 / A4 识别图），
                               可旋转、切单件、爆炸、切两套配色，浏览器 Ctrl+P 直接出纸面文档
- README.md                    用法、口径、限定

数字全部现场取 print_data.json / assembly_check.json / manifest.json，不硬编码。
"""
import os, json, base64, zipfile, time
import xml.etree.ElementTree as ET
import numpy as np
import trimesh

ROOT = r"<LOCAL_PATH>"
SRC = os.path.join(ROOT, "04-分件结构分析", "parts_struct")
OUT = os.path.join(ROOT, "11-分件打印交付包")
THREE = os.path.join(ROOT, "09-最小证伪实验", "vendor", "three.module.js")
NS = "htt<LOCAL_PATH>"

t0 = time.time()
man = json.load(open(os.path.join(SRC, "manifest.json"), encoding="utf-8"))
data = json.load(open(os.path.join(OUT, "print_data.json"), encoding="utf-8"))
parts, rows, summary = man["parts"], data["rows"], data["summary"]
K = len(parts)


def hx(c):
    return "#" + "".join(f"{max(0, min(255, int(round(v * 255)))):02X}" for v in c) + "FF"


def xml_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ==================== 1. 分色 3MF ====================
def make_3mf(path):
    ct = ('<?xml version="1.0" encoding="UTF-8"?>\n'
          '<Types xmlns="htt<LOCAL_PATH>">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Relationships xmlns="htt<LOCAL_PATH>">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
            'Type="htt<LOCAL_PATH>"/>'
            '</Relationships>')

    buf = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<model unit="millimeter" xml:lang="zh-CN" xmlns="{NS}">',
           '<metadata name="Application">WorkBuddy print delivery</metadata>',
           '<metadata name="Title">astronaut_kid 14 parts</metadata>',
           '<metadata name="Description">14 shell parts, 1.2mm wall, zero-clearance fit — '
           'offset mating faces 0.15-0.25mm before printing for assembly</metadata>',
           '<resources>', '<basematerials id="1">']
    for i, r in enumerate(rows):
        label = f"{i:02d} {r['cn']} {r['filament']}"
        buf.append('<base name="%s" displaycolor="%s"/>' %
                   (xml_escape(label), hx(r["filament_rgb"])))
    buf.append('</basematerials>')

    total_v = total_t = 0
    orig_counts = []
    build = []
    for i, p in enumerate(parts):
        m = trimesh.load(os.path.join(SRC, p["file"]))
        vs = np.asarray(m.vertices, np.float64)
        fs = np.asarray(m.faces, np.int64)
        oid = 2 + i
        oname = f"{i:02d}_{p['name']}_{p['cn']}"
        buf.append('<object id="%d" type="model" pid="1" p1="%d" name="%s">' %
                   (oid, i, xml_escape(oname)))
        buf.append('<mesh><vertices>')
        buf.extend(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>'
                   for x, y, z in vs)
        buf.append('</vertices><triangles>')
        buf.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}" pid="1" p1="{i}"/>'
                   for a, b, c in fs)
        buf.append('</triangles></mesh></object>')
        build.append(f'<item objectid="{oid}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>')
        total_v += len(vs)
        total_t += len(fs)
        orig_counts.append(len(fs))
    buf.append('</resources><build>')
    buf.extend(build)
    buf.append('</build></model>')
    model = "\n".join(buf)

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model)

    # 结构级校验（未在切片软件中实测导入，见 README 限定）
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    q = lambda t: root.findall(f".//{{{NS}}}{t}")
    assert len(q("object")) == K and len(q("base")) == K and len(q("item")) == K
    assert len(q("triangle")) == total_t and len(q("vertex")) == total_v
    assert all(e.get("pid") == "1" and e.get("p1") for e in q("triangle"))
    assert sorted({int(e.get("p1")) for e in q("triangle")}) == list(range(K))
    # 几何读回对照：确认写进 3MF 后没丢面、没并件
    scene = trimesh.load(path)
    assert isinstance(scene, trimesh.Scene), "3MF 应读回多部件 Scene"
    geos = list(scene.geometry.values())
    assert len(geos) == K, f"读回 {len(geos)} 件，应为 {K}"
    per_part = [dict(part=p["name"], stl_faces=int(n),
                     readback_faces=int(len(g.faces)))
                for p, n, g in zip(parts, orig_counts, geos)]
    assert all(r["stl_faces"] == r["readback_faces"] for r in per_part)
    return dict(objects=K, materials=K, triangles=total_t, vertices=total_v,
                model_xml_bytes=len(model.encode("utf-8")),
                zip_bytes=os.path.getsize(path),
                trimesh_readback_geometries=len(geos),
                per_part_face_match=True, per_part=per_part,
                note="结构级校验 + trimesh 读回；未在切片软件中实测导入")


info3mf = make_3mf(os.path.join(OUT, "astronaut_kid_14parts.3mf"))
print(f"[3mf] {info3mf}", flush=True)

# ==================== 2. 单文件离线 3D 手册 ====================
z = np.load(os.path.join(OUT, "mesh_preview.npz"))
PV, PF, PPID = z["verts"], z["faces"], z["pid"]
NF = len(PF)
Q = 100  # 量化尺度：模型 ±50mm → int16 内，精度 0.01mm
POS = np.ascontiguousarray(PV[PF], np.float32)
b64pos = base64.b64encode(np.ascontiguousarray((POS * Q).astype(np.int16)).tobytes()).decode("ascii")
b64pid = base64.b64encode(np.ascontiguousarray(PPID).tobytes()).decode("ascii")

# 每件面区间（mesh_preview 按零件顺序拼接，PPID 分段常数）
cuts = np.flatnonzero(np.diff(PPID)) + 1
bounds = np.concatenate([[0], cuts, [NF]])
groups = [[int(bounds[i]), int(bounds[i + 1] - bounds[i])] for i in range(K)]
assert sum(g[1] for g in groups) == NF and len(groups) == K

sheet_b64 = base64.b64encode(open(os.path.join(OUT, "parts_id_sheet.png"), "rb").read()).decode("ascii")
three_src = open(THREE, encoding="utf-8").read()

JS_ROWS = json.dumps([dict(
    idx=r["idx"], cn=r["cn"], en=r["en"], file=r["file"], faces=r["faces"],
    ext=" × ".join(f"{x:.1f}" for x in r["extents_mm"]),
    vol=f"{r['volume_cm3']:.2f}", mass=f"{r['mass_upper_g']:.2f}",
    place=r["placement"], risk=r["risk"], fil=r["filament"],
    nb=r["n_neighbors"], neighbors=r["neighbors"],
    scr=r["screen_rgb"], filrgb=r["filament_rgb"]) for r in rows], ensure_ascii=False)
JS_SUM = json.dumps(dict(
    touch=summary["n_touch_pairs"], gap=summary["median_seam_gap_mm"],
    intr=summary["n_intruding_pairs"], maxintr=summary["max_intrusion"],
    wall=data["wall_mm"], height=data["total_height_mm"], vol=data["total_volume_cm3"],
    seam=data["seam_edges"], seamfrac=data["seam_frac"]), ensure_ascii=False)

# 打印页的作业单表格（HTML 版本，数字现场取）
tr_html = []
for r in rows:
    tr_html.append(
        f"<tr><td>{r['idx']:02d}</td><td>{r['cn']}</td><td>{r['file']}</td>"
        f"<td>{'×'.join(f'{x:.0f}' for x in r['extents_mm'])}</td>"
        f"<td>{r['volume_cm3']:.2f}</td><td>{r['mass_upper_g']:.2f}</td>"
        f"<td>{r['placement']}</td><td>{r['risk']}</td><td>{r['filament']}</td>"
        f"<td>{r['n_neighbors']}</td></tr>")
TABLE = "\n".join(tr_html)

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>宇航员公仔 · 14 件打印手册</title>
<style>
:root{--bg:#14171e;--card:#20242e;--fg:#eef1f8;--mut:#9ba4b6;--line:#3a404c;
 --cyan:#56d6e0;--org:#ffb254;--red:#f26060;--green:#6cd89a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font-family:"Microsoft YaHei",system-ui,sans-serif}
#app{height:100vh;display:flex;flex-direction:column}
header{padding:12px 20px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:14px;flex:none}
h1{font-size:19px;margin:0 16px 0 0;font-weight:700}
.sub{font-size:12px;color:var(--mut)}
.btn{background:#2b313d;border:1px solid var(--line);color:var(--fg);border-radius:5px;
 padding:7px 12px;font-size:12px;cursor:pointer;font-family:inherit}
.btn:hover{background:#39414f}.btn.on{background:#1c4b52;border-color:var(--cyan);color:#cdfaff}
.btn.print{background:#1d5c3c;border-color:#3d9c68;color:#dcffe9;font-weight:700}
main{flex:1;display:flex;min-height:0}
#side{width:300px;flex:none;border-right:1px solid var(--line);display:flex;flex-direction:column;min-height:0}
#list{overflow-y:auto;flex:1;min-height:0;padding:8px 10px}
.item{display:flex;align-items:center;gap:9px;padding:6px 8px;border-radius:5px;cursor:pointer;font-size:13px}
.item:hover{background:#2b313d}.item.on{background:#1c4b52}
.sw{width:15px;height:15px;border-radius:3px;flex:none;border:1px solid #ffffff22}
.id{color:var(--mut);font-variant-numeric:tabular-nums;width:24px;flex:none}
.nm{flex:1}
#detail{padding:10px 14px;border-top:1px solid var(--line);flex:none;max-height:300px;overflow-y:auto;font-size:12px;line-height:1.75}
#detail h2{font-size:17px;margin:0 0 8px}
.kv{display:flex;justify-content:space-between;gap:10px;border-bottom:1px dashed #333a47;padding:2px 0}
.kv span{color:var(--mut)}.kv b{font-weight:600;text-align:right}
.warnbox{margin:10px 12px;padding:9px 11px;border:1px solid #7a5a2a;border-radius:5px;
 background:#2b2418;color:var(--org);font-size:11px;line-height:1.65;flex:none}
.note{margin:8px 12px 12px;font-size:11px;color:var(--mut);line-height:1.6;flex:none}
#view{flex:1;position:relative;min-width:0}
canvas{display:block;width:100%;height:100%}
#hud{position:absolute;right:14px;top:12px;font-size:11px;color:var(--mut);text-align:right;line-height:1.6}
#tip{position:absolute;left:14px;bottom:12px;font-size:11px;color:var(--mut);line-height:1.6}
#printout{display:none}
/* ?print=1 屏幕模拟打印布局，仅用于自检纸面文档；不影响真实 @media print */
html.forceprint body{background:#fff;color:#111}
html.forceprint #app{display:none}
html.forceprint #printout{display:block;color:#111;font-family:"Microsoft YaHei",sans-serif}
html.forceprint .page1 img{width:210mm;height:297mm;display:block}
html.forceprint .page2{padding:14mm 12mm;font-size:10pt;background:#fff}
html.forceprint .page2 h2{font-size:16pt;margin:0 0 8pt}
html.forceprint .page2 p{line-height:1.6;margin:5pt 0}
html.forceprint table{border-collapse:collapse;width:100%;font-size:8.5pt;margin-top:8pt}
html.forceprint th,html.forceprint td{border:1px solid #999;padding:3pt 4pt;text-align:left}
html.forceprint th{background:#eee}
html.forceprint .warn{border:1px solid #c90;padding:6pt;margin-top:10pt;line-height:1.5}
@media print{
 @page{size:A4;margin:0}
 body{background:#fff;color:#111}
 #app{display:none}
 #printout{display:block;font-family:"Microsoft YaHei",sans-serif;color:#111}
 .page1{padding:0;margin:0}
 .page1 img{width:210mm;height:297mm;display:block}
 .page2{padding:14mm 12mm;font-size:10pt;page-break-before:always}
 .page2 h2{font-size:16pt;margin:0 0 8pt}
 .page2 p{line-height:1.6;margin:5pt 0}
 table{border-collapse:collapse;width:100%;font-size:8.5pt;margin-top:8pt}
 th,td{border:1px solid #999;padding:3pt 4pt;text-align:left}
 th{background:#eee}
 .warn{border:1px solid #c90;padding:6pt;margin-top:10pt;line-height:1.5}
}
</style></head><body>
<div id="app">
<header>
 <h1>宇航员公仔 · 14 件打印手册</h1>
 <span class="sub">单文件离线 · 3D 可旋转 · Ctrl+P 出纸面文档</span>
 <button class="btn on" id="bAll">整体</button>
 <button class="btn" id="bExp">分件陈列</button>
 <button class="btn on" id="bScr">类别色</button>
 <button class="btn" id="bFil">耗材色</button>
 <button class="btn" id="bReset">重置视角</button>
 <button class="btn print" onclick="window.print()">打印手册 / 识别图</button>
</header>
<main>
 <div id="side">
  <div id="list"></div>
  <div id="detail"></div>
  <div class="warnbox" id="warn"></div>
  <div class="note" id="note"></div>
 </div>
 <div id="view"><canvas id="cv"></canvas>
  <div id="hud"></div>
  <div id="tip">左键拖动旋转 · 滚轮缩放 · 点左侧列表单独查看某件<br>
   <span style="color:var(--cyan)">类别色 = 你截图里的彩虹色</span> ·
   <span style="color:var(--org)">耗材色 = 建议打印配色（3MF 用的这套）</span></div>
 </div>
</main>
</div>

<div id="printout">
 <div class="page1"><img src="data:image/png;base64,__SHEET__" alt="A4 分件识别图"></div>
 <div class="page2">
  <h2>打印作业单（第 2 页）</h2>
  <p>共 14 件，壁厚 __WALL__ mm 薄壳，总高 __HEIGHT__ mm，合计体积 __VOL__ cm³。
  材料上界按 100% 实心 PLA 密度 1.24 g/cm³ 计算，<b>不是实际用量</b>；FDM 需按填充率 / 壁厚 / 支撑另算。</p>
  <table><thead><tr><th>#</th><th>部件</th><th>文件</th><th>尺寸 mm</th><th>体积 cm³</th>
   <th>材料上界 g</th><th>摆放</th><th>风险</th><th>建议耗材色</th><th>邻接</th></tr></thead>
   <tbody>__TABLE__</tbody></table>
  <div class="warn"><b>打印前必读</b><br>
  1. 贴合分界面 __TOUCH__ 对，中位间隙 __GAP__ mm；内侵 __INTR__ 对，最大 __MAXINTR__ mm —— 1:1 打印会顶死。<br>
  2. 要能装：分件阶段给配合面做单侧 0.15~0.25 mm 偏置，并补定位榫与装配顺序；本包未修改原始 STL。<br>
  3. 全部件水密、无非流形，可切片；壁厚仅 __WALL__ mm，0.4 mm 喷嘴建议 ≥3 条外壁。<br>
  4. 屏幕截图里的彩虹色是类别区分色，与建议耗材色不是一回事；分色 3MF 用后者。</div>
  <p style="margin-top:12pt;color:#555">数据来源：manifest.json / assembly_check.json / print_data.json，全部现场实测；
  结构级校验通过，未在切片软件中实测 3MF 导入。</p>
 </div>
</div>

<script>window.addEventListener("error",function(e){
 document.documentElement.setAttribute("data-js-error",String(e.message||e.error||"unknown"));});</script>
<script type="module">
__INLINE_THREE_SRC__
/* ==================== 应用层 ==================== */
const ROWS = __ROWS__, SUM = __SUM__, GROUPS = __GROUPS__, NF = __NF__, Q = __Q__;
function dec(s){const b=atob(s),u=new Uint8Array(b.length);
 for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return u;}
const qi=new Int16Array(dec("__B64POS__").buffer);
const POS0=new Float32Array(qi.length);
for(let i=0;i<qi.length;i++)POS0[i]=qi[i]/Q;
const PID=dec("__B64PID__");
const CEN=new Float32Array(NF*3);
for(let f=0;f<NF;f++){const o=9*f;
 CEN[3*f]=(POS0[o]+POS0[o+3]+POS0[o+6])/3;
 CEN[3*f+1]=(POS0[o+1]+POS0[o+4]+POS0[o+7])/3;
 CEN[3*f+2]=(POS0[o+2]+POS0[o+5]+POS0[o+8])/3;}
const PART_CEN=[];
for(const g of GROUPS){let x=0,y=0,z=0;
 for(let f=g[0];f<g[0]+g[1];f++){x+=CEN[3*f];y+=CEN[3*f+1];z+=CEN[3*f+2];}
 PART_CEN.push([x/g[1],y/g[1],z/g[1]]);}
let gx=0,gy=0,gz=0;for(const c of PART_CEN){gx+=c[0];gy+=c[1];gz+=c[2];}
const GC=[gx/14,gy/14,gz/14];

const cv=document.getElementById("cv");
const renderer=new WebGLRenderer({canvas:cv,antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,2));
const scene=new Scene();scene.background=new Color(0x14171e);
const camera=new PerspectiveCamera(38,1,0.5,2000);camera.up.set(0,0,1);
// 弱光照：过强会把浅色耗材色冲成一片白，也会压掉类别色之间的可分辨度
scene.add(new AmbientLight(0xffffff,0.58));
const dl=new DirectionalLight(0xffffff,0.52);dl.position.set(-40,-70,90);scene.add(dl);
const dl2=new DirectionalLight(0x88aaff,0.12);dl2.position.set(60,40,-30);scene.add(dl2);

const geo=new BufferGeometry();
const pos=new Float32Array(POS0);
geo.setAttribute("position",new BufferAttribute(pos,3));
const col=new Float32Array(NF*9);
geo.setAttribute("color",new BufferAttribute(col,3));
geo.computeVertexNormals();
const mat=new MeshLambertMaterial({vertexColors:true,side:DoubleSide});
const mesh=new Mesh(geo,mat);scene.add(mesh);

let colorMode=0; // 0=类别色（与你截图一致，默认） 1=建议耗材色（3MF 用的这套）
function palette(){
 for(let f=0;f<NF;f++){
  const c=colorMode===0?ROWS[PID[f]].scr:ROWS[PID[f]].filrgb;
  const o=9*f;
  for(let v=0;v<3;v++){col[o+3*v]=c[0];col[o+3*v+1]=c[1];col[o+3*v+2]=c[2];}}
 geo.attributes.color.needsUpdate=true;}
palette();

let mode="all", sel=-1, explode=0;
function apply(){
 const p=geo.attributes.position.array;
 for(let i=0;i<p.length;i++)p[i]=POS0[i];
 if(mode==="explode"){
  // 4×4 规则网格陈列：头/发/脸/眼质心几乎重合，沿径向推开会继续叠在一起，
  // 必须给每件独立的格位才能一眼数清 14 件。
  for(let k=0;k<14;k++){
   const c=PART_CEN[k];
   const tx=(k%4-1.5)*62,ty=0,tz=(1.5-Math.floor(k/4))*58+50;
   const dx=(tx-c[0])*explode,dy=(ty-c[1])*explode,dz=(tz-c[2])*explode;
   const g=GROUPS[k];
   for(let f=g[0];f<g[0]+g[1];f++){const o=9*f;
    for(let v=0;v<3;v++){p[o+3*v]+=dx;p[o+3*v+1]+=dy;p[o+3*v+2]+=dz;}}}}
 geo.attributes.position.needsUpdate=true;
 if(mode==="one"&&sel>=0){const g=GROUPS[sel];geo.setDrawRange(g[0]*3,g[1]*3);}
 else geo.setDrawRange(0,Infinity);
 focus();
}
/* 注意：此处不要提前调用 apply() —— focus() 依赖下方 const tgt，
   提前调用会命中暂时性死区导致整个模块中断、页面全白。
   首次 apply() 在文件末尾的初始化段统一调用。 */

let theta=-Math.PI/2,phi=1.32,rad=185;
const tgt=new Vector3(GC[0],GC[1],GC[2]+5);
function focus(){
 if(mode==="one"&&sel>=0){const c=PART_CEN[sel];tgt.set(c[0],c[1],c[2]);rad=125;}
 else if(mode==="explode"){tgt.set(0,0,50);rad=370;} // 网格 z 行中心 = 50，拉远容纳 4 行
 else{tgt.set(GC[0],GC[1],GC[2]+5);rad=185;}}
function updCam(){
 camera.position.set(tgt.x+rad*Math.cos(theta)*Math.sin(phi),
  tgt.y+rad*Math.sin(theta)*Math.sin(phi),tgt.z+rad*Math.cos(phi));
 camera.lookAt(tgt);
 document.getElementById("hud").innerHTML=
  `<b>${NF.toLocaleString()} 面简化预览 · 14 件</b><br>模式：${mode==='all'?'整体':mode==='explode'?'分件陈列':'单件 '+(sel+1)}<br>`+
  `θ=${theta.toFixed(2)} φ=${phi.toFixed(2)} r=${rad.toFixed(0)}`+
  (mode==='explode'?'<br><span style="color:#56d6e0">14 件各占一格</span>':'');}
function resize(){const v=document.getElementById("view");
 const w=v.clientWidth,h=v.clientHeight;
 if(!w||!h)return;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}
addEventListener("resize",resize);resize();updCam();

let drag=null;
cv.addEventListener("pointerdown",e=>{drag={x:e.clientX,y:e.clientY};cv.setPointerCapture(e.pointerId);});
cv.addEventListener("pointermove",e=>{if(!drag)return;
 theta-=(e.clientX-drag.x)*0.006;phi=Math.max(0.12,Math.min(3.0,phi+(e.clientY-drag.y)*0.006));
 drag={x:e.clientX,y:e.clientY};updCam();});
cv.addEventListener("pointerup",()=>drag=null);
cv.addEventListener("wheel",e=>{e.preventDefault();rad=Math.max(70,Math.min(700,rad*(1+Math.sign(e.deltaY)*0.09)));updCam();},{passive:false});

/* ---- 左侧列表与详情 ---- */
const lst=document.getElementById("list");
function buildList(){
 let h=`<div class="item ${sel<0?'on':''}" data-i="-1"><span class="sw" style="background:#8892a6"></span>`+
       `<span class="id">—</span><span class="nm">全部 14 件</span></div>`;
 for(const r of ROWS){
  const c=r.filrgb.map(v=>Math.round(v*255)).join(",");
  h+=`<div class="item ${sel===r.idx?'on':''}" data-i="${r.idx}">`+
     `<span class="sw" style="background:rgb(${c})"></span>`+
     `<span class="id">${String(r.idx).padStart(2,"0")}</span><span class="nm">${r.cn}</span></div>`;}
 lst.innerHTML=h;
 for(const el of lst.querySelectorAll(".item"))el.onclick=()=>{
  sel=+el.dataset.i;mode=sel<0?"all":"one";explode=0;
  setBtns();buildList();detail();apply();updCam();};}
function detail(){
 const d=document.getElementById("detail");
 if(sel<0){
  d.innerHTML=`<h2>全部 14 件</h2><div class="kv"><span>总高</span><b>${SUM.height} mm</b></div>`+
   `<div class="kv"><span>合计体积</span><b>${SUM.vol} cm³</b></div>`+
   `<div class="kv"><span>壁厚</span><b>${SUM.wall} mm 薄壳</b></div>`+
   `<div class="kv"><span>接缝边</span><b>${SUM.seam.toLocaleString()} 条 / ${(SUM.seamfrac*100).toFixed(2)}%</b></div>`+
   `<div class="kv"><span>贴合分界面</span><b>${SUM.touch} 对</b></div>`+
   `<div class="kv"><span>中位间隙</span><b>${SUM.gap} mm</b></div>`+
   `<div class="kv"><span>内侵对</span><b>${SUM.intr} 对</b></div>`;
  return;}
 const r=ROWS[sel];
 d.innerHTML=`<h2>${String(r.idx).padStart(2,"0")} · ${r.cn} <span style="color:#9ba4b6;font-size:12px">${r.en}</span></h2>`+
  `<div class="kv"><span>文件</span><b style="font-size:11px">${r.file}</b></div>`+
  `<div class="kv"><span>三角面</span><b>${r.faces.toLocaleString()}</b></div>`+
  `<div class="kv"><span>尺寸 mm</span><b>${r.ext}</b></div>`+
  `<div class="kv"><span>体积</span><b>${r.vol} cm³</b></div>`+
  `<div class="kv"><span>材料上界</span><b>${r.mass} g</b></div>`+
  `<div class="kv"><span>摆放</span><b>${r.place}</b></div>`+
  `<div class="kv"><span>风险</span><b>${r.risk}</b></div>`+
  `<div class="kv"><span>建议耗材色</span><b>${r.fil}</b></div>`+
  `<div class="kv"><span>邻接件</span><b>${r.nb} 件</b></div>`+
  `<div style="margin-top:8px;color:#9ba4b6;font-size:11px;line-height:1.6">${r.neighbors.join(" · ")||"（无）"}</div>`;}

function setBtns(){
 for(const [id,on] of [["bAll",mode==="all"],["bExp",mode==="explode"],
                       ["bScr",colorMode===0],["bFil",colorMode===1]])
  document.getElementById(id).classList.toggle("on",on);}
document.getElementById("bAll").onclick=()=>{mode="all";sel=-1;explode=0;setBtns();buildList();detail();apply();updCam();};
document.getElementById("bExp").onclick=()=>{mode="explode";sel=-1;explode=1;setBtns();buildList();detail();apply();updCam();};
document.getElementById("bScr").onclick=()=>{colorMode=0;palette();setBtns();};
document.getElementById("bFil").onclick=()=>{colorMode=1;palette();setBtns();};
document.getElementById("bReset").onclick=()=>{theta=-Math.PI/2;phi=1.32;focus();updCam();};
document.getElementById("warn").innerHTML=
 `<b>装配实测警告</b><br>贴合分界面 ${SUM.touch} 对，中位间隙仅 ${SUM.gap} mm；`+
 `${SUM.intr} 对内侵（最大 ${SUM.maxintr} mm）。<br>1:1 打印会顶死 → 配合面单侧偏置 0.15~0.25 mm + 定位榫。`;
document.getElementById("note").innerHTML=
 `你截图里的彩色块 = 14 类语义标签（规则生成，非手绘藏缝）；`+
 `青色锯齿线 = ${SUM.seam.toLocaleString()} 条「相邻面标签不同」的共享边，沿网格边走所以呈锯齿。<br>`+
 `3MF 用建议耗材色；类别色只是屏幕上的区分色。`;
const QS=new URLSearchParams(location.search);
if(QS.get("m")==="explode"){mode="explode";sel=-1;explode=1;}
if(QS.has("s")){sel=Math.max(0,Math.min(13,parseInt(QS.get("s"))||0));mode="one";}
if(QS.get("c")==="fil")colorMode=1;
if(QS.get("print")==="1")document.documentElement.classList.add("forceprint");
palette();apply();buildList();detail();setBtns();updCam();
(function loop(){requestAnimationFrame(loop);renderer.render(scene,camera);})();
</script></body></html>"""

html = (HTML.replace("__INLINE_THREE_SRC__", three_src)
            .replace("__SHEET__", sheet_b64)
            .replace("__ROWS__", JS_ROWS)
            .replace("__SUM__", JS_SUM)
            .replace("__GROUPS__", json.dumps(groups))
            .replace("__NF__", str(NF))
            .replace("__Q__", str(Q))
            .replace("__B64POS__", b64pos)
            .replace("__B64PID__", b64pid)
            .replace("__TABLE__", TABLE)
            .replace("__WALL__", str(data["wall_mm"]))
            .replace("__HEIGHT__", str(data["total_height_mm"]))
            .replace("__VOL__", str(data["total_volume_cm3"]))
            .replace("__TOUCH__", str(summary["n_touch_pairs"]))
            .replace("__GAP__", str(summary["median_seam_gap_mm"]))
            .replace("__INTR__", str(summary["n_intruding_pairs"]))
            .replace("__MAXINTR__", str(summary["max_intrusion"])))
left = [t for t in ("__INLINE_THREE_SRC__", "__SHEET__", "__ROWS__", "__SUM__",
                    "__GROUPS__", "__NF__", "__Q__", "__B64POS__", "__B64PID__",
                    "__TABLE__", "__WALL__", "__HEIGHT__", "__VOL__", "__TOUCH__",
                    "__GAP__", "__INTR__", "__MAXINTR__") if t in html]
if left:
    for t in left:
        i = html.find(t)
        print("LEFTOVER", t, "at", i, repr(html[max(0, i - 90):i + 90]))
    raise AssertionError("unreplaced placeholders: " + str(left))
p_html = os.path.join(OUT, "print_manual.html")
open(p_html, "w", encoding="utf-8").write(html)
js = html.split('<script type="module">', 1)[1].split("</script>", 1)[0]
open(os.path.join(OUT, "_manual_check.mjs"), "w", encoding="utf-8").write(js)
print(f"[html] {os.path.getsize(p_html)/1e6:.2f} MB  ({time.time()-t0:.1f}s)")
json.dump(info3mf, open(os.path.join(OUT, "threemf_check.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
