"""Import a KKBP bundle for FBX export (Export Prep) in background Blender 5.2 and save a .blend.
Usage: blender -b --python import_kkbp_fbxprep.py -- <bundle_dir> <out.blend> <report.json> [atlas_mode] [--sfw] [--body-mask shown|none|every]
atlas_mode defaults to "atlas"; "later" keeps the KK shaders so fixes can be made before kkbp.make_atlas.
sfw_mode is OFF by default and passed explicitly as False; only an explicit --sfw would turn on KKBP's mesh cuts."""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import argparse, sys, json, importlib, traceback
from pathlib import Path
import bpy, addon_utils
parser = argparse.ArgumentParser()
parser.add_argument('bundle', type=Path)
parser.add_argument('out_blend', type=Path)
parser.add_argument('report_path', type=Path)
parser.add_argument('atlas_mode', nargs='?', default='atlas')
parser.add_argument('--sfw', action='store_true', default=False, help='Explicitly enable KKBP SFW mesh cuts (not default; normally leave off)')
parser.add_argument('--body-mask', choices=('shown', 'none', 'every'), default='none',
                    help='Export Prep body mask mode (default: none; shown/every can make the skin transparent in MHW)')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
bundle, out_blend, report_path, atlas_mode = args.bundle, args.out_blend, args.report_path, args.atlas_mode
if out_blend.exists():
    raise RuntimeError(f'Refusing to overwrite {out_blend}')
OPTIONS = {'armature': 'fbx_export', 'export_target': 'vrm', 'export_bones': 'very_simple',
           'export_atlas': atlas_mode, 'export_body_mask': args.body_mask, 'export_atlas_size': '4096',
           'sfw_mode': args.sfw}
bpy.ops.wm.read_homefile(use_empty=True)
module = 'bl_ext.user_default.kkbp'
addon_utils.enable(module, default_set=False)
kkbp = importlib.import_module(module)
report = {'bundle': str(bundle), 'options': OPTIONS}
try:
    r = kkbp.api.import_bundle(str(bundle), OPTIONS)
    report.update(ok=r.ok, failed_step=r.failed_step, error=r.error, warnings=r.warnings, seconds=round(r.seconds, 1),
                  log=str(r.log_path) if r.log_path else None, hooks=[(h.name, h.status) for h in r.hooks])
except Exception:
    report.update(ok=False, error=traceback.format_exc())
objs = bpy.data.objects
report['objects'] = [(o.name, o.type, len(o.data.vertices) if o.type == 'MESH' else None,
                      len(o.data.bones) if o.type == 'ARMATURE' else None) for o in objs]
report['materials'] = sorted(m.name for m in bpy.data.materials if m.users)
report['images'] = sorted((i.name, tuple(i.size)) for i in bpy.data.images if i.users)
out_blend.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), relative_remap=True)
Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
print('FBXPREP_DONE', json.dumps({k: report.get(k) for k in ('ok', 'error', 'failed_step', 'seconds', 'warnings')}, ensure_ascii=False))
