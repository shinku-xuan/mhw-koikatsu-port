"""Phase 1 (MHW port): turn an Export Prep import made with export_atlas='later' into an MHW-ready FBX.
1. Face (head mod): unlink cf_m_face_00's tex.alpha_mask (same fix as kkbp_fix_headmod_v3.py) AND clear
   that node's image: KKBP's atlas (tools/export_prep/atlas.py _pictures) multiplies the tex.alpha_mask
   image into the light/dark alpha whether or not it is linked, which made the face atlas alpha 0.
2. Delete the teeth (cf_m_tooth) and tongue (cf_m_tang) faces: MHW's face is static, mouth closed.
3. Make Atlas (atlas, body mask shown, 4096).
4. Delete Gag Eyes and Tears objects; remove the shape keys (all at 0, so the basis is the neutral face).
5. Save <out.blend> and export the Collection's FBX to <out.fbx>.
Usage: blender -b <raw.blend> --python kkbp_mhwprep_v2.py -- <out.blend> <out.fbx>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, importlib
from pathlib import Path
import bpy, bmesh, addon_utils
out_blend, out_fbx = (Path(p).resolve() for p in sys.argv[sys.argv.index('--') + 1:])  # absolute: the collection exporter resolves relative paths against the drive root
for p in (out_blend, out_fbx):
    if p.exists():
        raise RuntimeError(f'Refusing to overwrite {p}')
mod = 'bl_ext.user_default.kkbp'
addon_utils.enable(mod, default_set=False)
Character = importlib.import_module(mod + '.character').Character
export_prep = importlib.import_module(mod + '.tools.export_prep')

# 1. face alpha
nt = bpy.data.materials['cf_m_face_00'].node_tree
sh = nt.nodes['shader']
n = 0
for l in list(nt.links):
    if l.from_node.name == 'tex.alpha_mask' and l.to_node == sh:
        nt.links.remove(l); n += 1
sh.inputs['Alpha mask'].default_value = (1, 1, 1, 1)
sh.inputs['Alpha mask alpha'].default_value = 1.0
am = nt.nodes['tex.alpha_mask']
print('FACE_ALPHA_LINKS_REMOVED', n, 'MASK_IMAGE_CLEARED', am.image.name if am.image else None)
am.image = None

# 2. teeth and tongue
body = next(o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith('Body '))
drop = {i for i, s in enumerate(body.material_slots) if s.material and s.material.name in ('cf_m_tooth', 'cf_m_tang')}
bm = bmesh.new(); bm.from_mesh(body.data)
faces = [f for f in bm.faces if f.material_index in drop]
bmesh.ops.delete(bm, geom=faces, context='FACES')
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context='VERTS')
bm.to_mesh(body.data); bm.free(); body.data.update()
print('MOUTH_FACES_REMOVED', len(faces), 'BODY_VERTS', len(body.data.vertices))

# 3. atlas
ch = Character.for_tool(bpy.context)
export_prep.make_atlas(ch, 'atlas', log=lambda m: print('ATLAS', m), max_atlas=4096, body_mask='shown')

# 4. gag eyes, tears, shape keys
for o in [o for o in bpy.data.objects if o.type == 'MESH' and (o.name.startswith('Gag Eyes ') or o.name.startswith('Tears '))]:
    me = o.data; bpy.data.objects.remove(o); bpy.data.meshes.remove(me)
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    if o.data.shape_keys:
        if o.data.shape_keys.animation_data:
            o.data.shape_keys.animation_data_clear()
        o.shape_key_clear()
    with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
        bpy.ops.object.material_slot_remove_unused()
    print('MESH', o.name, len(o.data.vertices), [s.material.name for s in o.material_slots])

# 5. save + FBX
bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), relative_remap=True)
col = ch.collection
ex = col.exporters[0]
props = ex.export_properties
print('EXPORTER', ex.name, {k: getattr(props, k) for k in ('use_selection', 'object_types', 'add_leaf_bones', 'primary_bone_axis',
      'secondary_bone_axis', 'axis_forward', 'axis_up', 'apply_unit_scale', 'apply_scale_options', 'global_scale', 'path_mode',
      'embed_textures', 'bake_anim', 'use_armature_deform_only', 'mesh_smooth_type') if hasattr(props, k)})
props.filepath = str(out_fbx)
with bpy.context.temp_override(collection=col):
    r = bpy.ops.collection.export_all()
print('EXPORT', r, out_fbx.exists() and out_fbx.stat().st_size)
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    for sl in o.material_slots:
        img = sl.material.node_tree.nodes.get('tex.main.light').image
        a = list(img.pixels[3::4]) if img.has_data or img.size[0] else []
        print('ALPHA', sl.material.name, img.size[:], 'mean %.3f' % (sum(a) / len(a)) if a else '-')
bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), relative_remap=True)
print('SAVED', out_blend)
