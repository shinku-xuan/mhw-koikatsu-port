"""Phase 2 probe (Blender 4.5): import the MHW female body skeleton (armature only, from a mod3 copy) and the
KK FBX into one scene, then dump both skeletons' joints to JSON.
Usage: blender -b --python p2_dump_skeletons.py -- <body.mod3> <char.fbx> <out.json>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json
from pathlib import Path
import bpy
mod3, fbx, out = sys.argv[sys.argv.index('--') + 1:]
m = Path(mod3)
bpy.ops.wm.read_homefile(use_empty=True)
r = bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(m), directory=str(m.parent), files=[{'name': m.name}],
    loadMaterials=False, loadMrl3Data=False, loadPhysics=False, importAllLODs=False, clearScene=True, importArmatureOnly=True)
mhw = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
bpy.ops.import_scene.fbx(filepath=fbx)
kk = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o != mhw)
def dump(o):
    d = {}
    for b in o.data.bones:
        d[b.name] = {'head': [round(v, 4) for v in o.matrix_world @ b.head_local], 'tail': [round(v, 4) for v in o.matrix_world @ b.tail_local],
                     'parent': b.parent.name if b.parent else None, 'props': {k: str(b[k])[:60] for k in b.keys()},
                     'roll_x': [round(v, 3) for v in (o.matrix_world.to_3x3() @ b.matrix_local.to_3x3().col[0])]}
    return d
res = {'import': list(r), 'mhw': {'name': mhw.name, 'matrix_world': [list(map(lambda x: round(x, 4), row)) for row in mhw.matrix_world],
       'props': {k: str(mhw[k])[:80] for k in mhw.keys()}, 'collections': [c.name for c in mhw.users_collection], 'bones': dump(mhw)},
       'kk': {'name': kk.name, 'matrix_world': [list(map(lambda x: round(x, 4), row)) for row in kk.matrix_world], 'bones': dump(kk)}}
json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('DUMP_DONE', len(res['mhw']['bones']), len(res['kk']['bones']))
