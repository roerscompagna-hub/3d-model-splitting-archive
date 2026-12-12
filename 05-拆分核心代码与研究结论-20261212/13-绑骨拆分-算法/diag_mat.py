import bpy
s=bpy.context.scene
print('ENGINE',s.render.engine,'VIEW',s.view_settings.view_transform,'LOOK',s.view_settings.look)
print('WORLD', s.world.name if s.world else None)
print('LIGHTS',[(o.name,round(o.data.energy,2)) for o in bpy.data.objects if o.type=='LIGHT'])
for n in ['CORE_Torso','L_Wing','R_ChestPin','L_Foot']:
    o=bpy.data.objects[n]; m=o.data.materials[0] if o.data.materials else None
    print('OBJ',n,'slots',len(o.material_slots),'mats',[x.name if x else None for x in o.data.materials],
          'idx',set(p.material_index for p in o.data.polygons))
    if m:
        print('  MAT',m.name,'diffuse',tuple(round(v,3) for v in m.diffuse_color),'use_nodes',m.use_nodes,
              'nodes',[(x.name,x.type) for x in m.node_tree.nodes] if m.use_nodes else None)
        b=m.node_tree.nodes.get('Principled BSDF')
        print('  BSDF',b is not None,'base',tuple(round(v,3) for v in b.inputs['Base Color'].default_value) if b else None)
