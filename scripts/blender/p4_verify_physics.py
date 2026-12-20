"""Phase 4 check (Blender 4.5): trial-export the mod3 of a p4 blend next to its ctc/ccl (Temp only), render rest and a
'swing' pose of the chain bones (flat emissive textures), then re-import mod3+ctc+ccl with the addon and report.
Usage: blender -b <p4.blend> --python p4_verify_physics.py -- <ctc> <ccl> <tmp_dir> <png_dir> <render_prefix>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, math, shutil, json, io, contextlib
from pathlib import Path
import bpy
from mathutils import Vector, Quaternion
a = sys.argv[sys.argv.index('--') + 1:]
ctc, ccl, tmp, pngdir, prefix = Path(a[0]), Path(a[1]), Path(a[2]), Path(a[3]), a[4]
tmp.mkdir(parents=True, exist_ok=True)
stem = 'f_body_kkport_trial'
mod3 = tmp / f'{stem}.mod3'
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
col = arm.users_collection[0]
bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
r = bpy.ops.mhw_mod3.export_mhw_mod3('EXEC_DEFAULT', filepath=str(mod3))
shutil.copyfile(ctc, tmp / f'{stem}.ctc'); shutil.copyfile(ccl, tmp / f'{stem}.ccl')
res = {'export': list(r), 'mod3_size': mod3.stat().st_size}

# ---------- renders ----------
sc = bpy.context.scene
for c in list(bpy.context.view_layer.layer_collection.children):
    if c.collection != col and col.name not in [x.name for x in c.collection.children_recursive]:
        c.exclude = True
for o in col.objects:
    if o.type == 'MESH':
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
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 2.0
def shoot(tag):
    for view, ang in (('front', 0), ('side', 90), ('back', 180)):
        rr = math.radians(ang); d = Vector((math.sin(rr), -math.cos(rr), 0)) * 5
        cam.location = Vector((0, 0, -0.22)) + d; cam.rotation_euler = (math.radians(90), 0, rr)
        sc.render.filepath = f'{prefix}_{tag}_{view}.png'; bpy.ops.render.render(write_still=True)
shoot('rest')
# swing: twin tails/ribbons back and up (like running), band and apron forward, coat tails and back ribbon kicked back
SWING = {range(300, 308): 12, range(310, 318): 12, range(320, 325): 15, range(326, 331): 15,
         range(340, 349): -10, range(350, 359): -10, range(360, 365): 18, range(366, 371): 18,
         range(372, 375): -20, range(376, 381): 15,
         range(382, 386): 20, range(387, 391): 20}
for pb in arm.pose.bones:
    i = int(pb.name[7:])
    for rg, deg in SWING.items():
        if i in rg:
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = Quaternion((1, 0, 0), math.radians(deg))   # local X == world X for these bones
bpy.context.view_layer.update()
shoot('swing')
for pb in arm.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)

# ---------- re-import mod3 + ctc + ccl ----------
bpy.ops.wm.read_homefile(use_empty=True)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(mod3), directory=str(tmp), files=[{'name': mod3.name}],
                                     loadMaterials=False, loadMrl3Data=False, loadPhysics=True)
log = buf.getvalue()
arm2 = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
chains = [o for o in bpy.data.objects if o.get('~TYPE') == 'MHW_CTC_CHAIN']
nodes = [o for o in bpy.data.objects if o.get('~TYPE') == 'MHW_CTC_NODE']
colls = [o for o in bpy.data.objects if o.get('~TYPE', '').startswith('MHW_CCL')]
res.update({'reimport_bones': len(arm2.data.bones), 'reimport_meshes': len([o for o in bpy.data.objects if o.type == 'MESH']),
            'ctc_chains': len(chains), 'ctc_nodes': len(nodes), 'ccl_objects': len(colls),
            'log': [l for l in log.splitlines() if any(k in l for k in ('Chain', 'Mismatch', 'Collision', 'ccl', 'CCL', 'Warning', '警告', 'rror'))][:30]})
print('P4_VERIFY', json.dumps(res, ensure_ascii=False))
