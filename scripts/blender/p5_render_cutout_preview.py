"""Preview what MHW shows with alphaCoef [0,112,4,4]: emissive colour, alpha cut at 0.5 (Cycles, orthographic, front).
Catches texture alpha problems before going in game (the v1 "black shorts" and black eye boxes showed up here).
Usage: blender -b <p5 blend> --python p5_render_cutout_preview.py -- <png_dir> <out_prefix>
Writes <out_prefix>_legs.png, _face.png, _body.png. Textures: <png_dir>/<material>.png (the phase-3 png dir)."""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, math, sys
from pathlib import Path
from mathutils import Vector
png = Path(sys.argv[sys.argv.index('--') + 1]); prefix = sys.argv[sys.argv.index('--') + 2]
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
col = arm.users_collection[0]
for c in list(bpy.context.view_layer.layer_collection.children):
    if c.collection != col and col.name not in [x.name for x in c.collection.children_recursive]:
        c.exclude = True
sc = bpy.context.scene
for o in col.objects:
    if o.type == 'MESH':
        mn = o.name.split('__', 1)[1].split('.')[0]
        m = bpy.data.materials.new('R_' + mn); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
        tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(str(png / f'{mn}.png'))
        em = nt.nodes.new('ShaderNodeEmission'); tr = nt.nodes.new('ShaderNodeBsdfTransparent'); mix = nt.nodes.new('ShaderNodeMixShader'); out = nt.nodes.new('ShaderNodeOutputMaterial')
        gt = nt.nodes.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = 0.5
        nt.links.new(tex.outputs['Alpha'], gt.inputs[0]); nt.links.new(gt.outputs[0], mix.inputs[0])
        nt.links.new(tex.outputs['Color'], em.inputs['Color']); nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], out.inputs[0])
        o.data.materials.clear(); o.data.materials.append(m)
w = bpy.data.worlds.new('W'); w.color = (0.25, 0.25, 0.3); sc.world = w
sc.render.engine = 'CYCLES'; sc.cycles.samples = 8; sc.cycles.device = 'CPU'; sc.cycles.transparent_max_bounces = 32
sc.view_settings.view_transform = 'Standard'
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'
h = (arm.matrix_world @ arm.data.bones['MhBone_004'].head_local).z
for tag, scale, z, res in (('legs', 0.8, -0.45, (600, 700)), ('face', 0.22, h + 0.07, (700, 700)), ('body', 1.35, (h - 1.0) / 2, (700, 1000))):
    cam.data.ortho_scale = scale; sc.render.resolution_x, sc.render.resolution_y = res
    cam.location = Vector((0, -3, z)); cam.rotation_euler = (math.radians(90), 0, 0)
    sc.render.filepath = f'{prefix}_{tag}.png'; bpy.ops.render.render(write_still=True)
