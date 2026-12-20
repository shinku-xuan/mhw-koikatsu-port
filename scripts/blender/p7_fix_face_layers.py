"""Fix face flicker (z-fighting) of Koikatsu face overlays in MHW.
KKBP keeps KK's flat face decals (eye-area overlay layers, nose line) as separate islands lying 0-0.5 mm above the face;
Koikatsu orders them with RenderQueue/ZTest, MHW only has the depth buffer, so the coplanar ones flicker.
Only FLAT islands (every vertex within [-0.3, 0.7] mm of the face surface) are moved; 3D parts (eyeballs, iris, lashes,
brows) are left alone. Each island moves as a whole along the face normal by BASE + (K - 1) * median(s) (s = signed distance), so a layer
keeps its shape and the layers keep their order with larger gaps (medians 0 / 0.2 / 0.42 mm -> 0.5 / 1.0 / 1.55 mm).
Also reports whether overlay and face vertices use the same bone weights (different weights would separate them in motion).
Usage: blender -b <in.blend> --python p7_fix_face_layers.py -- <out.blend> <report.json> <face_suffix> <overlay_suffix> [...]"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, bmesh, sys, json
import numpy as np
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

BASE, K, FLAT_MIN, FLAT_MAX = 0.0005, 2.5, -0.0003, 0.0007
a = sys.argv[sys.argv.index('--') + 1:]
out_blend, report, face_suf, ovl_sufs = Path(a[0]), Path(a[1]), a[2], a[3:]
if out_blend.exists():
    raise SystemExit(f'refusing to overwrite {out_blend}')
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
meshes = [o for o in arm.users_collection[0].objects if o.type == 'MESH']
face = next(o for o in meshes if o.name.endswith(face_suf))
assert face.data.shape_keys is None
fbm = bmesh.new(); fbm.from_mesh(face.data); fbm.transform(face.matrix_world)
ftree = BVHTree.FromBMesh(fbm)
fkd = KDTree(len(face.data.vertices))
for v in face.data.vertices:
    fkd.insert(face.matrix_world @ v.co, v.index)
fkd.balance()
fgroups = {g.index: g.name for g in face.vertex_groups}


def weights(o, v):
    names = {g.index: g.name for g in o.vertex_groups}
    w = {names[g.group]: g.weight for g in v.groups if g.weight > 1e-4}
    s = sum(w.values()) or 1
    return {k: x / s for k, x in w.items()}


rep = {'face': face.name, 'base_mm': BASE * 1000, 'k': K, 'overlays': {}}
for o in meshes:
    if not any(o.name.endswith(s) for s in ovl_sufs):
        continue
    assert o.data.shape_keys is None, o.name
    me = o.data; mw = o.matrix_world; inv = mw.inverted()
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    seen, islands = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        st, comp = [v], []
        seen.add(v.index)
        while st:
            x = st.pop(); comp.append(x.index)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index); st.append(y)
        islands.append(comp)
    info = []
    moved = 0
    wdiff_max = 0.0
    for comp in islands:
        data = []
        for i in comp:
            p = mw @ me.vertices[i].co
            loc, n, idx, d = ftree.find_nearest(p)
            data.append((i, p, loc, n, (p - loc).dot(n)))
        s = np.array([x[4] for x in data])
        flat = s.min() >= FLAT_MIN and s.max() <= FLAT_MAX
        rec = {'verts': len(comp), 'signed_mm': [round(float(s.min()) * 1000, 3), round(float(np.median(s)) * 1000, 3),
                                                  round(float(s.max()) * 1000, 3)], 'flat': bool(flat)}
        if flat:
            shift = BASE + (K - 1) * float(np.median(s))
            for i, p, loc, n, sd in data:
                me.vertices[i].co = inv @ (p + n * shift)
                # weight check against the nearest face vertex
                _, fi, _ = fkd.find(p)
                wf = weights(face, face.data.vertices[fi]); wo = weights(o, me.vertices[i])
                diff = sum(abs(wf.get(k, 0) - wo.get(k, 0)) for k in set(wf) | set(wo))
                wdiff_max = max(wdiff_max, diff)
            moved += len(comp)
            rec['new_signed_mm'] = [round((float(s.min()) + shift) * 1000, 3), round((float(np.median(s)) + shift) * 1000, 3),
                                    round((float(s.max()) + shift) * 1000, 3)]
        info.append(rec)
    me.update()
    rep['overlays'][o.name] = {'islands': info, 'moved_verts': moved, 'max_weight_diff_vs_face': round(wdiff_max, 4)}
    print('P7_FACE', o.name, 'moved', moved, 'of', len(me.vertices), 'weight diff', round(wdiff_max, 4))
    for r in info:
        print('   ', r)
bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), copy=False)
report.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding='utf-8')
