"""L13 摆姿势压力测试：量化各关节链在不同幅度下的实体互穿增量。

判据：奇偶射线（BVH ray_cast），不是 signed_distance——后者在近共面处
符号不可靠（见 L11 的踩坑记录）。所有坐标统一转到世界空间做 AABB 预筛，
查询时再转回目标件的局部空间（BVHTree.FromObject 返回局部空间 BVH）。

rest 姿势本身可能存在贴合互穿，因此关注「相对 rest 的增量」。
"""
import json
import math
import os
import time

import bpy
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
_cand = bpy.data.collections.get('07_CANDIDATES 候选（默认隐藏）')
_cand_names = {o.name for o in _cand.objects} if _cand else set()
meshes = sorted([o for o in bpy.data.objects
                 if o.type == 'MESH' and o.name not in _cand_names],
                key=lambda o: o.name)
NAMES = [o.name for o in meshes]
N_SAMPLE = 900
MAX_HITS = 24
DIR = Vector((0.7317, 0.2813, 0.6205)).normalized()
EPS = 2e-5
rng = np.random.default_rng(20261109)
# 固定每个件的采样顶点索引：跨姿势比较必须点对点，否则 ±5% 的采样噪声
# 会淹没真实的穿模变化（v1 就栽在这里）。
FIXED_IDX = {}

# 轴向校准结论：局部 Z -> 左右外展，局部 X -> 前后摆动，Y 为自转
AX_X = (1, 0, 0)
AX_Z = (0, 0, 1)


def pose_spec(tag, deg):
    """返回 (骨名, 轴, 角度) 列表；左右符号相反保持镜像动作。"""
    d = deg
    arms = [('L_Shoulder', AX_Z, -d), ('R_Shoulder', AX_Z, +d)]
    wings = [('L_Wing', AX_Z, -d), ('R_Wing', AX_Z, +d)]
    legs = [('L_Hip', AX_X, +d), ('R_Hip', AX_X, -d),
            ('L_Leg', AX_X, -d * 0.5), ('R_Leg', AX_X, +d * 0.5)]
    arms_f = [('L_Shoulder', AX_X, +d), ('R_Shoulder', AX_X, +d)]
    if tag == 'arms_out':
        return arms
    if tag == 'arms_fwd':
        return arms_f
    if tag == 'wings':
        return wings
    if tag == 'legs':
        return legs
    if tag == 'combo':
        return arms + wings + legs
    return []


# (标签, 关节族, 角度)：标签只用于报告，关节族才是 pose_spec 的键。
# v1 曾把标签当 fam 传入，导致 20 个「姿势」全是空转，已修正并加位移断言。
POSES = [('rest', 'rest', 0)]
for fam in ['arms_out', 'arms_fwd', 'wings', 'legs']:
    for d in [15, 30, 45, 60]:
        POSES.append((f'{fam}_{d}', fam, d))
for d in [20, 35, 50, 70]:
    POSES.append((f'combo_{d}', 'combo', d))


def set_pose(fam, deg, spec=None):
    """spec 非空时直接按 (骨名, 轴, 角度) 施加，用于单骨扫描。"""
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
    for bn, ax, a in (spec if spec is not None else pose_spec(fam, deg)):
        arm.pose.bones[bn].rotation_quaternion = Quaternion(Vector(ax), math.radians(a))
    bpy.context.view_layer.update()
    return bpy.context.evaluated_depsgraph_get()


def sample_world(deps):
    """取每个件变形后的世界表面点与 AABB、质心、BVH。"""
    out = {}
    for o in meshes:
        eo = o.evaluated_get(deps)
        me = eo.to_mesh()
        n = len(me.vertices)
        buf = np.empty(n * 3, dtype=np.float32)
        me.vertices.foreach_get('co', buf)
        v = buf.reshape(-1, 3).astype(np.float64)
        m = np.asarray(o.matrix_world, dtype=np.float64)
        v = v @ m[:3, :3].T + m[:3, 3]
        if o.name in FIXED_IDX:
            idx = FIXED_IDX[o.name]
        elif n > N_SAMPLE:
            idx = rng.choice(n, N_SAMPLE, replace=False)
            FIXED_IDX[o.name] = idx
        else:
            idx = np.arange(n)
            FIXED_IDX[o.name] = idx
        pts = v[idx]
        bvh = BVHTree.FromObject(eo, deps, deform=True)
        inv = np.asarray(o.matrix_world.inverted(), dtype=np.float64)
        eo.to_mesh_clear()
        out[o.name] = dict(pts=pts, lo=v.min(0), hi=v.max(0), ctr=v.mean(0),
                           bvh=bvh, inv=inv, nverts=n)
    return out


def inside_count(bvh, pts_world, inv):
    """奇偶射线判定 pts 中有多少落在封闭实体内部（批量转局部坐标）。"""
    M3 = inv[:3, :3]
    T = inv[:3, 3]
    loc = pts_world @ M3.T + T
    cnt = 0
    for row in loc:
        o = Vector(row)
        hits = 0
        for _ in range(MAX_HITS):
            r = bvh.ray_cast(o, DIR, 100.0)
            if r[0] is None:
                break
            hits += 1
            o = r[0] + DIR * EPS
        if hits & 1:
            cnt += 1
    return cnt


def measure(fam, deg, spec=None):
    deps = set_pose(fam, deg, spec)
    S = sample_world(deps)
    pairs = []
    for a in range(len(NAMES)):
        na = NAMES[a]
        A = S[na]
        for b in range(a + 1, len(NAMES)):
            nb = NAMES[b]
            B = S[nb]
            lo = np.maximum(A['lo'], B['lo'])
            hi = np.minimum(A['hi'], B['hi'])
            if np.any(hi <= lo):
                continue
            sel_a = A['pts'][np.all((A['pts'] >= B['lo']) & (A['pts'] <= B['hi']), axis=1)]
            sel_b = B['pts'][np.all((B['pts'] >= A['lo']) & (B['pts'] <= A['hi']), axis=1)]
            if not len(sel_a) and not len(sel_b):
                continue
            ia = inside_count(B['bvh'], sel_a, B['inv']) if len(sel_a) else 0
            ib = inside_count(A['bvh'], sel_b, A['inv']) if len(sel_b) else 0
            if ia + ib:
                pairs.append(dict(a=na, b=nb, inside_a=ia, inside_b=ib,
                                  cand_a=int(len(sel_a)), cand_b=int(len(sel_b))))
    pairs.sort(key=lambda r: -(r['inside_a'] + r['inside_b']))
    total = sum(p['inside_a'] + p['inside_b'] for p in pairs)
    cand = sum(p['cand_a'] + p['cand_b'] for p in pairs)
    pairset = {(p['a'], p['b']) for p in pairs}
    ctr = np.stack([S[n]['ctr'] for n in NAMES])
    return dict(family=fam, deg=deg,
                total_inside=total, total_candidates=cand,
                affected_pairs=len(pairs), top=pairs[:12]), ctr, pairset


def main():
    t0 = time.time()
    results = []
    rest_ctr = None
    rest_pairs = None
    for label, fam, d in POSES:
        t = time.time()
        r, ctr, pairset = measure(fam, d)
        r['pose'] = label
        if rest_ctr is None:
            rest_ctr = ctr
            rest_pairs = pairset
        r['max_part_displacement'] = float(np.linalg.norm(ctr - rest_ctr, axis=1).max())
        r['new_clash_pairs'] = sorted(pairset - rest_pairs)
        r['n_new_pairs'] = len(r['new_clash_pairs'])
        r['sec'] = round(time.time() - t, 2)
        # 防空转：非 rest 姿势必须真的让零件动起来
        if d and r['max_part_displacement'] < 1e-4:
            print('FATAL POSE_NOT_APPLIED', label, flush=True)
            raise RuntimeError('pose not applied: ' + label)
        results.append(r)
        print(f"POSE {label:<16} inside={r['total_inside']:>5} "
              f"pairs={r['affected_pairs']:>3} new={r['n_new_pairs']:>2} "
              f"disp={r['max_part_displacement']:.5f} {r['sec']}s", flush=True)
    base = results[0]['total_inside']
    for r in results:
        r['delta_vs_rest'] = r['total_inside'] - base
    json.dump(dict(method='BVH odd-even ray casting, fixed vertex sample',
                   sample_per_part=N_SAMPLE, rest_baseline=base,
                   poses=results, axes=dict(Z='左右外展', X='前后摆动', Y='自转')),
              open(os.path.join(HERE, 'pose_stress.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print('REST_BASELINE', base, 'TOTAL_SEC', round(time.time() - t0, 1), flush=True)
    # 安全角：穿模增量或新增穿模对首次越限的前一档
    thr = max(40, int(base * 0.05))
    safe_angles = {}
    for fam in ['arms_out', 'arms_fwd', 'wings', 'legs', 'combo']:
        seq = sorted([r for r in results if r['family'] == fam], key=lambda x: x['deg'])
        safe = 0
        for r in seq:
            if r['delta_vs_rest'] > thr or r['n_new_pairs'] >= 2:
                break
            safe = r['deg']
        safe_angles[fam] = safe
        print('SAFE_ANGLE', fam, safe, 'threshold', thr,
              [(r['deg'], r['delta_vs_rest'], r['n_new_pairs']) for r in seq], flush=True)
    json.dump(dict(threshold=thr, safe_angles=safe_angles),
              open(os.path.join(HERE, 'pose_safe_angles.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
