"""Render a (re-imported) mod3 with flat emissive textures to check UVs after the mod3 round trip.
Mesh names Group_x_Sub_y__<mat>; textures <png_dir>/<mat>.png.
Usage: blender -b --python p3_render_mod3_textured.py -- <file.mod3> <png_dir> <out_prefix>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, math
from pathlib import Path
import bpy
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
mod3, pngdir, prefix = Path(a[0]), Path(a[1]), a[2]
bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(mod3), directory=str(mod3.parent), files=[{'name': mod3.name}])
sc = bpy.context.scene
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    mat_name = o.name.split('__', 1)[1].split('.')[0]
    m = bpy.data.materials.new('R_' + mat_name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(str(pngdir / f'{mat_name}.png'))
    em = nt.nodes.new('ShaderNodeEmission'); tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mix = nt.nodes.new('ShaderNodeMixShader'); out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(tex.outputs['Color'], em.inputs['Color']); nt.links.new(tex.outputs['Alpha'], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], out.inputs[0])
    m.surface_render_method = 'DITHERED'
    o.data.materials.clear(); o.data.materials.append(m)
w = bpy.data.worlds.new('W'); w.color = (1, 1, 1); sc.world = w
sc.render.engine = 'BLENDER_EEVEE_NEXT'; sc.render.resolution_x, sc.render.resolution_y = 1300, 1400
sc.view_settings.view_transform = 'Standard'
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1.95
for tag, ang in (('front', 0), ('back', 180), ('side', 90)):
    r = math.radians(ang); d = Vector((math.sin(r), -math.cos(r), 0)) * 5
    cam.location = Vector((0, 0, -0.22)) + d
    cam.rotation_euler = (math.radians(90), 0, r)
    sc.render.filepath = f'{prefix}_{tag}.png'; bpy.ops.render.render(write_still=True)
print('RENDERED')
