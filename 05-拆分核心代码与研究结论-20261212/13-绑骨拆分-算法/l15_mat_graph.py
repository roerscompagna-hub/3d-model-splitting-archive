import bpy, os
HERE=os.path.dirname(os.path.abspath(__file__))
for f in ['parts_v5d.blend','parts_v6.blend']:
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE,f))
    m=bpy.data.objects['L_JointPin'].data.materials[0]
    print('===',f,'MAT',m.name,'diffuse',tuple(round(x,3) for x in m.diffuse_color),flush=True)
    nt=m.node_tree
    for n in nt.nodes:
        vals=[]
        for i,inp in enumerate(n.inputs):
            try:
                v=inp.default_value
                if hasattr(v,'__len__'): v=tuple(round(float(x),3) for x in v)
                else: v=round(float(v),3)
            except Exception: v='-'
            vals.append((inp.name,v,inp.is_linked))
        print('  NODE',n.name,n.type,'vals',vals[:6],flush=True)
    for l in nt.links:
        print('  LINK',l.from_node.name,l.from_socket.name,'->',l.to_node.name,l.to_socket.name,flush=True)
