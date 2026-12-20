"""Read back MhBone_000 from every part of an unzipped package (Blender 4.5 + MHW Model Editor).
After p2_ground_fix.py all five parts must carry the same bone-0 height (the placeholders copy the body skeleton);
for body also prints the lowest foot-weighted vertex and its distance below bone 0 (ok 0.9805-0.9885 m; this readback does
not check texture alpha, so an invisible tip under the shoe would show up here as a lower sole).
Usage: blender -b --python p5_check_root.py -- <unzipped package dir>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, sys, io, json, contextlib
from pathlib import Path

FOOT = {'MhBone_016', 'MhBone_017', 'MhBone_020', 'MhBone_021'}
d = Path(sys.argv[sys.argv.index('--') + 1])
res = {}
PARTS = ('helm', 'body', 'arm', 'wst', 'leg')
# only the five armour parts (f_<part>NNN_0000.mod3 in a package, <part>.mod3 from p5_export_parts); not the slinger
for mod3 in sorted(m for m in d.rglob('*.mod3') if m.stem in PARTS or (m.stem.startswith('f_') and m.stem[2:].rstrip('0123456789_') in PARTS)):
    bpy.ops.wm.read_homefile(use_empty=True)
    with contextlib.redirect_stdout(io.StringIO()):
        bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(mod3), directory=str(mod3.parent), files=[{'name': mod3.name}],
                                         loadMaterials=False, loadMrl3Data=False, loadPhysics=False)
    a = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    z0 = (a.matrix_world @ a.data.bones['MhBone_000'].head_local).z
    sole = None
    for o in (o for o in bpy.data.objects if o.type == 'MESH'):
        gi = {g.index: g.name for g in o.vertex_groups}
        for v in o.data.vertices:
            tot = sum(g.weight for g in v.groups if g.group in gi)
            fw = sum(g.weight for g in v.groups if gi.get(g.group) in FOOT)
            if tot and fw / tot >= 0.5:
                z = (o.matrix_world @ v.co).z
                sole = z if sole is None or z < sole else sole
    res[mod3.name] = {'bone0_z': round(z0, 4), 'lowest_foot_vertex_z_unfiltered': round(sole, 4) if sole is not None else None,
                      'below_bone0_unfiltered': round(z0 - sole, 4) if sole is not None else None}
same = len({v['bone0_z'] for v in res.values()}) == 1
print('P5_ROOT', json.dumps(res, ensure_ascii=False), 'bone0_same_in_all_parts' if same else 'BONE0 DIFFERS BETWEEN PARTS')
