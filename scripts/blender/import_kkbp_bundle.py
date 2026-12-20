"""Import one KKBP Export Bundle in background Blender 5.2 and save a .blend.
Usage: blender -b --python import_kkbp_bundle.py -- <bundle_dir> <out.blend> <report.json>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, importlib, traceback
from pathlib import Path
import bpy, addon_utils

bundle, out_blend, report_path = map(Path, sys.argv[sys.argv.index('--') + 1:])
bpy.ops.wm.read_homefile(use_empty=True)
module = 'bl_ext.user_default.kkbp'
addon_utils.enable(module, default_set=False)
kkbp = importlib.import_module(module)
report = {'bundle': str(bundle)}
try:
    r = kkbp.api.import_bundle(str(bundle))
    report.update(ok=r.ok, character=r.character_name, game=r.game, failed_step=r.failed_step,
                  error=r.error, warnings=r.warnings, seconds=round(r.seconds, 1),
                  log=str(r.log_path) if r.log_path else None,
                  hooks=[(h.name, h.status) for h in r.hooks] if r.hooks else [])
except Exception:
    report.update(ok=False, error=traceback.format_exc())

objs = bpy.data.objects
meshes = [o for o in objs if o.type == 'MESH']
arms = [o for o in objs if o.type == 'ARMATURE']
report['counts'] = {
    'objects': len(objs), 'meshes': len(meshes), 'armatures': len(arms),
    'bones': {a.name: len(a.data.bones) for a in arms},
    'vertices': sum(len(m.data.vertices) for m in meshes),
    'shape_keys': {m.name: len(m.data.shape_keys.key_blocks) for m in meshes if m.data.shape_keys},
    'materials': len(bpy.data.materials), 'images': len(bpy.data.images),
    'missing_images': [i.name for i in bpy.data.images if i.source == 'FILE' and i.filepath and not Path(bpy.path.abspath(i.filepath)).exists()],
}
report['mesh_names'] = sorted(m.name for m in meshes)
out_blend.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), relative_remap=True)
report['blend'] = str(out_blend)
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print('KKBP_IMPORT_DONE ' + json.dumps({k: report[k] for k in ('ok', 'error', 'failed_step', 'seconds')}, ensure_ascii=False))
