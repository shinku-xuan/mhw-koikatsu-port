"""Phase 3 (Blender 4.5): MHW materials for a fitted blend (version A or B).
1. Split the bound meshes by material (mod3 takes one material per mesh) and name them
   Group_0_Sub_<n>__<material> with materials <prefix>_* (see p3_prepare_textures.py); keep only the UV layer the
   atlas uses; atlas slots listed in character.json "drop" (teeth/tongue) are dropped.
2. Build an mrl3 collection from the template mrl3 made by tools/mk_template_mrl3.py (vanilla PL_Mt with base 0.5,
   emissive 1.5, colour map also used as emissive, null normal/RMT/CMM): the template material is duplicated for every
   <prefix>_* material with AlbedoMap/EmissiveMap = <texdir><name>; AlbedoBlendMap stays the game's own
   Assets\\default_tex\\snow_Col_CMM.
3. Save <out.blend>; optionally export the mrl3 to <out.mrl3> and read it back.
Usage: blender -b <fit.blend> --python p3_setup_materials.py -- <character.json> <template.mrl3> <out.blend> [out.mrl3]"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, zlib
from pathlib import Path
import bpy

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import kkport_character
CH = kkport_character.load(args[0])
template_mrl3, out_blend = args[1], args[2]
out_mrl3 = args[3] if len(args) > 3 else None
if Path(out_blend).exists():
    raise RuntimeError(f'Refusing to overwrite {out_blend}')
NAMES = {k: v['name'] for k, v in CH['atlases'].items()}
DROP = CH['drop']                      # e.g. teeth/tongue atlas, no faces left
TEMPLATE_HASH = str(zlib.crc32(b'kkport_template') ^ 0xffffffff)   # material written by mk_template_mrl3.py
TEXDIR = CH['texdir']

arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
col = arm.users_collection[0]
meshes = [o for o in col.objects if o.type == 'MESH' and o.parent == arm]
report = {'meshes': [], 'uv': {}}

# ---- rename materials ----
for o in meshes:
    for s in o.material_slots:
        base = s.material.name.split('.')[0] if s.material.name.split('.')[-1].isdigit() else s.material.name
        if base in NAMES:
            tgt = NAMES[base]
            if tgt in bpy.data.materials and bpy.data.materials[tgt] is not s.material:
                s.material = bpy.data.materials[tgt]      # alias atlas: share the existing material (no .001)
            else:
                s.material.name = tgt

# ---- keep the render UV layer only ----
for o in meshes:
    uvs = o.data.uv_layers
    keep = next((u for u in uvs if u.active_render), uvs[0]).name
    drop = [u.name for u in uvs if u.name != keep]
    report['uv'][o.name] = {'kept': keep, 'removed': drop}
    for n in drop:                      # re-lookup by name: removing invalidates other layer refs
        uvs.remove(uvs[n])
    o.data.uv_layers[0].name = 'UVMap'

# ---- split by material ----
bpy.ops.object.select_all(action='DESELECT')
parts = []
for o in meshes:
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.separate(type='MATERIAL')
    bpy.ops.object.mode_set(mode='OBJECT')
    parts += list(bpy.context.selected_objects)
    bpy.ops.object.select_all(action='DESELECT')
final = []
for o in parts:
    used = {p.material_index for p in o.data.polygons}
    if not used:
        bpy.data.objects.remove(o); continue
    mat = o.material_slots[used.pop()].material
    with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
        bpy.ops.object.material_slot_remove_unused()
    if mat.name in DROP:
        bpy.data.objects.remove(o); continue
    final.append((mat.name, o))
final.sort(key=lambda t: (t[0], t[1].name))
for i, (mname, o) in enumerate(final):
    o.name = f'Group_0_Sub_{i}__{mname}'
    o.data.name = o.name
    groups_used = {o.vertex_groups[g.group].name for v in o.data.vertices for g in v.groups if g.weight > 0}
    report['meshes'].append({'name': o.name, 'verts': len(o.data.vertices), 'faces': len(o.data.polygons),
                             'groups': len(groups_used)})

# ---- mrl3 ----
before = set(bpy.data.objects)
before_cols = set(bpy.data.collections)
p = Path(template_mrl3)
bpy.ops.mhw_mrl3.import_mhw_mrl3(filepath=str(p), directory=str(p.parent), files=[{'name': p.name}])
mrl3_col = next(c for c in bpy.data.collections if c not in before_cols)
imported = [o for o in bpy.data.objects if o not in before and o.get('~TYPE') == 'MHW_MRL3_MATERIAL']
template = next(o for o in imported if o.mhw_mrl3_material.materialNameHash == TEMPLATE_HASH)
mrl3_col.name = f"{CH['prefix']}.mrl3"
made = []
for i, mname in enumerate(sorted({n for n, _ in final})):   # one mrl3 material per name (alias atlases share)
    m = template.copy()
    mrl3_col.objects.link(m)
    mm = m.mhw_mrl3_material
    mm.materialName = mname
    for item in mm.mapList_items:
        if item.code and item.name in ('AlbedoMap', 'EmissiveMap'):
            item.value = TEXDIR + mname
    m.name = f'Mrl3 Material {i:02d} ({mname})'
    made.append(m)
for o in imported:
    bpy.data.objects.remove(o)
report['mrl3'] = [{'obj': m.name, 'material': m.mhw_mrl3_material.materialName, 'mmtr': m.mhw_mrl3_material.mmtrName,
                   'maps': {i.name: i.value for i in m.mhw_mrl3_material.mapList_items if i.value and not i.value.startswith('Assets')}}
                  for m in made]
bpy.ops.wm.save_as_mainfile(filepath=out_blend)

if out_mrl3:
    sc = bpy.context.scene.mhw_mrl3_toolpanel
    sc.exportMrl3Collection = mrl3_col
    r = bpy.ops.mhw_mrl3.export_mhw_mrl3('EXEC_DEFAULT', filepath=out_mrl3)
    report['mrl3_export'] = list(r)
print('P3_REPORT', json.dumps(report, ensure_ascii=False))
