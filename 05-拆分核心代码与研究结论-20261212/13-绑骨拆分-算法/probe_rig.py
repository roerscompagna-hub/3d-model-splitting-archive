import bpy, json
from mathutils import Vector
s = bpy.context.scene
objs = [o for o in bpy.data.objects if o.type == 'MESH']
print('MESHES', len(objs), flush=True)
mx = set(tuple(round(v, 6) for row in o.matrix_world for v in row) for o in objs)
print('DISTINCT_MATRIX_WORLD', len(mx), list(mx)[:2], flush=True)
arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
print('ARM', arm.name, 'bones', len(arm.data.bones), 'matrix', tuple(round(v,4) for row in arm.matrix_world for v in row)[:4], flush=True)
for n in ['CORE_Torso','L_Shoulder','R_Shoulder','L_Wing','L_Hip','L_Foot']:
    b = arm.data.bones[n]
    print('BONE', n, 'head', tuple(round(v,4) for v in b.head_local),
          'tail', tuple(round(v,4) for v in b.tail_local),
          'parent', b.parent.name if b.parent else None, flush=True)
print('MODIFIERS', [(o.name, [(m.type, getattr(m,'object',None).name if getattr(m,'object',None) else None) for m in o.modifiers]) for o in objs[:2]], flush=True)
print('VG', [(o.name, [g.name for g in o.vertex_groups][:3]) for o in objs[:3]], flush=True)
