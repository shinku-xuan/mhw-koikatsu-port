"""Blender 4.5: pose the MHW armature (pose bones only, rest matrices untouched) in an action-like pose and render,
to check how the fitted mesh deforms. Does not save the .blend.
Usage: blender -b <fit.blend> --python p2_pose_test.py -- <out_prefix> [pose]   pose: run (default) | crouch | rest
Set BODY_ONLY=1 to render only the Body mesh (skin check)."""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, math
import bpy
from mathutils import Vector, Matrix

args = sys.argv[sys.argv.index('--') + 1:]
prefix = args[0]
pose = args[1] if len(args) > 1 else 'run'
scene = bpy.context.scene
arm = next(o for o in scene.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
P = arm.pose.bones
vl = bpy.context.view_layer

def bone(i): return P[f'MhBone_{i:03d}']

def rotate_world(i, axis, deg):
    pb = bone(i)
    h = pb.head.copy()
    R = Matrix.Rotation(math.radians(deg), 4, Vector(axis).normalized())
    pb.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb.matrix
    vl.update()

def bend_toward(i, child, toward, deg):
    """Rotate bone i about its head so the direction head->child joint turns `deg` toward `toward`."""
    pb = bone(i)
    d = (bone(child).head - pb.head).normalized()
    t = Vector(toward).normalized()
    t = (t - d * d.dot(t)).normalized()
    axis = d.cross(t)
    rotate_world(i, axis, deg)

if pose == 'run':
    bend_toward(6, 7, (0, 0, -1), 65); bend_toward(10, 11, (0, 0, -1), 65)          # arms down
    bend_toward(7, 8, (0, -1, 0), 80); bend_toward(11, 12, (0, -1, 0), 40)          # elbows
    bend_toward(14, 15, (0, -1, 0), 60); bend_toward(18, 19, (0, 1, 0), 25)         # thighs fwd/back
    bend_toward(15, 16, (0, 1, 0), 80); bend_toward(19, 20, (0, 1, 0), 45)          # knees
    rotate_world(16, (1, 0, 0), -25)                                                # left foot
    rotate_world(1, (0, 0, 1), 15); rotate_world(2, (0, 0, 1), 10)                  # waist/chest twist
    rotate_world(4, (0, 0, 1), -30)                                                 # head turn
elif pose == 'rest':
    pass
elif pose == 'crouch':
    bend_toward(6, 7, (0, -1, 0), 70); bend_toward(10, 11, (0, -1, 0), 70)          # arms forward
    bend_toward(7, 8, (0, 0, 1), 90); bend_toward(11, 12, (0, 0, 1), 90)            # elbows up
    for th, kn in ((14, 15), (18, 19)):
        bend_toward(th, kn, (0, -1, 0), 100)                                        # deep hip flex
    for kn, an in ((15, 16), (19, 20)):
        bend_toward(kn, an, (0, 1, 0), 130)                                         # deep knee bend
    rotate_world(2, (1, 0, 0), 20)                                                  # lean forward

w = bpy.data.worlds.new('PreviewWorld'); w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (1, 1, 1, 1); bg.inputs['Strength'].default_value = 1.0
scene.world = w; scene.view_settings.view_transform = 'Standard'
dg = bpy.context.evaluated_depsgraph_get()
objs = [o for o in scene.objects if o.type == 'MESH' and o.parent == arm]
import os
if os.environ.get('BODY_ONLY'):
    for o in objs:
        if not o.name.startswith('Body'):
            o.hide_render = True
    objs = [o for o in objs if o.name.startswith('Body')]
    prefix += '_body'
pts = []
for o in objs:
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    pts += [o.matrix_world @ me.vertices[k].co for k in range(0, len(me.vertices), 7)]
    ev.to_mesh_clear()
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
center = (lo + hi) / 2
size = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z) * 1.05
cd = bpy.data.cameras.new('Cam'); cd.type = 'ORTHO'; cd.ortho_scale = size
cam = bpy.data.objects.new('Cam', cd); scene.collection.objects.link(cam); scene.camera = cam
r = scene.render; r.resolution_x = r.resolution_y = 1000
for name, yaw in (('front', 0), ('side', 90), ('front34', -40), ('back34', 140)):
    a = math.radians(yaw)
    cam.location = center + Vector((math.sin(a) * 10, -math.cos(a) * 10, 0))
    cam.rotation_euler = (math.radians(90), 0, a)
    r.filepath = f'{prefix}_{pose}_{name}.png'
    bpy.ops.render.render(write_still=True)
    print('RENDERED', r.filepath)
