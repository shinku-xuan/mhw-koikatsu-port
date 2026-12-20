"""Phase 5 check (Blender 4.5): unzip a box package into Temp and re-import every part (mod3 + mrl3 data + ctc + ccl)
with the MHW Model Editor addon; also check that every texture path in each mrl3
exists under the package's nativePC.
Usage: blender -b --python p5_verify_package.py -- <package.zip> <unzip_dir>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, io, contextlib, zipfile, re
from pathlib import Path
import bpy
a = sys.argv[sys.argv.index('--') + 1:]
zp, dst = Path(a[0]), Path(a[1])
if dst.exists():
    raise SystemExit(f'unzip dir exists: {dst}')
zipfile.ZipFile(zp).extractall(dst)
native = dst / 'files' / 'nativePC'
res = {'zip': str(zp)}
for mod3 in sorted(native.glob('pl/f_equip/*/*/mod/*.mod3')):
    part = mod3.parent.parent.name
    bpy.ops.wm.read_homefile(use_empty=True)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(mod3), directory=str(mod3.parent), files=[{'name': mod3.name}],
                                             loadMaterials=False, loadMrl3Data=True, loadPhysics=True)
    log = buf.getvalue()
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    mesh_mats = sorted({o.name.split('__', 1)[1].split('.')[0] for o in bpy.data.objects if o.type == 'MESH'})
    raw = mod3.with_suffix('.mrl3').read_bytes()
    tex = sorted({m.decode('ascii', 'replace') for m in re.findall(rb'pl\\[A-Za-z0-9_\\]+', raw)})
    missing_tex = [t for t in tex if not (native / (t.replace('\\', '/') + '.tex')).exists()]
    res[part] = {'import': list(r), 'bones': len(arm.data.bones), 'meshes': len(mesh_mats and [o for o in bpy.data.objects if o.type == 'MESH']),
                 'verts': sum(len(o.data.vertices) for o in bpy.data.objects if o.type == 'MESH'), 'mesh_materials': mesh_mats,
                 'ctc_chains': sum(o.get('~TYPE') == 'MHW_CTC_CHAIN' for o in bpy.data.objects),
                 'ctc_nodes': sum(o.get('~TYPE') == 'MHW_CTC_NODE' for o in bpy.data.objects),
                 'ccl_objects': sum(o.get('~TYPE', '').startswith('MHW_CCL') for o in bpy.data.objects),
                 'mrl3_textures': len(tex), 'missing_textures': missing_tex,
                 'warn': [l for l in log.splitlines() if any(k in l for k in ('Mismatch', 'Warning', '警告', 'rror', 'not found', 'Missing'))][:10]}
print('P5_VERIFY', json.dumps(res, ensure_ascii=False))
