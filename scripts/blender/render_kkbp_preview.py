"""Render preview views of an imported KKBP character without saving the .blend.
Usage: blender -b <file.blend> --python render_kkbp_preview.py -- <out_prefix> [--flat-world]"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, math
import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
out_prefix = args[0]
scene = bpy.context.scene
# Export Prep / FBX materials are Principled BSDF and need light; add a flat grey world when the scene has none.
if scene.world is None or '--flat-world' in args:
    w = bpy.data.worlds.new('PreviewWorld'); w.use_nodes = True
    bg = w.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (1, 1, 1, 1); bg.inputs['Strength'].default_value = 1.0
    scene.world = w
    scene.view_settings.view_transform = 'Standard'
targets = [o for o in scene.objects if o.type == 'MESH' and o.visible_get() and not o.name.startswith('WGT')]
dg = bpy.context.evaluated_depsgraph_get()
pts = []
for o in targets:
    pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
center = (lo + hi) / 2
height = hi.z - lo.z
print('BOUNDS', tuple(round(v, 3) for v in lo), tuple(round(v, 3) for v in hi))

cam_data = bpy.data.cameras.new('PreviewCam')
cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('PreviewCam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
r = scene.render
r.resolution_x, r.resolution_y, r.resolution_percentage = 800, 1200, 100
r.film_transparent = False
r.image_settings.file_format = 'PNG'

def shoot(name, yaw_deg, z_frac=0.5, scale_frac=1.08, zoom_center=None):
    c = zoom_center or Vector((center.x, center.y, lo.z + height * z_frac))
    d = 10.0
    yaw = math.radians(yaw_deg)
    cam.location = c + Vector((math.sin(yaw) * d, -math.cos(yaw) * d, 0))
    cam.rotation_euler = (math.radians(90), 0, yaw)
    cam_data.ortho_scale = height * scale_frac
    r.filepath = f'{out_prefix}_{name}.png'
    bpy.ops.render.render(write_still=True)
    print('RENDERED', r.filepath)

shoot('front', 0)
shoot('back', 180)
shoot('side', 90)
shoot('front34', -35)
# Face close-up
r.resolution_x, r.resolution_y = 900, 900
shoot('face', 0, z_frac=0.90, scale_frac=0.20)
