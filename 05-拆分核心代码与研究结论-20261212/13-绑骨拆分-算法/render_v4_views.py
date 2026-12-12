"""L13 可见对照渲染：rest / 候选开启 / 极端姿势约束开与关。

blender.exe -b parts_v3.blend --python render_v3_views.py
"""
import math
import os

import bpy
from mathutils import Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
s = bpy.context.scene
arm = bpy.data.objects['PartRig']
PREFIX = ('MIRROR_', 'SYMREPLACE_')
main = [o for o in bpy.data.objects if o.type == 'MESH' and not o.name.startswith(PREFIX)]
cands = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith(PREFIX)]


def hide_candidates(show=()):
    for o in cands:
        o.hide_render = o.name not in show
    for o in main:
        o.hide_render = False


def reset_pose():
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
    bpy.context.view_layer.update()


def mute_all(v):
    for pb in arm.pose.bones:
        for c in pb.constraints:
            if c.name.startswith('L13_LIMIT'):
                c.mute = v
    bpy.context.view_layer.update()


def arms_fwd(deg):
    for n in ['L_Shoulder', 'R_Shoulder']:
        arm.pose.bones[n].rotation_quaternion = Quaternion(
            Vector((1, 0, 0)), math.radians(deg))
    bpy.context.view_layer.update()


def render(tag):
    s.render.filepath = os.path.join(HERE, f'v4_{tag}.png')
    bpy.ops.render.render(write_still=True)
    print('RENDER_OK', tag, flush=True)


# 1. rest，候选全关
hide_candidates()
reset_pose()
render('rest')

# 2. 4 个孤件镜像候选打开（橙色）
mirrors = tuple(o.name for o in cands if o.name.startswith('MIRROR_'))
hide_candidates(mirrors)
render('candidates_on')

# 3. 同一 60 度前后摆臂，约束关闭 vs 开启
hide_candidates()
mute_all(True)
arms_fwd(60)
render('pose_unclamped')
mute_all(False)
render('pose_clamped')

# 收尾：回到 rest，不写回文件
reset_pose()
hide_candidates()
print('DONE', flush=True)
