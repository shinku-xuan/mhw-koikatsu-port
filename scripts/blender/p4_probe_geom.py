"""Stage 4 helper (Blender 4.5): find which meshes hold the cloth pieces of the example geometry chains in
p4_build_physics.py, so character.json "geom_meshes" can be filled. Run on the p3 blend.
For every mesh, counts the vertices that match each piece's selection rule (same rules as the script):
  coattail   : bound only to chest (2), below the pelvis           -> long coat tails / panels hanging from the chest
  cord       : bound only to forearm/hand (6-8), x > 0.6, below the wrist  -> cords hanging from the left cuff
  apron      : bound only to chest (2), front centre (|x| < 9 cm) below the pelvis
  backribbon : bound only to pelvis (13), back centre (|x| < 3 cm)
and how many of those vertices are ALSO bound to KK chain bones in the source copy (kk_bound): such a piece already
follows a KK chain (e.g. the chest bands) and must not be listed for a geometry chain (p4 would skip those vertices).
A piece may be split over several meshes (KKBP splits atlases at 4096 px): list all of them. Counts on skin/hair/
pantyhose for "backribbon" are usually the body itself, not a ribbon - check against the atlas sheet (p1_list_atlases.py).
Usage: blender -b <p3.blend> --python p4_probe_geom.py -- <character.json>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import kkport_character
CH = kkport_character.load(sys.argv[sys.argv.index('--') + 1])
KKC = CH['raw'].get('kk_chains', {})
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
MH = {int(b.name[7:]): (arm.matrix_world @ b.head_local) for b in arm.data.bones}
meshes = [o for o in arm.users_collection[0].objects if o.type == 'MESH']
src = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.endswith(' (KK groups)')]
# KK chain bone names (prefix match on the patterns' fixed part)
stems = [p.split('{')[0] if not p.startswith('{') else p.split('}', 1)[1].split('{')[0] for k, p in KKC.items() if isinstance(p, str) and not k.startswith('_')]
from mathutils.kdtree import KDTree
pts = [(o.matrix_world @ v.co, {o.vertex_groups[g.group].name for g in v.groups if g.weight > 0.05}) for o in src for v in o.data.vertices]
kd = KDTree(len(pts))
for i, (co, _) in enumerate(pts):
    kd.insert(co, i)
kd.balance()
def kk_bound(co):
    hit = kd.find(co)
    return hit and hit[2] < 1e-5 and any(any(st and st in g for st in stems) for g in pts[hit[1]][1])
res = {}
for o in meshes:
    gn = {g.index: g.name for g in o.vertex_groups}
    c = {k: [0, 0] for k in ('coattail', 'cord', 'apron', 'backribbon')}
    for v in o.data.vertices:
        ids = {int(gn[g.group][7:]) for g in v.groups if g.weight > 0 and gn[g.group].startswith('MhBone_')}
        co = o.matrix_world @ v.co
        hit = []
        if ids and ids <= {2} and co.z < MH[13].z + 0.02: hit.append('coattail')
        if ids and ids <= {6, 7, 8} and co.x > 0.6 and co.z < MH[8].z - 0.06: hit.append('cord')
        if ids and ids <= {2} and co.z < MH[13].z + 0.07 and abs(co.x) < 0.09 and co.y < MH[13].y - 0.06: hit.append('apron')
        if ids == {13} and abs(co.x) < 0.03 and co.y > 0.02: hit.append('backribbon')
        if hit:
            kb = kk_bound(co)
            for h in hit:
                c[h][0] += 1; c[h][1] += int(bool(kb))
    short = o.name.split('__', 1)[-1].split('.')[0].replace(CH['prefix'] + '_', '', 1)
    c = {k: {'verts': n, 'kk_bound': kb} for k, (n, kb) in c.items() if n}
    if c:
        res[short + ' (' + o.name + ')'] = c
print('P4_PROBE', json.dumps(res, ensure_ascii=False, indent=1))
