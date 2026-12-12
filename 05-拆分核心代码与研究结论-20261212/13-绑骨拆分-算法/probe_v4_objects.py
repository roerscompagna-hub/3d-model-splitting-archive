import bpy, os
HERE=os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE,'parts_v4.blend'))
for o in sorted([x for x in bpy.data.objects if x.type=='MESH'], key=lambda x:x.name):
    print('OBJ', o.name, 'faces', len(o.data.polygons), 'vg', len(o.vertex_groups),
          'mods', [m.type for m in o.modifiers], 'hide', o.hide_render, flush=True)
print('COLLECTIONS', [c.name for c in bpy.data.collections], flush=True)
arm=bpy.data.objects['PartRig']
print('ARM constraints', sum(len(pb.constraints) for pb in arm.pose.bones), flush=True)
