"""Trial mod3 export (validation only, Temp): export the armature's collection of a p3 blend, then re-import it into
a clean scene and report meshes / materials / vertex counts / bones.
Usage: blender -b <p3.blend> --python p3_trial_mod3_export.py -- <out.mod3>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json
from pathlib import Path
import bpy
out = Path(sys.argv[sys.argv.index('--') + 1])
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
col = arm.users_collection[0]
colname = col.name
src = {o.name: len(o.data.vertices) for o in col.objects if o.type == 'MESH'}
bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
r = bpy.ops.mhw_mod3.export_mhw_mod3('EXEC_DEFAULT', filepath=str(out), useBlenderMaterialName=False)
bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(out), directory=str(out.parent), files=[{'name': out.name}])
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
print('TRIAL', json.dumps({'collection': colname, 'export': list(r), 'src_verts': src, 'size': out.stat().st_size,
      'reimport': sorted((o.name, len(o.data.vertices), len(o.vertex_groups)) for o in meshes),
      'bones': len(arms[0].data.bones) if arms else 0}, ensure_ascii=False))
