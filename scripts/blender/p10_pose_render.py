import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, sys, math
from mathutils import Matrix, Vector
args = sys.argv[sys.argv.index('--') + 1:]
out = args[0]
helpers = len(args) > 1 and args[1] == 'helpers'   # vanilla one-way helpers: 064 follows the forward left thigh
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
for o in bpy.data.objects:
    if o.type == 'MESH' and arm not in [m.object for m in o.modifiers if m.type == 'ARMATURE'] and o.parent != arm:
        o.hide_render = True
sc = bpy.context.scene
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
def rot(bid, deg):
    pb = arm.pose.bones[f'MhBone_{bid:03d}']
    pb.rotation_mode = 'XYZ'
    # rotate about world X (forward swing) expressed in bone local space
    bm = (arm.matrix_world @ pb.bone.matrix_local).to_3x3()
    ax = bm.inverted() @ Vector((1, 0, 0))
    pb.rotation_mode = 'AXIS_ANGLE'
    pb.rotation_axis_angle = [math.radians(deg), ax.x, ax.y, ax.z]
rot(14, -50); rot(15, 35); rot(18, 25); rot(19, 10)
if helpers:
    rot(64, -50)   # 067/066/069 kept still (right leg goes back; worst case for the back helpers)
bpy.ops.object.mode_set(mode='OBJECT')
sc.render.engine = 'BLENDER_WORKBENCH'
sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'TEXTURE'
sc.render.resolution_x, sc.render.resolution_y = 700, 900
for c in [o for o in bpy.data.objects if o.type == 'CAMERA']: bpy.data.objects.remove(c)
cam_d = bpy.data.cameras.new('c'); cam_d.type = 'ORTHO'; cam_d.ortho_scale = 1.0
cam = bpy.data.objects.new('c', cam_d); sc.collection.objects.link(cam); sc.camera = cam
for name, loc, rotv in (('side', (1.6, -0.15, -0.2), (90, 0, 90)), ('front34', (1.0, -1.3, -0.15), (90, 0, 38))):
    cam.location = loc; cam.rotation_euler = [math.radians(x) for x in rotv]
    sc.render.filepath = f'{out}_{name}.png'
    bpy.ops.render.render(write_still=True)
print('POSE_DONE')
