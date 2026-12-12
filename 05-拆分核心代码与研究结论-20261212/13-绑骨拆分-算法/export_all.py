import bpy, os
HERE = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(HERE, 'parts_v2_baseline')
os.makedirs(out, exist_ok=True)
for i in range(23):
    n = f'part_{i:02d}'
    bpy.ops.object.select_all(action='DESELECT')
    o = bpy.data.objects[n]
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    p = os.path.join(out, n + '.stl')
    bpy.ops.wm.stl_export(filepath=p, export_selected_objects=True, apply_modifiers=True)
    print('ALL', n, os.path.getsize(p), flush=True)
