import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, sys, json, numpy as np
from mathutils import Vector
out = sys.argv[sys.argv.index('--') + 1]
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
MW = arm.matrix_world
H = {int(b.name[7:]): np.array(MW @ b.head_local) for b in arm.data.bones}
meshes = [o for o in arm.users_collection[0].objects if o.type == 'MESH']
print('MESHES', [o.name.split('__')[-1] for o in meshes])
def segd(P, a, b):
    ab = b - a; t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1), t
# leg surface: skin + socks + shoes verts whose dominant bone is a leg bone (14-21), per side
LEG = {14, 15, 16, 17, 18, 19, 20, 21}
pts = {b: [] for b in LEG}
for o in meshes:
    nm = o.name.split('__')[-1]
    if not any(k in nm for k in ('skin', 'socks', 'garter', 'shoes')):
        continue
    gn = {g.index: int(g.name[7:]) for g in o.vertex_groups}
    for v in o.data.vertices:
        if v.groups:
            g = max(v.groups, key=lambda g: g.weight); b = gn[g.group]
            if b in LEG:
                pts[b].append(np.array(o.matrix_world @ v.co))
res = {'bones': {k: H[k].round(4).tolist() for k in range(0, 22) if k in H}}
segs = [(14, 15), (15, 16), (16, 17), (18, 19), (19, 20), (20, 21)]
res['leg_radius_cm'] = {}
for a, b in segs:
    P = np.array(pts[a]); d, t = segd(P, H[a], H[b])
    bins = {}
    for q in (0.0, 0.15, 0.3, 0.5, 0.7, 0.85, 1.0):
        m = np.abs(t - q) < 0.08
        if m.sum() > 5:
            bins[q] = [round(float(np.percentile(d[m], 50)) * 100, 1), round(float(np.percentile(d[m], 95)) * 100, 1), round(float(d[m].max()) * 100, 1)]
    res['leg_radius_cm'][f'{a}-{b}'] = bins
# skirt nodes
sk = {}
for c0 in range(350, 406, 7):
    sk[c0] = [H[i] for i in range(c0, c0 + 7)]
res['skirt'] = {}
caps = {'13-14': (13, 14), '13-18': (13, 18), '14-15': (14, 15), '18-19': (18, 19), '15-16': (15, 16), '19-20': (19, 20)}
for c0, P in sk.items():
    P = np.array(P); row = []
    for k, p in enumerate(P):
        ds = {n: round(float(segd(p[None], H[a], H[b])[0][0]) * 100, 1) for n, (a, b) in caps.items()}
        row.append({'k': k, 'z_cm': round(float(p[2]) * 100, 1), 'axis_dist_cm': ds, 'pelvis_cm': round(float(np.linalg.norm(p - H[13])) * 100, 1)})
    res['skirt'][c0] = row
# skirt mesh lowest point
low = min((o.matrix_world @ v.co).z for o in meshes if 'skirt' in o.name for v in o.data.vertices)
res['skirt_mesh_low_z_cm'] = round(low * 100, 1)
json.dump(res, open(out, 'w'), indent=1)
print('BONES z cm', {k: round(H[k][2] * 100, 1) for k in (1, 13, 14, 15, 16, 17)})
print('LEG', json.dumps(res['leg_radius_cm']))
for c0, row in res['skirt'].items():
    print('SK', c0, [(r['k'], r['z_cm'], min(r['axis_dist_cm'].items(), key=lambda kv: kv[1])) for r in row])
print('LOW', res['skirt_mesh_low_z_cm'])
