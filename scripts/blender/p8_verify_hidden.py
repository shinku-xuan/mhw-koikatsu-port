"""Compare vanilla vs hidden (reduced) mod3 files: bone positions, materials, mesh/vertex counts, max extent.
Usage: blender -b --python p8_verify_hidden.py -- <vanilla.mod3> <hidden.mod3> [<vanilla2.mod3> <hidden2.mod3> ...]"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, sys, numpy as np
from pathlib import Path
def load(p):
    p = Path(p)
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(p), directory=str(p.parent), files=[{'name': p.name}], loadMaterials=False, loadMrl3Data=False, loadPhysics=False, importAllLODs=True, clearScene=True)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    bones = {b.name: np.array(b.head_local) for b in arm.data.bones}
    ms = [o for o in bpy.data.objects if o.type == 'MESH']
    mats = sorted(set(o.name.split('__')[1] if '__' in o.name else o.name for o in ms))
    ext = max((np.ptp(np.array([o.matrix_world @ v.co for v in o.data.vertices]), 0).max() for o in ms), default=0)
    return bones, mats, len(ms), sum(len(o.data.vertices) for o in ms), ext
a = sys.argv[sys.argv.index('--') + 1:]
for s, d in zip(a[0::2], a[1::2]):
    b0, m0, n0, v0, e0 = load(s); b1, m1, n1, v1, e1 = load(d)
    err = max(np.linalg.norm(b0[k] - b1[k]) for k in b0) if set(b0) == set(b1) else 'BONESET DIFF'
    print('VERIFY', Path(d).name, 'bones', len(b0), len(b1), 'maxerr', err, 'mats_same', m0 == m1, m1, 'meshes(all LOD)', n0, n1, 'verts', v0, v1, 'max_extent_mm', round(e1 * 1000, 4))
