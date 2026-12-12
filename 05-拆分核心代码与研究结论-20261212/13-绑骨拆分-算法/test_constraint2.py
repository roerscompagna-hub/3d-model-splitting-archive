import bpy, math
from mathutils import Quaternion, Vector
arm = bpy.data.objects['PartRig']
pb = arm.pose.bones['L_Shoulder']
obj = bpy.data.objects['L_Foot']

def centroid():
    deps = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(deps); me = eo.to_mesh()
    c = Vector((0,0,0))
    for v in me.vertices: c += v.co
    c /= len(me.vertices)
    eo.to_mesh_clear()
    return c

def reset(q=None):
    pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = q or Quaternion((1,0,0,0))
    bpy.context.view_layer.update()

for c in list(pb.constraints): pb.constraints.remove(c)
reset(); r = centroid()
reset(Quaternion(Vector((1,0,0)), math.radians(10))); c10 = centroid()
reset(Quaternion(Vector((1,0,0)), math.radians(60))); c60 = centroid()
c = pb.constraints.new('LIMIT_ROTATION'); c.name='TEST'; c.owner_space='LOCAL'
c.use_limit_x=True; c.min_x=math.radians(-10); c.max_x=math.radians(10)
c.use_limit_y=False; c.use_limit_z=False; c.use_transform_limit=True
reset(Quaternion(Vector((1,0,0)), math.radians(60))); clim = centroid()
print('DISP_rest_to_10', round((c10-r).length,6), flush=True)
print('DISP_rest_to_60_unconstrained', round((c60-r).length,6), flush=True)
print('DISP_rest_to_60_limited', round((clim-r).length,6), flush=True)
print('DIST_limited_vs_10', round((clim-c10).length,6), flush=True)
print('DIST_limited_vs_rest', round((clim-r).length,6), flush=True)
# 换 XYZ 欧拉模式再测一次
for c in list(pb.constraints): pb.constraints.remove(c)
pb.rotation_mode='XYZ'; pb.rotation_euler=(0,0,0); bpy.context.view_layer.update(); r2=centroid()
c = pb.constraints.new('LIMIT_ROTATION'); c.name='TESTE'; c.owner_space='LOCAL'
c.use_limit_x=True; c.min_x=math.radians(-10); c.max_x=math.radians(10)
c.use_limit_y=False; c.use_limit_z=False; c.use_transform_limit=True
pb.rotation_euler=(math.radians(60),0,0); bpy.context.view_layer.update(); ce=centroid()
pb.rotation_euler=(math.radians(10),0,0); bpy.context.view_layer.update(); ce10=centroid()
print('XYZ_DISP_60_limited', round((ce-r2).length,6), 'XYZ_10', round((ce10-r2).length,6),
      'dist', round((ce-ce10).length,6), flush=True)
