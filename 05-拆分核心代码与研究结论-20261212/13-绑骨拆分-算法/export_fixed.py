import bpy, os
HERE = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(HERE, 'parts_fixed')
os.makedirs(out, exist_ok=True)
for n in ['part_02', 'part_05']:
    bpy.ops.object.select_all(action='DESELECT')
    o = bpy.data.objects[n]
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    p = os.path.join(out, n + '.stl')
    try:
        bpy.ops.wm.stl_export(filepath=p, export_selected_objects=True, apply_modifiers=True)
        print('EXPORT_OK', p, os.path.getsize(p), flush=True)
    except Exception as e:
        print('EXPORT_FAIL', n, type(e).__name__, str(e)[:200], flush=True)
