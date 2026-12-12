"""L13 孤件补齐候选 & 高残差对称对替换候选：只量化，不改动主模型。

产物是 JSON + 供 build_v3.py 生成隐藏候选对象用的中间 STL。
原则：源模型可能是刻意单侧设计，因此候选一律默认关闭，由用户决定是否启用。
"""
import json
import os

import numpy as np
import trimesh
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, 'parts_v2_baseline')
OUT = os.path.join(HERE, 'parts_candidates')
os.makedirs(OUT, exist_ok=True)

pairs = json.load(open(os.path.join(HERE, 'structure_pairs.json'), encoding='utf-8'))
struct = json.load(open(os.path.join(HERE, 'structure_v2.json'), encoding='utf-8'))
NAMES = struct['names']
SINGLETON = pairs['singleton']
CENTER = pairs['center']
PLANE = float(np.median([p['plane_x'] for p in pairs['pairs']]))
print('MIRROR_PLANE_X', round(PLANE, 6), flush=True)

N_SURF = 2200
rng = np.random.default_rng(20261109)


def load(i, weld=False):
    return trimesh.load(os.path.join(BASE, f'part_{i:02d}.stl'), process=weld)


def mirror(m, c=PLANE):
    v = m.vertices.copy()
    v[:, 0] = 2 * c - v[:, 0]
    # 镜像反转手性，必须翻转三角绕序，否则法线朝内
    f = m.faces[:, ::-1].copy()
    return trimesh.Trimesh(vertices=v, faces=f, process=False)


def surf(m, n=N_SURF):
    return trimesh.sample.sample_surface(m, n)[0]


def two_way_dist(a, b, n=N_SURF):
    A, B = surf(a, n), surf(b, n)
    d1 = cKDTree(B).query(A, k=1)[0].mean()
    d2 = cKDTree(A).query(B, k=1)[0].mean()
    return float(0.5 * (d1 + d2))


def contains_batched(body, pts, batch=40):
    if not len(pts):
        return 0, np.array([], dtype=bool)
    out = []
    for k in range(0, len(pts), batch):
        out.append(np.asarray(body.contains(pts[k:k + batch]), dtype=bool))
    ins = np.concatenate(out)
    return int(ins.sum()), ins


# 先读全部件的 bbox（不焊接，快）
bbox = {}
for i in range(23):
    m = load(i)
    bbox[i] = np.asarray(m.bounds)
    print('BBOX', i, np.round(bbox[i], 4).tolist()[0], np.round(bbox[i], 4).tolist()[1], flush=True) if i in SINGLETON else None

report = dict(mirror_plane_x=PLANE, singleton=[], sym_replace=[])

# ---------- A. 孤件镜像候选 ----------
for i in SINGLETON:
    src = load(i)
    mir = mirror(src)
    mname = 'MIRROR_' + NAMES[f'part_{i:02d}']
    fp = os.path.join(OUT, f'mirror_part_{i:02d}.stl')
    mir.export(fp)
    bb = np.asarray(mir.bounds)
    hits = []
    for j in range(23):
        lo = np.maximum(bb[0], bbox[j][0]); hi = np.minimum(bb[1], bbox[j][1])
        if np.any(hi <= lo):
            continue
        body = load(j, weld=True)
        if not body.is_watertight:
            hits.append(dict(other=j, name=NAMES[f'part_{j:02d}'], welded=False))
            continue
        pts = surf(mir, 1500)
        sel = pts[np.all((pts >= bbox[j][0]) & (pts <= bbox[j][1]), axis=1)]
        if len(sel) > 500:
            sel = sel[rng.choice(len(sel), 500, replace=False)]
        n_in, _ = contains_batched(body, sel)
        hits.append(dict(other=j, name=NAMES[f'part_{j:02d}'],
                         candidates=int(len(sel)), inside=n_in,
                         inside_frac=round(n_in / max(1, len(sel)), 4)))
    hits.sort(key=lambda h: -h.get('inside', 0))
    # 找最像的现有件：镜像后与谁的双向表面距离最小
    nearest = sorted((two_way_dist(mir, load(j), 900), j) for j in range(23) if j != i)[:3]
    rec = dict(part=i, name=NAMES[f'part_{i:02d}'], candidate=mname, stl=os.path.basename(fp),
               watertight=bool(mir.is_watertight),
               volume=round(float(mir.volume), 8), faces=int(len(mir.faces)),
               bbox=np.round(bb, 5).tolist(),
               collisions=hits[:8],
               nearest_existing=[dict(part=j, name=NAMES[f'part_{j:02d}'],
                                      two_way_dist=round(d, 6)) for d, j in nearest])
    report['singleton'].append(rec)
    print('SINGLETON', i, rec['name'], '->', mname, 'watertight', rec['watertight'],
          'max_inside', max([h.get('inside', 0) for h in hits] or [0]),
          'nearest', rec['nearest_existing'][0], flush=True)

# ---------- B. 高残差对称对：单侧镜像替换代价 ----------
fair = [p for p in pairs['pairs'] if p['quality'] == 'fair']
for p in fair:
    i, j = p['i'], p['j']
    recs = []
    for src_i, dst_i in [(i, j), (j, i)]:
        src = load(src_i)
        cand = mirror(src)
        dst = load(dst_i)
        d = two_way_dist(cand, dst)
        bb = np.asarray(cand.bounds)
        n_in_total = 0
        for k in range(23):
            if k in (src_i, dst_i):
                continue
            lo = np.maximum(bb[0], bbox[k][0]); hi = np.minimum(bb[1], bbox[k][1])
            if np.any(hi <= lo):
                continue
            body = load(k, weld=True)
            if not body.is_watertight:
                continue
            pts = surf(cand, 1000)
            sel = pts[np.all((pts >= bbox[k][0]) & (pts <= bbox[k][1]), axis=1)]
            if len(sel) > 300:
                sel = sel[rng.choice(len(sel), 300, replace=False)]
            n_in, _ = contains_batched(body, sel)
            n_in_total += n_in
        recs.append(dict(template=src_i, replace=dst_i,
                         template_name=NAMES[f'part_{src_i:02d}'],
                         replace_name=NAMES[f'part_{dst_i:02d}'],
                         two_way_dist_to_original=round(d, 6),
                         volume_ratio=round(float(cand.volume / max(dst.volume, 1e-12)), 4),
                         face_ratio=round(len(cand.faces) / max(len(dst.faces), 1), 4),
                         interpenetration_with_others=n_in_total))
    report['sym_replace'].append(dict(pair=[i, j], original_mirror_norm=p['mirror_norm'],
                                      options=recs))
    print('SYM_REPLACE', i, j, 'orig_norm', round(p['mirror_norm'], 4),
          [(r['template'], r['two_way_dist_to_original'], r['interpenetration_with_others']) for r in recs],
          flush=True)

json.dump(report, open(os.path.join(HERE, 'candidate_analysis.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
print('DONE', flush=True)
