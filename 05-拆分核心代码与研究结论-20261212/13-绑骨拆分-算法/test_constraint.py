import bpy, math
from mathutils import Quaternion, Vector
arm = bpy.data.objects['PartRig']
pb = arm.pose.bones['L_Shoulder']
pb.rotation_mode = 'QUATERNION'
c = pb.constraints.new('LIMIT_ROTATION')
c.name = 'TEST_LIMIT'
c.owner_space = 'LOCAL'
c.use_limit_x = True
c.min_x = math.radians(-10); c.max_x = math.radians(10)
c.use_limit_y = False; c.use_limit_z = False
c.use_transform_limit = True
pb.rotation_quaternion = Quaternion(Vector((1, 0, 0)), math.radians(60))
bpy.context.view_layer.update()
deps = bpy.context.evaluated_depsgraph_get()
epb = arm.evaluated_get(deps).pose.bones['L_Shoulder']
print('RAW_QUAT_ANGLE_DEG', round(math.degrees(pb.rotation_quaternion.angle), 2), flush=True)
print('EVAL_EULER_DEG', [round(math.degrees(v), 2) for v in epb.matrix_basis.to_euler()], flush=True)
print('EVAL_MATRIX_BASIS_EULER', [round(math.degrees(v), 2) for v in epb.matrix.to_euler()], flush=True)
# 用顶点位移验证：约束生效时位移应明显小于 60 度
obj = bpy.data.objects['L_Foot']
eo = obj.evaluated_get(deps)
me = eo.to_mesh()
c0 = Vector((0, 0, 0))
for v in me.vertices: c0 += v.co
c0 /= len(me.vertices)
eo.to_mesh_clear()
for c in list(pb.constraints): pb.constraints.remove(c)
pb.rotation_quaternion = Quaternion(Vector((1, 0, 0)), math.radians(60))
bpy.context.view_layer.update()
deps = bpy.context.evaluated_depsgraph_get()
eo = obj.evaluated_get(deps); me = eo.to_mesh()
c1 = Vector((0, 0, 0))
for v in me.vertices: c1 += v.co
c1 /= len(me.vertices)
eo.to_mesh_clear()
print('CENTROID_WITH_VS_WITHOUT', round((c1-c0).length, 6), flush=True)
