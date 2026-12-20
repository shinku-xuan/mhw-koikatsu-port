"""Blender 4.5: measure MHW feet/hands from mod3 copies: per-bone weighted vertex extents and finger joints.
Usage: blender -b --python p2_measure_mhw_extremities.py -- <out.json> <mod3> [<mod3> ...]"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json
from pathlib import Path
import bpy
args = sys.argv[sys.argv.index('--') + 1:]
out, files = args[0], args[1:]
BONES = [int(x) for x in __import__("os").environ.get("MHW_BONES", "8,12,16,17,20,21,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46").split(",")]
res = {}
for f in files:
    m = Path(f)
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(m), directory=str(m.parent), files=[{'name': m.name}],
        loadMaterials=False, loadMrl3Data=False, loadPhysics=False, importAllLODs=False, clearScene=True)
    arm = next((o for o in bpy.data.objects if o.type == 'ARMATURE'), None)
    ext = {}
    allz = []
    for o in bpy.data.objects:
        if o.type != 'MESH': continue
        names = {g.index: g.name for g in o.vertex_groups}
        for v in o.data.vertices:
            co = o.matrix_world @ v.co
            allz.append(co.z)
            for g in v.groups:
                if g.weight < 0.5: continue
                n = names[g.group]
                try: bid = int(n[7:])
                except ValueError: continue
                if bid in BONES:
                    e = ext.setdefault(bid, [[9, 9, 9], [-9, -9, -9], 0])
                    for i in range(3):
                        e[0][i] = min(e[0][i], co[i]); e[1][i] = max(e[1][i], co[i])
                    e[2] += 1
    joints = {}
    if arm:
        for b in arm.data.bones:
            try: bid = int(b.name[7:])
            except ValueError: continue
            if bid in BONES:
                joints[bid] = {'head': [round(x, 4) for x in arm.matrix_world @ b.head_local], 'parent': b.parent.name if b.parent else None}
    res[m.name] = {'min_z': round(min(allz), 4) if allz else None,
                   'extents': {k: [[round(x, 4) for x in v[0]], [round(x, 4) for x in v[1]], v[2]] for k, v in sorted(ext.items())},
                   'joints': dict(sorted(joints.items()))}
json.dump(res, open(out, 'w', encoding='utf-8'), indent=1)
print('MEASURE_DONE')
