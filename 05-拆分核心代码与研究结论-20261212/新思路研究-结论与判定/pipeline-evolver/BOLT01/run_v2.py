# -*- coding: utf-8 -*-
"""BOLT01 端到端重跑：验证 solidify 直通 + pipeline 已分件装配体路由 + 几何门禁。"""
import json
import os
import subprocess
import sys
import time
import traceback

PROTO = r'D:/workbd/2026-10-25-15-27-35/proto'
SKILL = r'<LOCAL_PATH>/.workbuddy/skills/pipeline-evolver'
GLB = r'D:/workbd/step_probe/BOLT01_colored.glb'
BASE = r'<LOCAL_PATH>/新思路研究skill/pipeline-evolver/BOLT01'
OUT = os.path.join(BASE, 'run_v2')
sys.path.insert(0, PROTO)

record = dict(input=GLB, output_dir=OUT, started=time.strftime('%Y-%m-%dT%H:%M:%S'))

# 1) cslib.solidify 本体直通验证（不靠 pipeline 路由）
try:
    import cslib as cs
    raw = cs.load_mesh(GLB)
    t = time.time()
    solid, grid = cs.solidify(raw, return_voxels=True)
    record['solidify'] = dict(
        ok=True, watertight=bool(solid.is_watertight),
        euler=int(solid.euler_number), faces=len(solid.faces),
        vol_in=round(float(raw.volume), 1), vol_out=round(float(solid.volume), 1),
        grid_none=grid is None, seconds=round(time.time() - t, 2))
    print('SOLIDIFY', record['solidify'], flush=True)
except Exception as e:
    record['solidify'] = dict(ok=False, error=f'{type(e).__name__}: {e}',
                              tb=traceback.format_exc()[-600:])
    print('SOLIDIFY FAIL', record['solidify']['error'], flush=True)

# 2) pipeline.run 端到端（默认 preassembled='auto'）
try:
    import pipeline
    t = time.time()
    log, items = pipeline.run(GLB, OUT, verbose=False)
    record['run'] = dict(
        ok=True,
        preassembled=log.get('preassembled'),
        verify=log.get('verify'),
        parts=len(items),
        seconds=round(time.time() - t, 1))
    print('RUN OK', json.dumps(record['run'], ensure_ascii=False), flush=True)
except Exception as e:
    record['run'] = dict(ok=False, error=f'{type(e).__name__}: {e}',
                         tb=traceback.format_exc()[-1200:])
    print('RUN FAIL', record['run']['error'], flush=True)

# 3) 几何门禁（只比 assembly.glb）
if record.get('run', {}).get('ok'):
    asm = os.path.join(OUT, 'assembly.glb')
    gate = os.path.join(BASE, 'gate_run_v2.json')
    p = subprocess.run(
        [sys.executable, os.path.join(SKILL, 'scripts', 'geometry_gate.py'),
         '--input', GLB, '--output', asm, '--out', gate],
        capture_output=True, text=True, encoding='utf-8', errors='replace')
    record['gate'] = dict(returncode=p.returncode, stdout=p.stdout.strip(),
                          stderr=p.stderr.strip()[-500:], report=gate)
    if os.path.exists(gate):
        rep = json.load(open(gate, encoding='utf-8'))
        record['gate']['state'] = rep.get('state')
        record['gate']['summary'] = rep.get('summary')
        record['gate']['failures'] = rep.get('failures')
    print('GATE', record['gate'].get('state'),
          record['gate'].get('stdout'), flush=True)

record['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S')
json.dump(record, open(os.path.join(BASE, 'run_v2_record.json'), 'w',
                       encoding='utf-8'), ensure_ascii=False, indent=2)
print('DONE ->', os.path.join(BASE, 'run_v2_record.json'), flush=True)
