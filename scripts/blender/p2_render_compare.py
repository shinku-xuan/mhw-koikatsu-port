"""Blender 4.5: render front/side/back of the fitted character next to the original KK proportions (uniform scale S,
soles on the MHW floor), same camera, for a stretch check. Writes <prefix>_<view>_{orig,fit}.png and guides JSON.
Usage: blender -b <fit.blend> --python p2_render_compare.py -- <char.fbx> <prefix> <S>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, math
import bpy
from mathutils import Vector, Matrix

fbx, prefix, S = sys.argv[sys.argv.index('--') + 1:]
S = float(S)
scene = bpy.context.scene
mhw = next(o for o in scene.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
fitted = [o for o in scene.objects if o.type == 'MESH' and o.parent == mhw]

before = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=fbx)
new = [o for o in bpy.data.objects if o not in before]
orig_arm = next(o for o in new if o.type == 'ARMATURE')
orig = [o for o in new if o.type == 'MESH']
kk_floor = min((o.matrix_world @ v.co).z for o in orig for v in o.data.vertices)
orig_arm.matrix_world = Matrix.Translation((0, 0, -0.9865)) @ Matrix.Scale(S, 4) @ Matrix.Translation((0, 0, -kk_floor)) @ orig_arm.matrix_world
bpy.context.view_layer.update()

w = bpy.data.worlds.new('PreviewWorld'); w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (1, 1, 1, 1); bg.inputs['Strength'].default_value = 1.0
scene.world = w
scene.view_settings.view_transform = 'Standard'

pts = [o.matrix_world @ Vector(c) for o in fitted + orig for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
center = (lo + hi) / 2
height = hi.z - lo.z
cam_data = bpy.data.cameras.new('Cam'); cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('Cam', cam_data); scene.collection.objects.link(cam); scene.camera = cam
r = scene.render
r.resolution_x, r.resolution_y = 1000, 1100
r.film_transparent = False
scale = max(height, (hi.x - lo.x), (hi.y - lo.y)) * 1.04
cam_data.ortho_scale = scale

def show(objs_on):
    for o in fitted + orig:
        o.hide_render = o not in objs_on

views = {'front': 0, 'side': 90, 'back': 180}
for name, yaw in views.items():
    a = math.radians(yaw)
    cam.location = center + Vector((math.sin(a) * 10, -math.cos(a) * 10, 0))
    cam.rotation_euler = (math.radians(90), 0, a)
    for tag, objs in (('orig', orig), ('fit', fitted)):
        show(objs)
        r.filepath = f'{prefix}_{name}_{tag}.png'
        bpy.ops.render.render(write_still=True)
        print('RENDERED', r.filepath)

# guide lines: MHW joint heights -> image rows
MH = {int(b.name[7:]): mhw.matrix_world @ b.head_local for b in mhw.data.bones if b.name[7:].isdigit()}
def row(z):
    top = center.z + scale * r.resolution_y / max(r.resolution_x, r.resolution_y) / 2
    return round((top - z) / (scale / max(r.resolution_x, r.resolution_y)))
guides = {'floor': row(-0.9865), 'ankle(16)': row(MH[16].z), 'knee(15)': row(MH[15].z), 'hip(14)': row(MH[14].z),
          'chest(2)': row(MH[2].z), 'shoulder(6)': row(MH[6].z), 'head(4)': row(MH[4].z)}
json.dump({'guides': guides, 'S': S}, open(prefix + '_guides.json', 'w'))
print('GUIDES', guides)
