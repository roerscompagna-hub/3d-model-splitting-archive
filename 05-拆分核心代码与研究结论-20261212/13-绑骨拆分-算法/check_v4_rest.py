import bpy, os, json, numpy as np
from mathutils import Vector
HERE=os.path.dirname(os.path.abspath(__file__))
def snap():
    d=bpy.context.evaluated_depsgraph_get()
    out={}
    for o in bpy.data.objects:
        if o.type!='MESH': continue
        eo=o.evaluated_get(d); me=eo.to_mesh()
        b=np.empty(len(me.vertices)*3,dtype=np.float32); me.vertices.foreach_get('co',b)
        v=b.reshape(-1,3).astype(float)
        out[o.name]=np.array([v.min(0),v.max(0),v.mean(0)])
        eo.to_mesh_clear()
    arm=bpy.data.objects['PartRig']
    bones={x.name:(list(x.head_local),list(x.tail_local)) for x in arm.data.bones}
    return out,bones
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE,'parts_v2.blend'))
a,ba=snap()
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE,'parts_v4_structure.blend'))
b,bb=snap()
print('REST_DEFORM_MAX',max(np.abs(a[n]-b[n]).max() for n in a),flush=True)
print('BONE_REST_MAX',max(max(abs(ba[n][0][k]-bb[n][0][k]),abs(ba[n][1][k]-bb[n][1][k])) for n in ba for k in range(3)),flush=True)
