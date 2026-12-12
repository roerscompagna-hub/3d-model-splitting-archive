#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L19 本地总览页：把本轮所有可见产物与关键数字集中到一页。"""
import json
import os
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
J = lambda f: json.load(open(os.path.join(HERE, f), encoding="utf-8"))
qc, hv, bv = J("l19_geometry_report.json"), J("l19_html_verify.json"), J("l19_browser_verify.json")
vf, asb, ps = J("l19_verify_cut.json"), J("l19_assembly_analysis.json"), J("l19_pipeline_slanted.json")
vc, pc = J("l19_verify_curved.json"), J("l19_pipeline_curved.json")
auto = {t: J(f"l19_auto_{t}.json") for t in ("slanted", "curved", "frontend")}
sm, cut, cl = J("l19_seam_report.json"), J("l19_cut_report.json"), J("l19_cleanup_report.json")


def sz(f):
    p = os.path.join(HERE, f)
    return f"{os.path.getsize(p)/1e6:.2f} MB" if os.path.isfile(p) else "缺失"


def img(f, cls=""):
    return f'<img class="{cls}" src="{quote(f)}" alt="{f}">'


views = ["new_model_iso.png", "new_model_front.png", "new_model_side.png", "new_model_top.png"]
view_names = ["等轴测", "正视", "侧视", "顶视"]

files = [
    ("new_model_showcase.blend", "新模型展示工程（打开即所见，四视角 SOLID 分色）"),
    ("seam_draw_new.html", "离线画线器（线段式 / bulge / 测地补全 / 后台平滑）"),
    ("L19-画线器界面截图.png", "Edge 无头真实界面截图（面板 + 3D 视口）"),
    ("demo_seam_slanted.json", "斜向闭环割线（9.65°，399 面）"),
    ("frontend_seam_v2.json", "浏览器自检真实导出的 v2 割线（未闭合，被流水线拒收）"),
    ("l19_pipeline.py", "一键链路：割线 → 拟合平面 → 布尔切割 → 清碎片 → 复验"),
    ("L19_cut_part_A.stl", "上半件封闭实体"),
    ("L19_cut_part_B.stl", "下半件封闭实体"),
    ("L19_cut_showcase.blend", "两件独立对象的展示工程"),
    ("l19_verify_cut.json", "平面分支 11 项独立复验结果"),
    ("L19-链路与证据信息图.png", "全链路证据信息图"),
    ("demo_seam_curved.json", "非共面闭环割线（共面 RMS 0.6701 mm）"),
    ("l19_pipeline_curved.py", "曲面分支一键链路（割线 → Delaunay 膜 → 布尔 → 复验）"),
    ("L19_curved_part_A.stl", "曲面分支上半件"),
    ("L19_curved_part_B.stl", "曲面分支下半件"),
    ("l19_verify_curved.json", "曲面分支 10 项独立复验结果"),
]

rows = "".join(
    f"<tr><td><code>{f}</code></td><td>{note}</td><td class='num'>{sz(f)}</td></tr>"
    for f, note in files)

view_cards = "".join(
    f'<figure>{img(f)}<figcaption>{n}</figcaption></figure>'
    for f, n in zip(views, view_names))

html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>L19 · 新模型画线分割链路总览</title>
<style>
:root{{--bg:#f6f8fb;--card:#fff;--line:#d6dde6;--txt:#1c2634;--sub:#69768a;
--good:#1a8c5c;--warn:#b07616;--bad:#c43e3e;--blue:#306cc4}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--txt);
font:15px/1.7 "Microsoft YaHei","Segoe UI",system-ui,sans-serif}}
.wrap{{max-width:1280px;margin:0 auto;padding:28px 24px 64px}}
h1{{font-size:30px;margin:0 0 6px}}
h2{{font-size:20px;margin:34px 0 12px;padding-left:10px;border-left:4px solid var(--blue)}}
.lead{{color:var(--sub);margin:0 0 18px}}
.badges{{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0 8px}}
.badge{{background:var(--card);border:1px solid var(--line);border-radius:8px;
padding:8px 14px;font-size:14px}}
.badge b{{color:var(--good)}}
.badge.warn b{{color:var(--warn)}}
.badge.blue b{{color:var(--blue)}}
.grid4{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}
figure{{margin:0;background:var(--card);border:1px solid var(--line);border-radius:10px;
padding:10px;text-align:center}}
figure img{{width:100%;border-radius:6px;display:block}}
figcaption{{color:var(--sub);font-size:13px;margin-top:8px}}
.panel{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}}
.panel img{{width:100%;border-radius:8px;display:block}}
table{{width:100%;border-collapse:collapse;background:var(--card);
border:1px solid var(--line);border-radius:12px;overflow:hidden;font-size:14px}}
th,td{{padding:10px 14px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{background:#eef2f7;color:var(--sub);font-weight:600}}
td.num{{text-align:right;white-space:nowrap;color:var(--sub)}}
code{{background:#eef2f7;padding:2px 6px;border-radius:4px;font-size:13px}}
.kv{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:12px}}
.kv div{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}}
.kv span{{display:block;color:var(--sub);font-size:13px}}
.kv b{{font-size:20px}}
.note{{background:#fff8e8;border:1px solid #efd9a8;border-radius:10px;
padding:14px 18px;color:#7a5710;font-size:14px}}
a{{color:var(--blue)}}
</style></head><body><div class="wrap">
<h1>L19 · 新模型画线分割链路</h1>
<p class="lead">从「单一水密壳」到「两件可装配封闭实体」的实测闭环 · 2026-11-09 · 全部本地产物</p>
<div class="badges">
<div class="badge">画线器几何自检 <b>{sum(hv['checks'].values())}/{len(hv['checks'])}</b></div>
<div class="badge">浏览器交互自检 <b>{'跑通' if bv['selftest_found'] else '未通过'}</b></div>
<div class="badge">独立复验 <b>{sum(vf['checks'].values())}/{len(vf['checks'])}</b></div>
<div class="badge">流水线 <b>{ps['status']}</b></div>
<div class="badge">装配面 <b>{sum(asb['checks'].values())}/{len(asb['checks'])}</b></div>
<div class="badge">曲面分支 <b>{sum(vc['checks'].values())}/{len(vc['checks'])}</b></div>
<div class="badge">统一入口 <b>{sum(1 for v in auto.values() if v.get('status') == 'SUCCESS' or v.get('route') == 'REJECTED')}/3</b></div>
<div class="badge blue">资产库写入 <b>0</b></div>
</div>

<h2>① 这是什么模型</h2>
<div class="grid4">{view_cards}</div>
<div class="kv">
<div><span>源 STL</span><b>500,000 面</b><span>1 个连通块 · 水密 · 零边界边</span></div>
<div><span>毫米口径尺寸</span><b>{qc['hi']['extents'][2]:.1f} mm 高</b><span>源 STL ×100，与 L9 同尺度</span></div>
<div><span>体积</span><b>{qc['hi']['volume']:,.0f} mm³</b><span>哪吒风格手办 + 云水底座</span></div>
</div>

<h2>① 附 · 离线画线器真实界面（Edge 无头截图，非示意图）</h2>
<div class="panel">{img('L19-画线器界面截图.png')}</div>
<p class="lead">左侧为线段式画线 / 三种补全 / bulge / 导出 JSON 面板，右侧为 90k 面 LOD 模型；
HUD 标明「89,954 面 · 134,911 对偶边 · 毫米口径 ×100 · 高 101.18 mm」。</p>

<h2>② 切割前后（同一相机、同一光照）</h2>
<div class="panel">{img('L19-切割前后可见对照.png')}</div>

<h2>③ 附 · 平面 vs 曲面：两种切面并排对照</h2>
<div class="panel">{img('L19-平面与曲面切割对照.png')}</div>
<p class="lead">剖面图里两条曲线都用「实测切面顶点按 x 分箱的 z 均值」，口径一致：
蓝线是单调直线（平面），橙线是 U 形二次曲线（曲面，z 跨度 3.06 mm）。
统一入口 <code>l19_pipeline_auto.py</code> 三路实跑：平面 {auto['slanted']['status']}、
曲面 {auto['curved']['status']}、未闭合 {auto['frontend']['route']}。</p>

<h2>③ 附 · 非共面曲面切割（最大缺口已补上）</h2>
<div class="panel">{img('L19_曲面切割爆炸.png')}</div>
<p class="lead">割线共面 RMS {pc['cutter']['coplanar_rms_mm']:.4f} mm（平面分支会拒收），
改走 Delaunay 高度场膜曲面布尔：cutter {pc['cutter']['faces']} 面水密，
流水线 {pc['status']} {sum(pc['verify_checks'].values())}/{len(pc['verify_checks'])}，
体积误差 {pc['volume_relative_error']:.2e}，切面 z 跨度 {pc['cap_z_span_mm']} mm 且随 x 呈二次变化
——切面真的弯曲，B 件顶部呈波浪状。v1 径向环因闭环非星形失败的证据完整保留。</p>

<h2>④ 全链路证据</h2>
<div class="panel">{img('L19-链路与证据信息图.png')}</div>

<h2>⑤ 关键数字</h2>
<table>
<tr><th>环节</th><th>结果</th><th>数字</th></tr>
<tr><td>LOD 代理</td><td>{qc['lod']['faces']:,} 面 / {qc['lod']['vertices']:,} 顶点，单一连通块</td>
<td class="num">体积误差 {abs(1-qc['lod']['volume_ratio'])*100:.3f}%</td></tr>
<tr><td>高模→代理映射</td><td>{qc['mapping']['pct_under_1mm']*100:.2f}% 的面心在 1 mm 内</td>
<td class="num">中位 {qc['mapping']['dist_median']:.3f} mm</td></tr>
<tr><td>画线器</td><td>{hv['html_bytes']/1e6:.2f} MB，{hv['DATA']['nf']:,} 面内联</td>
<td class="num">{sum(hv['checks'].values())}/{len(hv['checks'])} 自检</td></tr>
<tr><td>斜割线</td><td>{sm['contour_faces']} 面闭环，倾斜 {sm['fitted_plane']['tilt_deg']:.2f}°</td>
<td class="num">RMS {sm['fitted_plane']['rms_mm']:.4f} mm</td></tr>
<tr><td>真切割</td><td>A {vf['part_A']['faces']:,} 面 / B {vf['part_B']['faces']:,} 面，均水密</td>
<td class="num">布尔 {cut['boolean_times_s']['INTERSECT']}+{cut['boolean_times_s']['DIFFERENCE']} s</td></tr>
<tr><td>体积守恒</td><td>A+B = {vf['volume_sum']:,.3f} mm³</td>
<td class="num">误差 {vf['volume_relative_error']:.2e}</td></tr>
<tr><td>装配面</td><td>A {asb['parts']['A']['cap_area_mm2']:.1f} / B {asb['parts']['B']['cap_area_mm2']:.1f} mm²</td>
<td class="num">平面度 {asb['parts']['A']['cap_plane_rms_mm']:.1e} mm</td></tr>
</table>

<h2>⑤ 产物清单</h2>
<table><tr><th>文件</th><th>说明</th><th>大小</th></tr>{rows}</table>

<h2>⑥ 边界与下一步</h2>
<div class="note">
<b>两条分支都打通：</b>共面闭环 → 平面布尔（11/11）；非共面闭环 → Delaunay 高度场膜曲面布尔（10/10）。
两者都得到两件封闭实体；<code>closed=false</code> 会被主动拒收。<br>
<b>统一入口已做：</b><code>l19_pipeline_auto.py</code> 按共面 RMS 自动路由并真正执行，
三路实跑通过。<br>
<b>剩余边界：</b>曲面 cutter 按高度场建模，自相交 / 垂直回折的环未验证；
L9 面带分离（开放曲面）未接入。<br>
<b>未做：</b>语义命名、骨架/约束、分色、打印朝向与支撑、定位销/榫卯、真实物理单位确认。<br>
<b>精度提示：</b>50 万面恰好等于 84+500000×50 字节，疑似导出面数上限；若有更高精度原件需重跑全链。<br>
<b>资产库：</b>按你的铁律，本轮零写入；候选清单已备好，等你过目确认后再传。<br>
<b>下一步：</b>你画一条闭合割线 → 导出 v2 JSON → 跑 <code>python l19_pipeline.py --seam 你的.json --tag mycut</code>。
</div>
</div></body></html>"""

out = os.path.join(HERE, "L19-总览.html")
open(out, "w", encoding="utf-8").write(html)
print("WROTE", out, os.path.getsize(out), flush=True)
