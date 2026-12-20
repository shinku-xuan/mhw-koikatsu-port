"""Phase 1 (MHW port): turn an Export Prep import made with export_atlas='later' into an MHW-ready FBX.
1. Face (head mod): unlink cf_m_face_00's tex.alpha_mask (same fix as kkbp_fix_headmod_v3.py) AND clear
   that node's image: KKBP's atlas (tools/export_prep/atlas.py _pictures) multiplies the tex.alpha_mask
   image into the light/dark alpha whether or not it is linked, which made the face atlas alpha 0.
2. Delete the teeth (cf_m_tooth) and tongue (cf_m_tang) faces: MHW's face is static, mouth closed.
3. Make Atlas (atlas, body mask none, 4096). body_mask='shown' bakes KKBP's "skin under clothes" mask into the
   skin alpha; with MHW's alpha cut that often makes the hands, arms and legs (or the whole body) transparent.
4. Delete Gag Eyes and Tears objects; remove the shape keys (all at 0, so the basis is the neutral face).
5. Save <out.blend> and export the Collection's FBX to <out.fbx>.
6. Skin alpha check: for the Body faces that were skin before the atlas (cf_m_body, cf_m_face_00) samples the atlas
   alpha at each face's UV centre and prints BODY_ALPHA; BODY_ALPHA_WARN when more than 20 % would be cut out (< 0.5).
   (Eyebrows, eye lines etc. are cut-outs by design and are not checked.)
Usage: blender -b <raw.blend> --python kkbp_mhwprep_v2.py -- <out.blend> <out.fbx> [--body-mask none|shown|every]"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, importlib, argparse
from pathlib import Path
import bpy, bmesh, addon_utils
import numpy as np
ap = argparse.ArgumentParser(prog='kkbp_mhwprep_v2.py')
ap.add_argument('out_blend'); ap.add_argument('out_fbx')
ap.add_argument('--body-mask', choices=('none', 'shown', 'every'), default='none',
                help='KKBP atlas body mask (default none; shown/every cut covered skin via alpha and can make the body transparent in MHW)')
A = ap.parse_args(sys.argv[sys.argv.index('--') + 1:])
out_blend, out_fbx = Path(A.out_blend).resolve(), Path(A.out_fbx).resolve()  # absolute: the collection exporter resolves relative paths against the drive root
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

# record which Body faces are skin, by material before the atlas (the atlas renames materials, faces stay)
SKIN = ('cf_m_body', 'cf_m_face_00')
_names = [s.material.name if s.material else '' for s in body.material_slots]
skin_before = [_names[p.material_index] if _names[p.material_index] in SKIN else '' for p in body.data.polygons]

# 3. atlas
ch = Character.for_tool(bpy.context)
export_prep.make_atlas(ch, 'atlas', log=lambda m: print('ATLAS', m), max_atlas=4096, body_mask=A.body_mask)
print('BODY_MASK', A.body_mask)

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
# 6. skin alpha check: atlas alpha at each skin face's UV centre, as MHW's alpha cut (0.5) will see it
body = next(o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith('Body '))
me = body.data
warn = []
if len(me.polygons) != len(skin_before):
    print('BODY_ALPHA skipped: face count changed', len(skin_before), '->', len(me.polygons))
else:
    uvs = np.empty(len(me.loops) * 2, dtype=np.float32); me.uv_layers.active.data.foreach_get('uv', uvs); uvs = uvs.reshape(-1, 2)
    ls = np.empty(len(me.polygons), dtype=np.int32); me.polygons.foreach_get('loop_start', ls)
    lt = np.empty(len(me.polygons), dtype=np.int32); me.polygons.foreach_get('loop_total', lt)
    mi = np.empty(len(me.polygons), dtype=np.int32); me.polygons.foreach_get('material_index', mi)
    cen = np.add.reduceat(uvs, ls) / lt[:, None]
    skin = np.array(skin_before)
    alpha_cache = {}
    for name in SKIN:
        faces = np.nonzero(skin == name)[0]
        if not len(faces):
            continue
        a = np.empty(len(faces), dtype=np.float32)
        for i in np.unique(mi[faces]):
            sl = body.material_slots[i]
            node = sl.material.node_tree.nodes.get('tex.main.light') if sl.material and sl.material.node_tree else None
            img = node.image if node else None
            sel = mi[faces] == i
            if img is None or not img.size[0]:
                a[sel] = 1.0
                continue
            if img.name not in alpha_cache:
                w, h = img.size
                px = np.empty(w * h * 4, dtype=np.float32); img.pixels.foreach_get(px)
                alpha_cache[img.name] = px[3::4].reshape(h, w)
            al = alpha_cache[img.name]; h, w = al.shape
            c = cen[faces[sel]]
            a[sel] = al[(c[:, 1] % 1.0 * h).astype(int).clip(0, h - 1), (c[:, 0] % 1.0 * w).astype(int).clip(0, w - 1)]
        frac = float((a < 0.5).mean())
        print('BODY_ALPHA', name, 'faces', len(faces), 'cut %.1f%%' % (100 * frac), 'median %.3f' % float(np.median(a)))
        if frac > 0.2:
            warn.append(name)
if warn:
    print('BODY_ALPHA_WARN', warn, '-> this skin would be transparent in MHW; redo this step with --body-mask none (see references/05)')
bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), relative_remap=True)
print('SAVED', out_blend)
