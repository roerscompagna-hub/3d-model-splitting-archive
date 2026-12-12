import bpy, os
HERE = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(HERE, 'parts_baseline')
os.makedirs(out, exist_ok=True)
for n in ['part_02', 'part_05', 'part_10', 'part_13']:
    bpy.ops.object.select_all(action='DESELECT')
    o = bpy.data.objects[n]
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    p = os.path.join(out, n + '.stl')
    bpy.ops.wm.stl_export(filepath=p, export_selected_objects=True, apply_modifiers=True)
    print('BASE_OK', n, os.path.getsize(p), flush=True)
