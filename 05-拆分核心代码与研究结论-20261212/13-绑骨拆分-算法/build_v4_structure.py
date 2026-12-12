"""L13 结构修正：把腰/髋/腿链从肩链解耦，直接挂躯干。

v2/v3 的层级是单链 肩→胸侧→腰侧→髋→腿甲→腿→脚，抬肩会带动下半身，
不符合装配逻辑。v4 改为躯干下三条并列链：肩链、腰腿链（左右各一）、翼。

只改骨骼 parent，不改 bone head/tail/roll（即 rest pose 不变），
不改任何网格顶点、顶点组或 Armature 修改器。
"""
import json
import os

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = json.load(open(os.path.join(HERE, 'structure_v2.json'), encoding='utf-8'))
NEW = dict(OLD['parents'])
NEW['L_WaistSide'] = 'CORE_Torso'      # 原 L_ChestPanel
NEW['R_WaistSide'] = 'CORE_Torso'      # 原 R_ChestPanel
NEW['R_ChestPin'] = 'R_ChestPanel'     # 原 R_WaistSide（胸销应随胸侧）

arm = bpy.data.objects['PartRig']
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb = arm.data.edit_bones
saved = {b.name: (b.head.copy(), b.tail.copy(), float(b.roll)) for b in eb}
for b in eb:
    b.use_connect = False
for n, p in NEW.items():
    b = eb[n]
    b.parent = eb[p] if p else None
    b.use_connect = False
# 改 parent 后强制还原 rest 位置与 roll，避免任何隐式吸附
for n, (h, t, r) in saved.items():
    b = eb[n]
    b.head = h
    b.tail = t
    b.roll = r
bpy.ops.object.mode_set(mode='OBJECT')

actual = {b.name: b.parent.name if b.parent else None for b in arm.data.bones}
ok = (all(actual.get(n) == p for n, p in NEW.items()) and
      actual.get('CORE_Torso') is None and len(actual) == len(NEW) + 1)
print('PARENTS_OK', ok, 'bones', len(actual), flush=True)
if not ok:
    print('MISMATCH', {n: (p, actual.get(n)) for n, p in NEW.items()
                       if actual.get(n) != p}, flush=True)
    raise RuntimeError('parent mismatch')
for n in ['L_WaistSide', 'R_WaistSide', 'L_Hip', 'L_Foot', 'R_ChestPin']:
    print('CHAIN', n, '->', actual[n], flush=True)

out = os.path.join(HERE, 'parts_v4_structure.blend')
bpy.ops.wm.save_as_mainfile(filepath=out)
json.dump(dict(parents=NEW, changed={k: [OLD['parents'][k], NEW[k]]
                                     for k in NEW if OLD['parents'][k] != NEW[k]}),
          open(os.path.join(HERE, 'v4_structure.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
print('SAVED', out, os.path.getsize(out), flush=True)
