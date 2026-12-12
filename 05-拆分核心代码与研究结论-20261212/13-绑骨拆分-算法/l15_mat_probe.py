import bpy, os
HERE=os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE,'parts_v5d.blend'))
print('=== RIB MATERIAL (SOLID viewport uses diffuse_color) ===',flush=True)
for o in bpy.data.objects:
    if o.name.startswith('DETAIL_RIB_'):
        m=o.data.materials[0]
        b=next((n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None) if m.use_nodes else None
        print('RIB_MAT',m.name,'diffuse',tuple(round(x,3) for x in m.diffuse_color),
              'node_base',tuple(round(x,3) for x in b.inputs['Base Color'].default_value) if b else None,flush=True)
        break
print('=== HIDDEN STATE OF ALL CANDIDATES ===',flush=True)
for o in bpy.data.objects:
    if o.name.startswith(('MIRROR_','SYMREPLACE_')):
        print(' CAND',o.name,'hide_get',o.hide_get(),'hide_render',o.hide_render,
              'colls',[c.name for c in o.users_collection],flush=True)
print('=== ARMATURE DISPLAY ===',flush=True)
a=bpy.data.objects['PartRig']
print('ARM show_in_front',a.show_in_front,'display_type',a.data.display_type,
      'show_axes',a.data.show_axes,'show_names',a.data.show_names,flush=True)
print('=== VIEWPORT OVERLAYS ===',flush=True)
for sc in bpy.data.screens:
    for ar in sc.areas:
        if ar.type=='VIEW_3D':
            sp=ar.spaces.active
            print(' VIEW3D',sc.name,'shading',sp.shading.type,
                  'relationship_lines',sp.overlay.show_relationship_lines,
                  'bones',getattr(sp.overlay,'show_bones',None),
                  'extras',sp.overlay.show_extras,flush=True)
print('=== COLLECTIONS ===',flush=True)
for c in bpy.data.collections:
    print(' COLL',c.name,'objects',len(c.objects),'hide_viewport',c.hide_viewport,flush=True)
