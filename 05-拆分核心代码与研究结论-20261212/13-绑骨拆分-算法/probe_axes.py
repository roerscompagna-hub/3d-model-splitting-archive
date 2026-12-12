import bpy, math, time
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree

arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
mob = {o.name: o for o in bpy.data.objects if o.type == 'MESH'}
deps = bpy.context.evaluated_depsgraph_get()

def reset():
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
    bpy.context.view_layer.update()

def centroid(name):
    eo = mob[name].evaluated_get(deps)
    me = eo.to_mesh()
    c = Vector((0, 0, 0))
    for v in me.vertices:
        c += v.co
    c /= max(1, len(me.vertices))
    eo.to_mesh_clear()
    return mob[name].matrix_world @ c

targets = {
    'L_Shoulder': 'L_Foot', 'R_Shoulder': 'R_Foot',
    'L_Wing': 'L_Wing', 'L_Hip': 'L_Foot',
}
axes = {'X': (1, 0, 0), 'Y': (0, 1, 0), 'Z': (0, 0, 1)}
reset()
base = {n: centroid(n) for n in set(targets.values()) | set(targets.keys())}
print('BASE', {k: tuple(round(v, 4) for v in x) for k, x in base.items()}, flush=True)
for bn, probe in targets.items():
    for an, ax in axes.items():
        reset()
        pb = arm.pose.bones[bn]
        pb.rotation_quaternion = Quaternion(Vector(ax), math.radians(30))
        bpy.context.view_layer.update()
        c = centroid(probe)
        d = c - base[probe]
        print('AXIS', bn, '->', probe, an, 'delta', tuple(round(v, 5) for v in d),
              'len', round(d.length, 5), flush=True)
reset()

t = time.time()
eo = mob['CORE_Torso'].evaluated_get(deps)
bvh = BVHTree.FromObject(eo, deps, deform=True)
print('BVH_BUILD_SEC', round(time.time() - t, 2), 'size', bvh is not None, flush=True)
DIR = Vector((0.7317, 0.2813, 0.6205)).normalized()
t = time.time()
hits = 0
for k in range(400):
    p = Vector((0.0039 + (k % 7) * 0.001, -0.165, 0.485))
    o = p
    for _ in range(16):
        r = bvh.ray_cast(o, DIR, 100.0)
        if r[0] is None:
            break
        hits += 1
        o = r[0] + DIR * 2e-5
print('RAY_400_SEC', round(time.time() - t, 3), 'total_ray_hits', hits, flush=True)
