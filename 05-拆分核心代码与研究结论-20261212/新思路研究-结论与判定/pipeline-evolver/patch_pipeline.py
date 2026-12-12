# -*- coding: utf-8 -*-
"""把 BOLT01 自测结论固化进流水线本体（保持 CRLF）。"""
import os

PROTO = r'D:/workbd/2026-10-25-15-27-35/proto'


def rep(path, old, new):
    b = open(path, 'rb').read()
    o = old.replace('\n', '\r\n').encode('utf-8')
    n = new.replace('\n', '\r\n').encode('utf-8')
    cnt = b.count(o)
    assert cnt == 1, (path, 'old count=%d' % cnt)
    open(path, 'wb').write(b.replace(o, n))
    print('patched', os.path.basename(path))


# ---------------------------------------------------------------- cslib.py
rep(os.path.join(PROTO, 'cslib.py'),
"""    if geo.is_watertight and geo.euler_number == 2:
        if verbose:
            print('[solidify] already watertight, passthrough')
""",
"""    # 2026-12-03 BOLT01 修复：原条件 euler_number == 2 把「多个独立封闭实体」
    # 的装配体（N 件 euler=2N）误判为需重铸，binary_fill_holes 把零件间隙填实、
    # 11 件熔成一块。只要整体水密且每个分量都是封闭体，就原样直通。
    if geo.is_watertight and geo.is_volume:
        if verbose:
            print('[solidify] already watertight (%d bodies), passthrough'
                  % max(1, geo.euler_number // 2))
""")

# -------------------------------------------------------------- pipeline.py
ROUTE = '''# ------------------------------------------------------- 已分件装配体路由
def _scene_bodies(path):
    """加载为逐个 body 的 mesh 列表（已应用 scene 变换），不合并。"""
    loaded = trimesh.load(path, force='scene', process=False)
    if isinstance(loaded, trimesh.Scene):
        bodies = []
        for node in loaded.graph.nodes_geometry:
            T, name = loaded.graph[node]
            g = loaded.geometry[name].copy()
            g.apply_transform(T)
            bodies.append(g)
        return bodies
    return [loaded]


def _sealed_bodies(bodies):
    """每个 body 顶点合并后均封闭、且 >1 件，才判定为已分件装配体。"""
    out = []
    for b in bodies:
        m = trimesh.Trimesh(vertices=np.asarray(b.vertices, dtype=np.float64),
                            faces=np.asarray(b.faces), process=False)
        m.merge_vertices()
        m.remove_unreferenced_vertices()
        trimesh.repair.fix_normals(m)
        if not (m.is_watertight and m.is_volume):
            return None
        out.append((b, m))
    return out if len(out) > 1 else None


def _body_rgb(b):
    """取一个 body 的代表色（vertex/face color 均可）。"""
    try:
        c = np.asarray(b.visual.to_color().face_colors, dtype=np.float64)[:, :3]
    except Exception:
        c = None
    if c is None or len(c) == 0:
        try:
            c = np.asarray(b.visual.vertex_colors, dtype=np.float64)[:, :3]
        except Exception:
            c = None
    if c is None or len(c) == 0:
        return (200, 200, 200)
    return tuple(int(x) for x in np.median(c, axis=0))


def _run_preassembled(path, out_dir, prepped, gap_mm=0.15,
                      verbose=True, progress=None, allow_split=False):
    """已分件工程装配体：跳过固化与按色拆件，保留原始实体直接定向/摆盘。

    2026-12-03 BOLT01 事故修复：原始 11 个封闭实体被 solidify() 的
    euler==2 条件误判为需重铸，体素填孔把零件间隙熔成一块。这里在
    pipeline 层识别并路由，保真优先，不缩放、不重铸、不按色拆件。
    """
    P = _mkp(progress)
    T0 = time.perf_counter()
    log = {}
    os.makedirs(out_dir, exist_ok=True)

    P(1, 'loading preassembled bodies')
    src, bodies = zip(*prepped)
    merged = trimesh.util.concatenate(bodies)
    log['load'] = dict(file=os.path.basename(path), bodies=len(bodies),
                       faces=sum(len(b.faces) for b in bodies),
                       scale_factor=1.0,
                       extents_mm=np.round(merged.extents, 2).tolist())
    log['preassembled'] = dict(detected=True, bodies=len(bodies),
                               action='skip_solidify_and_colour_split',
                               preserve_scale=True, allow_split=bool(allow_split))
    if verbose:
        print('[route] preassembled assembly: %d sealed bodies, '
              'skip solidify/colour-split' % len(bodies))

    P(5, 'solidifying mesh (skipped)')
    vol0 = float(sum(float(b.volume) for b in bodies))
    log['solidify'] = dict(watertight=True, volume_mm3=round(vol0, 1),
                           faces=sum(len(b.faces) for b in bodies),
                           pure_face_ratio=1.0, skipped=True)
    log['segment'] = dict(blocks=len(bodies), colours=len(bodies),
                          noise_colours_dropped=0,
                          regularize_on='none', skipped=True)

    rgbs = [_body_rgb(s) for s in src]
    uniq, color_idx = [], []
    for c in rgbs:
        if c not in uniq:
            uniq.append(c)
        color_idx.append(uniq.index(c))
    palette = np.asarray(uniq, dtype=np.uint8)
    log['segment']['colours_after_transfer'] = len(palette)

    parts = [(color_idx[i], bodies[i], 1, 1) for i in range(len(bodies))]
    parts.sort(key=lambda t: -t[1].volume)
    P(6, 'splitting into parts (skipped)')
    log['voxel'] = dict(pitch_mm=0.0, solid_voxels=len(bodies), skipped=True)

    asm0 = trimesh.Scene()
    for k, m, nv, vr in parts:
        c = m.copy()
        c.visual.face_colors = np.tile(
            np.asarray(list(palette[k]) + [255], dtype=np.uint8),
            (len(c.faces), 1))
        asm0.add_geometry(c)
    # 几何保真只比 assembly.glb（未摆盘、原坐标系）
    asm0.export(os.path.join(out_dir, 'parts_assembly.glb'))
    asm0.export(os.path.join(out_dir, 'assembly.glb'))

    P(7, 'adding pins (skipped)')
    log['pins'] = 0
    log['pin_specs'] = []

    P(8, 'orienting and packing')
    items, nsplit = [], 0
    for idx, (k, m, nv, vr) in enumerate(parts):
        o, T = orient(m, return_transform=True)
        rgb = tuple(int(x) for x in palette[k])
        subs = [o]
        if allow_split:
            subs, _ = spl.split_for_support(
                o, threshold_mm2=SUPPORT_FREE_MM2, gap_mm=gap_mm,
                verbose=verbose)
            if len(subs) > 1:
                nsplit += 1
        for x in subs:
            s = sls.support_area(x, fast=False)
            items.append(dict(rgb=rgb, mesh=x,
                              extents=np.round(x.extents, 1).tolist(),
                              vol=abs(float(x.volume)),
                              wt=bool(x.is_watertight), support=s,
                              part_idx=idx,
                              split_of=idx if len(subs) > 1 else None,
                              joint='plane_glue' if len(subs) > 1 else None))
    log['split_parts'] = nsplit

    meshes = pack(items)
    for it, m in zip(items, meshes):
        it['mesh'] = m

    P(9, 'exporting')
    bom = []
    for i, it in enumerate(items):
        name = 'part_%02d_%02x%02x%02x' % (i, *it['rgb'])
        it['mesh'].export(os.path.join(out_dir, name + '.stl'))
        s = it['support']
        bom.append(dict(file=name + '.stl', rgb=list(it['rgb']),
                        volume_mm3=round(it['vol'], 1),
                        mass_g=round(it['vol'] * 1.24 / 1000.0, 2),
                        extents_mm=it['extents'], watertight=it['wt'],
                        support_mm2=round(s['support_mm2'], 1),
                        support_ratio=round(s['support_ratio'], 4),
                        contact_mm2=round(s['contact_mm2'], 1),
                        needs_support=bool(s['support_mm2'] > SUPPORT_FREE_MM2),
                        split_of=it.get('split_of'), joint=it.get('joint'),
                        pins=[]))
    packed = trimesh.Scene()
    for it in items:
        m = it['mesh'].copy()
        m.visual.face_colors = np.tile(
            np.asarray(list(it['rgb']) + [255], dtype=np.uint8),
            (len(m.faces), 1))
        packed.add_geometry(m)
    packed.export(os.path.join(out_dir, 'packed.glb'))

    nwt = sum(1 for b in bom if b['watertight'])
    nsup = sum(1 for b in bom if b['needs_support'])
    log['verify'] = dict(parts=len(bom),
                         watertight='%d/%d' % (nwt, len(bom)),
                         mass_total_g=round(sum(b['mass_g'] for b in bom), 1),
                         support_total_mm2=round(
                             sum(b['support_mm2'] for b in bom), 1),
                         parts_needing_support=nsup,
                         seconds=round(time.perf_counter() - T0, 1))
    log['parts'] = bom
    json.dump(log, open(os.path.join(out_dir, 'BOM.json'), 'w',
                        encoding='utf-8'), ensure_ascii=False, indent=2)
    if verbose:
        print('[9] parts %d  wt %d/%d  mass %.1f g  -> %s/ (%.1fs)'
              % (len(bom), nwt, len(bom), log['verify']['mass_total_g'],
                 out_dir, time.perf_counter() - T0))
    return log, items


'''

rep(os.path.join(PROTO, 'pipeline.py'),
"""STAGES = 9


def _mkp(progress):
""",
"STAGES = 9\n\n\n" + ROUTE + "def _mkp(progress):\n")

rep(os.path.join(PROTO, 'pipeline.py'),
"""def run(path, out_dir='out', target_mm=100.0, K=8, gap_mm=0.15,
        pin_d=5.0, pin_l=4.0, do_pins=True, min_block_area=6.0,
        min_part_area=10.0, verbose=True, progress=None, seg=None,
        vox_color_src='solid', smooth_iters=None, regularize_on='solid'):
    \"\"\"seg: 已算好的分色结果(run_preview 的 log['_seg'])。

    传进来就跳过 Step 1-5。用户确认方案后点「生成零件」时颜色数没变,
    这一步能省掉 85% 的时间(卡车实测 7.2s -> 1.1s)。改了 K 就不能复用。
    \"\"\"
""",
"""def run(path, out_dir='out', target_mm=100.0, K=8, gap_mm=0.15,
        pin_d=5.0, pin_l=4.0, do_pins=True, min_block_area=6.0,
        min_part_area=10.0, verbose=True, progress=None, seg=None,
        vox_color_src='solid', smooth_iters=None, regularize_on='solid',
        preassembled='auto', allow_split=False):
    \"\"\"seg: 已算好的分色结果(run_preview 的 log['_seg'])。

    传进来就跳过 Step 1-5。用户确认方案后点「生成零件」时颜色数没变,
    这一步能省掉 85% 的时间(卡车实测 7.2s -> 1.1s)。改了 K 就不能复用。

    preassembled='auto': 检测到多个独立封闭实体（工程装配体）则走保真路由，
    跳过固化/按色拆件，保留原始实体；'auto' 之外 True 强制、False 禁用。
    \"\"\"
""")

rep(os.path.join(PROTO, 'pipeline.py'),
"""    P = _mkp(progress)
    if seg is None:
        S = _segment(path, target_mm=target_mm, K=K,
""",
"""    P = _mkp(progress)
    # 已分件工程装配体路由（BOLT01 事故修复）：固化/按色拆件会把零件间隙
    # 填实并熔成一块。保真优先，直接定向摆盘，不缩放、不重铸、不按色拆件。
    if seg is None and preassembled:
        prepped = (_sealed_bodies(_scene_bodies(path))
                   if preassembled == 'auto' else None)
        if prepped:
            return _run_preassembled(path, out_dir, prepped, gap_mm=gap_mm,
                                     verbose=verbose, progress=progress,
                                     allow_split=allow_split)
        if preassembled is True:
            raise RuntimeError('preassembled=True 但未检测到多个封闭实体: %s' % path)

    if seg is None:
        S = _segment(path, target_mm=target_mm, K=K,
""")

print('DONE')
