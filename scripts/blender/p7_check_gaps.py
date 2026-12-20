"""Measure how far each island of a face overlay mesh sits above the face surface (signed distance, mm).
Run before/after p7_fix_face_layers.py to check that flat decals were lifted and kept their order.
Usage: blender -b <in.blend> --python p7_check_gaps.py -- <face_suffix> <overlay_suffix> [--sizes 90,182]
Run it BEFORE the fix without --sizes (it prints the vertex counts of the flat islands it found), then AFTER the fix
with --sizes <those counts>: lifted layers are no longer recognisable by distance, but keep their vertex counts."""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, bmesh, sys
import numpy as np
from mathutils.bvhtree import BVHTree
_a = sys.argv[sys.argv.index('--') + 1:]
fs, osuf = _a[0], _a[1]
SIZES = {int(x) for x in _a[_a.index('--sizes') + 1].split(',')} if '--sizes' in _a else None
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
ms = [o for o in arm.users_collection[0].objects if o.type == 'MESH']
face = next(o for o in ms if o.name.endswith(fs)); ov = next(o for o in ms if o.name.endswith(osuf))
def wb(o):
    bm = bmesh.new(); bm.from_mesh(o.data); bm.transform(o.matrix_world); return bm
fb = wb(face); ft = BVHTree.FromBMesh(fb)
bm = wb(ov); bm.verts.ensure_lookup_table()
# islands
seen=set(); isl=[]
for v in bm.verts:
    if v.index in seen: continue
    st=[v]; c=[]; seen.add(v.index)
    while st:
        x=st.pop(); c.append(x.index)
        for e in x.link_edges:
            y=e.other_vert(x)
            if y.index not in seen: seen.add(y.index); st.append(y)
    isl.append(c)
def _sd(i):  # signed distance (m) of overlay vertex i to the face surface
    p = bm.verts[i].co; loc, n, _, _ = ft.find_nearest(p); return (p - loc).dot(n)
# flat decal islands: lying parallel to the face (signed distances spread < 0.8 mm) within 3 mm of it. Works before
# p7_fix_face_layers.py (layers at 0-0.5 mm) and after it (lifted to ~0.5-1.6 mm); eyeballs/iris/lashes spread more.
def _flat(c):
    d = [_sd(i) for i in c]
    return max(d) - min(d) < 0.0008 and -0.0003 <= sorted(d)[len(d) // 2] <= 0.003
flat = [c for c in isl if len(c) in SIZES] if SIZES else [c for c in isl if _flat(c)]
print('flat islands', len(flat), 'sizes', sorted(len(c) for c in flat))
# build BVH per island from its faces
def island_bvh(c):
    cs = set(c); vs = [bm.verts[i].co.copy() for i in c]; idx = {i: k for k, i in enumerate(c)}
    polys = [[idx[v.index] for v in f.verts] for f in bm.faces if f.verts[0].index in cs]
    return BVHTree.FromPolygons(vs, polys)
trees = [island_bvh(c) for c in flat]
gmin = 9
gaps = []
for ai, c in enumerate(flat):
    for i in c:
        p = bm.verts[i].co
        loc, n, _, _ = ft.find_nearest(p)
        for bi, t in enumerate(trees):
            if bi == ai: continue
            for sgn in (1, -1):
                h = t.ray_cast(p, n * sgn, 0.003)
                if h[0] is not None:
                    gmin = min(gmin, (h[0] - p).length); gaps.append(((h[0] - p).length, ai, bi, tuple(round(x,3) for x in p)))
print('GAP min mm between different flat layers along normal:', round(gmin * 1000, 3))

gs = np.array([g[0] for g in gaps]) * 1000
if not len(gs):
    print('GAPS n 0 (no two flat layers overlap along the normal)'); raise SystemExit
print('GAPS n', len(gs), 'n<0.15', int((gs<0.15).sum()), 'n<0.3', int((gs<0.3).sum()), 'pct', np.percentile(gs,[1,5,50]).round(3))
for g in sorted(gaps)[:6]: print('  ', round(g[0]*1000,3), len(flat[g[1]]), len(flat[g[2]]), g[3])
