"""Blender 4.5: import the KK FBX and report weighted-vertex extents for feet, hands and fingers.
Usage: blender -b --python p2_measure_kk_extremities.py -- <char.fbx> <out.json>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, bpy
fbx, out = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx)
want = ['Left ankle', 'Left toe', 'Left wrist', 'Left knee', 'Left leg', 'Left elbow', 'Left arm', 'Hips', 'Head', 'Neck',
        'Thumb0_L', 'Thumb1_L', 'Thumb2_L', 'IndexFinger1_L', 'IndexFinger3_L', 'MiddleFinger1_L', 'MiddleFinger3_L', 'LittleFinger3_L']
res = {}
for o in bpy.data.objects:
    if o.type != 'MESH': continue
    names = {g.index: g.name for g in o.vertex_groups}
    for v in o.data.vertices:
        co = o.matrix_world @ v.co
        for g in v.groups:
            n = names[g.group]
            if g.weight < 0.5 or n not in want: continue
            e = res.setdefault(o.name.split()[0] + ':' + n, [[9, 9, 9], [-9, -9, -9], 0])
            for i in range(3):
                e[0][i] = min(e[0][i], co[i]); e[1][i] = max(e[1][i], co[i])
            e[2] += 1
json.dump({k: [[round(x, 4) for x in v[0]], [round(x, 4) for x in v[1]], v[2]] for k, v in sorted(res.items())}, open(out, 'w'), indent=1)
print('KK_MEASURE_DONE')
