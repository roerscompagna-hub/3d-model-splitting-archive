import bpy, json, os, math
import numpy as np
from mathutils import Quaternion, Vector
HERE=os.path.dirname(os.path.abspath(__file__))

def measure(path):
    bpy.ops.wm.open_mainfile(filepath=path)
    arm=bpy.data.objects['PartRig']
    objs=[o for o in bpy.data.objects if o.type=='MESH']
    def ctr():
        dep=bpy.context.evaluated_depsgraph_get(); out={}
        for o in objs:
            eo=o.evaluated_get(dep); me=eo.to_mesh()
            b=np.empty(len(me.vertices)*3,dtype=np.float32); me.vertices.foreach_get('co',b)
            out[o.name]=b.reshape(-1,3).astype(float).mean(0); eo.to_mesh_clear()
        return out
    pb=arm.pose.bones['L_Shoulder']; pb.rotation_mode='QUATERNION'
    pb.rotation_quaternion=Quaternion((1,0,0,0)); bpy.context.view_layer.update(); rest=ctr()
    pb.rotation_quaternion=Quaternion(Vector((1,0,0)),math.radians(60))
    bpy.context.view_layer.update(); pose=ctr()
    return {n:float(np.linalg.norm(pose[n]-rest[n])) for n in rest}

a=measure(os.path.join(HERE,'parts_v2.blend'))
b=measure(os.path.join(HERE,'parts_v4_structure.blend'))
watch=['L_Shoulder','L_ChestPanel','L_WaistSide','L_Hip','L_LegArmor','L_Leg','L_Foot','R_Foot','CORE_Torso']
for n in watch:
    print(f'DECOUPLE {n:<16} v2={a[n]:.6f}  v4={b[n]:.6f}  ratio={b[n]/max(a[n],1e-9):.4f}',flush=True)
leg=[n for n in a if n.startswith(('L_Leg','L_Foot','L_Hip','L_WaistSide'))]
print('LEG_CHAIN_MEAN v2',round(np.mean([a[n] for n in leg]),6),
      'v4',round(np.mean([b[n] for n in leg]),6),flush=True)
json.dump(dict(v2=a,v4=b,leg_chain_mean_v2=float(np.mean([a[n] for n in leg])),
               leg_chain_mean_v4=float(np.mean([b[n] for n in leg]))),
          open(os.path.join(HERE,'decouple_verify.json'),'w',encoding='utf-8'),indent=2)
