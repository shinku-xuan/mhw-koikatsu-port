"""Phase 4 (Blender 4.5 + MHW Model Editor): physics chains + body collision (version A or B).
THIS FILE IS A WORKED EXAMPLE (case A: twin tails, head ribbons, chest band, coat tails, cord, apron, back ribbon).
For every new character rewrite the block marked "CHAIN DEFINITIONS" (KK bone names, ids, which geom_chain parts)
and the matching keys of PARAMS; see references/02_阶段3-4_材质与物理.md.
- Removes any physics bones MhBone_300-449 the template still has, so the skeleton stays <= 255 bones.
- Adds chain bones (world-aligned, the same orientation as every MHW bone) at the KK chain joints mapped into the
  fitted space (kk_chain), or along panels without KK bones (geom_chain: nodes by height, weights by height).
  Example ids: twin tails L 300-308 / R 310-318, head ribbons L 320-325 / R 326-331, front band L 340-349 / R 350-359,
  back coat tails L 360-365 / R 366-371. Left/right positions are exactly symmetric; Mod3_Bone_Symmetry -> mirror bone.
- Moves the chain bones' share of the weights (from the KK weights kept in "KK_fitted_source") off head/chest.
- Writes the CTC (parameter sets taken from chains that work in game in community mods) and a body CCL (full-body
  capsules, radii measured on the character's skin).
Usage: blender -b <p3.blend> --python p4_build_physics.py -- <p2 report.json> <out.blend> <out.ctc> <out.ccl> <report.json> <character.json>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, math
from pathlib import Path
import bpy, numpy as np
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree

a = sys.argv[sys.argv.index('--') + 1:]
p2rep, out_blend, out_ctc, out_ccl, out_rep, char_json = a
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import kkport_character
CH_CFG = kkport_character.load(char_json)
P_ = CH_CFG['prefix']
for p in (out_blend,):
    if Path(p).exists() and not __import__('os').environ.get('P4_OVERWRITE'):
        raise RuntimeError(f'Refusing to overwrite {p}')
P2 = json.load(open(p2rep, encoding='utf-8'))
S, KK_FLOOR, MHW_FLOOR = P2['S'], P2['kk_floor'], P2['mhw_floor']
fctc = next(m for n, m in sys.modules.items() if n.endswith('modules.ctc.file_ctc'))
fccl = next(m for n, m in sys.modules.items() if n.endswith('modules.ccl.file_ccl'))

arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
kk = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o not in (arm,) and not o.name.startswith('f_body'))
MODE = 'B' if 'KK proportions' in arm.name else 'A'
src_meshes = [o for o in bpy.data.collections['KK_fitted_source (KK weights, for physics)'].objects if o.type == 'MESH']
meshes = [o for o in arm.users_collection[0].objects if o.type == 'MESH']
MW = arm.matrix_world
MH = {int(b.name[7:]): (MW @ b.head_local).copy() for b in arm.data.bones}
KH = {b.name: (kk.matrix_world @ b.head_local).copy() for b in kk.data.bones}
KT = {b.name: (kk.matrix_world @ b.tail_local).copy() for b in kk.data.bones}
R_REF = arm.data.bones['MhBone_004'].matrix_local.to_3x3().copy()   # every MHW bone (incl. physics) uses this orientation
rep = {'mode': MODE}

# ---------------- KK -> fitted space ----------------
def rot_between(u, v):
    return u.normalized().rotation_difference(v.normalized()).to_matrix().to_4x4()
if MODE == 'B':
    U = Matrix.Translation((0, 0, MHW_FLOOR)) @ Matrix.Scale(S, 4) @ Matrix.Translation((0, 0, -KK_FLOOR))
    FMAP = {'Head': U, 'Upper Chest': U}
    def to_fit(name, x, top=None):
        return U @ x
else:
    # same maps as p2_fit_to_mhw.py: Head is rigid (uniform S), Upper Chest is a stretch map; followers are rigid
    P_uc = Vector(P2['P_upper_chest'])
    R_uc = rot_between(KH['Neck'] - KH['Upper Chest'], MH[3] - P_uc)
    u = (KH['Neck'] - KH['Upper Chest']).normalized()
    sy = (MH[3] - P_uc).length / (KH['Neck'] - KH['Upper Chest']).length
    Sm = Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            Sm[i][j] = S * (1.0 if i == j else 0.0) + (sy - S) * u[i] * u[j]
    D_uc = Matrix.Translation(P_uc) @ R_uc @ Sm @ Matrix.Translation(-KH['Upper Chest'])
    D_head = Matrix.Translation(MH[4]) @ Matrix.Scale(S, 4) @ Matrix.Translation(-KH['Head'])
    def to_fit(anc, x, top):
        if anc == 'Head':
            return D_head @ x
        h = KH[top]
        return (Matrix.Translation(D_uc @ h) @ R_uc @ Matrix.Scale(S, 4) @ Matrix.Translation(-h)) @ x

# ================= CHAIN DEFINITIONS (example: case A - rewrite for every character) =================
# KK bone-name patterns come from character.json "kk_chains", e.g. {"twintail": "{sx}_<name>_B_01.{{:03d}}"}
# ({sx} = L/R, {suf} = '' for L / '_2' for R, {{:03d}} = joint number 001...). List names with p4_inspect_kk_chains.py.
KKC = CH_CFG['raw'].get('kk_chains', {})
def kk_chain(fmt, n, anc, top):
    names = [fmt.format(i) for i in range(1, n + 1)]
    pts = [to_fit(anc, KH[nm], top) for nm in names]
    tail = to_fit(anc, KT[names[-1]], top)
    return names, pts, tail
CH = []   # dicts: key, side, ids, kk (names or None), pts (incl end), parent, params
for side, sx in (('L', 'L'), ('R', 'R')):
    o = 0 if side == 'L' else 10
    nm, pts, tail = kk_chain(KKC['twintail'].format(sx=sx), 8, 'Head', 'cf_J_FaceRoot')
    CH.append(dict(key='twintail', side=side, ids=list(range(300 + o, 309 + o)), kk=nm, pts=pts, tail=tail, parent=4))
    nm, pts, tail = kk_chain(KKC['ribbon'].format(sx=sx), 5, 'Head', 'cf_J_FaceRoot')
    CH.append(dict(key='ribbon', side=side, ids=list(range(320 + (0 if side == 'L' else 6), 326 + (0 if side == 'L' else 6))),
                   kk=nm, pts=pts, tail=tail, parent=4))
    suf = '' if side == 'L' else '_2'
    nm, pts, tail = kk_chain(KKC['band'].format(sx=sx, suf=suf), 9, 'Upper Chest', f'cf_j_bust01_{sx}')
    CH.append(dict(key='band', side=side, ids=list(range(340 + o, 350 + o)), kk=nm, pts=pts, tail=tail, parent=2))

# KK group -> vertices (fitted source) for end extension and sanity checks
src_co, src_w = [], []
for o in src_meshes:
    gn = {g.index: g.name for g in o.vertex_groups}
    for v in o.data.vertices:
        src_co.append((o.matrix_world @ v.co).copy())
        src_w.append({gn[g.group]: g.weight for g in v.groups if g.weight > 1e-5})
def group_verts(name, wmin=0.5):
    return [src_co[i] for i, w in enumerate(src_w) if w.get(name, 0) >= wmin]
def seg_dist(p, a_, b_):
    ab = b_ - a_; t = max(0.0, min(1.0, (p - a_).dot(ab) / ab.length_squared)); return (p - (a_ + ab * t)).length

for c in CH:
    # end node: tip of the last segment = centroid of the 15% of its vertices farthest from its head
    # (KK bone tails point anywhere, and twin tail tips curl back, so the tail direction is not usable)
    last, pts = c['kk'][-1], c['pts']
    vs = sorted(group_verts(last), key=lambda v: (v - pts[-1]).length)
    far = vs[int(len(vs) * 0.85):] or vs
    tip = sum(far, Vector()) / len(far)
    if (tip - pts[-1]).length < 0.03:
        tip = pts[-1] + (pts[-1] - pts[-2]).normalized() * 0.03
    c['pts'] = pts + [tip]
    # sanity: mean distance of each KK group's vertices to its mapped segment
    c['fit_err_cm'] = [round(100 * float(np.mean([seg_dist(v, c['pts'][k], c['pts'][k + 1]) for v in group_verts(nm)] or [0])), 1)
                       for k, nm in enumerate(c['kk'])]

# chains built from geometry (pieces bound only to one torso bone, no KK bones): nodes at evenly spaced heights
# from root_z down to just below the piece, centred on the piece; weights later by height (tent functions)
def geom_meshes(shorts):
    """mesh objects whose material short name is in shorts (one cloth piece is often split over several atlases,
    and alias atlases give two meshes with the same material: all of them must get the chain weights)."""
    shorts = [shorts] if isinstance(shorts, str) else list(shorts)
    objs = [o for o in meshes if any(o.name.split('.')[0].endswith(f'__{P_}_{s}') for s in shorts)]
    assert objs, f'no mesh for {shorts}'
    return objs
def geom_chain(key, shorts, only_bone, root_z, n, ids_by_side, parent, split_x=True, keep=lambda co: True, center_x=None):
    center_x = split_x if center_x is None else center_x
    sides = {'L': [], 'R': []} if split_x else {'C': []}
    allowed = only_bone if isinstance(only_bone, set) else {only_bone}
    for obj in geom_meshes(shorts):
        gname = {g.index: g.name for g in obj.vertex_groups}
        for v in obj.data.vertices:
            ids_v = {int(gname[g.group][7:]) for g in v.groups if g.weight > 0}
            if ids_v and ids_v <= allowed:
                co = obj.matrix_world @ v.co
                if co.z < root_z + 0.02 and keep(co):
                    sides[('L' if co.x > 0 else 'R') if split_x else 'C'].append(((obj, v.index), co.copy()))
    zmin = min(co.z for s_ in sides.values() for _, co in s_)
    levels = [root_z + (zmin - 0.015 - root_z) * k / (n - 1) for k in range(n)]
    for side, vl in sides.items():
        vs = [co for _, co in vl]
        pts = []
        for z in levels:
            band = [co for co in vs if abs(co.z - z) < 0.06] or sorted(vs, key=lambda co: abs(co.z - z))[:20]
            xs = [co.x for co in band]
            pts.append(Vector(((min(xs) + max(xs)) / 2 if center_x else 0.0, sum(co.y for co in band) / len(band), z)))
        CH.append(dict(key=key, side=side, ids=ids_by_side[side], kk=None, pts=pts, zlev=list(levels), parent=parent,
                       geom_verts=[i for i, _ in vl]))
# which meshes (material short names from character.json) hold each piece: character.json "geom_meshes"
GM = {'coattail': ['hair_b'], 'cord': ['cloth_alpha'], 'apron': ['cloth_d'], 'backribbon': ['cloth_alpha']}
GM.update({k: v for k, v in CH_CFG['raw'].get('geom_meshes', {}).items() if not k.startswith('_')})
geom_chain('coattail', GM['coattail'], 2, MH[13].z, 6, {'L': list(range(360, 366)), 'R': list(range(366, 372))}, 2)
# sleeve cords: hang ~50 cm below the cuffs in the T-pose, bound to forearm/hand -> would stick out when the arm is down
for sd, sg, ids, fa in (('L', 1, list(range(382, 387)), 7), ('R', -1, list(range(387, 392)), 11)):
    geom_chain('cord', GM['cord'], {fa - 1, fa, fa + 1}, MH[fa + 1].z - 0.06, 5, {'C': ids}, fa, split_x=False,
               keep=lambda co, sg=sg: sg * co.x > 0.6, center_x=True)
    CH[-1]['side'] = sd
geom_chain('apron', GM['apron'], 2, MH[13].z + 0.05, 4, {'C': list(range(372, 376))}, 2, split_x=False,
           keep=lambda co: abs(co.x) < 0.09 and co.y < MH[13].y - 0.06)
_top = max((_cl.matrix_world @ v.co).z for _cl in geom_meshes(GM['backribbon']) for v in _cl.data.vertices
           if [_cl.vertex_groups[g.group].name for g in v.groups if g.weight > 0] == ['MhBone_013'] and (_cl.matrix_world @ v.co).y > 0.02 and abs((_cl.matrix_world @ v.co).x) < 0.03)
geom_chain('backribbon', GM['backribbon'], 13, _top - 0.02, 6, {'C': list(range(376, 382))}, 13, split_x=False,
           keep=lambda co: abs(co.x) < 0.03 and co.y > 0.02)

# exact symmetry
for key in {c['key'] for c in CH if c['side'] == 'L'}:
    L = next(c for c in CH if c['key'] == key and c['side'] == 'L'); R = next(c for c in CH if c['key'] == key and c['side'] == 'R')
    asym = max((p - Vector((-q.x, q.y, q.z))).length for p, q in zip(L['pts'], R['pts']))
    for k, (p, q) in enumerate(zip(L['pts'], R['pts'])):
        m = Vector(((p.x - q.x) / 2, (p.y + q.y) / 2, (p.z + q.z) / 2))
        L['pts'][k] = m; R['pts'][k] = Vector((-m.x, m.y, m.z))
    L['asym_before_cm'] = R['asym_before_cm'] = round(asym * 100, 2)

# version A only: the chest stretch map tilted everything hanging from the chest forward by the chest rotation R_uc
# (front band ~29 cm in front of the ankles, coat tails pressed toward the legs). Undo R_uc for the hanging chains,
# rotating about each chain's root; vertices follow by their chain-weight share (applied after the weights below).
UNTILT = {}
if MODE == 'A':
    FIX = R_uc.to_3x3().inverted()
    rep['untilt_deg'] = round(math.degrees(R_uc.to_quaternion().angle), 2)
    for c in CH:
        if c['key'] in ('band', 'coattail', 'apron'):
            piv = c['pts'][0].copy()
            c['pts'] = [piv + FIX @ (p - piv) for p in c['pts']]
            UNTILT[c['key'] + c['side']] = (piv, FIX, set(c['ids']))

# ---------------- skeleton edit ----------------
old_phys = [b.name for b in arm.data.bones if 300 <= int(b.name[7:]) <= 449]
used = {o.vertex_groups[g.group].name for o in meshes for v in o.data.vertices for g in v.groups if g.weight > 0}
assert not (used & set(old_phys)), 'a mesh uses a template physics bone'
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb = arm.data.edit_bones
for n in old_phys:
    eb.remove(eb[n])
inv = MW.inverted()
for c in CH:
    prev = eb[f"MhBone_{c['parent']:03d}"]
    for k, (bid, p) in enumerate(zip(c['ids'], c['pts'])):
        b = eb.new(f'MhBone_{bid:03d}')
        L_ = (c['pts'][k + 1] - p).length if k + 1 < len(c['pts']) else 0.02
        b.matrix = Matrix.Translation(inv @ p) @ R_REF.to_4x4()
        b.length = max(L_, 0.005)
        b.parent = prev; b.use_connect = False
        prev = b
bpy.ops.object.mode_set(mode='OBJECT')
for c in CH:
    mirror = next((x for x in CH if x['key'] == c['key'] and x['side'] != c['side']), c)
    for bid, mid in zip(c['ids'], mirror['ids']):
        b = arm.data.bones[f'MhBone_{bid:03d}']
        b['Mod3_Bone_Unkn'] = 0.0
        b['Mod3_Bone_Symmetry'] = f'MhBone_{mid:03d}'
rot_err = max(max(abs(arm.data.bones[f'MhBone_{i:03d}'].matrix_local.to_3x3()[r][q] - R_REF[r][q]) for r in range(3) for q in range(3))
              for c in CH for i in c['ids'])
rep['skeleton'] = {'removed_template_physics': len(old_phys), 'added': sum(len(c['ids']) for c in CH), 'total_bones': len(arm.data.bones),
                   'new_bone_rotation_err': rot_err}

# ---------------- weights ----------------
KK2NEW = {}
for c in CH:
    if c['kk']:
        for nm, bid in zip(c['kk'], c['ids']):
            KK2NEW[nm] = (bid, c['parent'])
kd = KDTree(len(src_co))
for i, co in enumerate(src_co):
    kd.insert(co, i)
kd.balance()
def set_weights(o, v, wd):
    wd = {k: w for k, w in wd.items() if w > 1e-4}
    top = sorted(wd.items(), key=lambda kv: -kv[1])[:4]
    s = sum(w for _, w in top)
    for gi in [g.group for g in v.groups]:
        o.vertex_groups[gi].remove([v.index])
    for bid, w in top:
        name = f'MhBone_{bid:03d}'
        vg = o.vertex_groups.get(name) or o.vertex_groups.new(name=name)
        vg.add([v.index], w / s, 'REPLACE')
wrep = {}
KK_DONE = set()   # (object name, vertex index) weighted from KK chain bones: geometry chains must not overwrite them
for o in meshes:
    gn = {g.index: int(g.name[7:]) for g in o.vertex_groups}
    changed = miss = 0
    for v in o.data.vertices:
        cur = {gn[g.group]: g.weight for g in v.groups if g.weight > 0}
        if not (cur.keys() & {2, 4}):
            continue
        co = o.matrix_world @ v.co
        hits = kd.find_range(co, 1e-5)
        if not hits:
            miss += 1; continue
        kw = max((src_w[i] for _, i, _ in hits), key=lambda w: sum(x for k, x in w.items() if k in KK2NEW))
        tot = sum(kw.values())
        moved = {KK2NEW[k][0]: (w / tot, KK2NEW[k][1]) for k, w in kw.items() if k in KK2NEW}
        if not moved:
            continue
        new = dict(cur)
        for bid, (share, par) in moved.items():
            take = min(share, new.get(par, 0.0))
            new[par] = new.get(par, 0.0) - take
            new[bid] = new.get(bid, 0.0) + take
        set_weights(o, v, new); changed += 1; KK_DONE.add((o.name, v.index))
    wrep[o.name] = {'kk_chain_weighted': changed, 'no_source_match': miss}
# geometry chains: weights by height between node levels (tent functions centred on segment middles)
for c in [c for c in CH if c['kk'] is None]:
    zs = c['zlev']            # levels before the version-A untilt (vertices are untilted afterwards)
    nb = len(zs) - 1
    skipped = [(o, vi) for o, vi in c['geom_verts'] if (o.name, vi) in KK_DONE]
    if skipped:   # this piece already follows KK chain bones: keep those weights (see report "geom_skipped_kk")
        wrep.setdefault('geom_skipped_kk', {})[f'{c["key"]} {c["side"]}'] = len(skipped)
        c['geom_verts'] = [t for t in c['geom_verts'] if (t[0].name, t[1]) not in KK_DONE]
    for panel_obj, vi in c['geom_verts']:
        v = panel_obj.data.vertices[vi]
        z = (panel_obj.matrix_world @ v.co).z
        uu = next((k + (zs[k] - z) / (zs[k] - zs[k + 1]) for k in range(nb) if zs[k + 1] <= z <= zs[k]), 0.0 if z > zs[0] else nb)
        cen = [k + 0.5 for k in range(nb)]
        if uu <= cen[0]:
            wd = {c['ids'][0]: 1.0}
        elif uu >= cen[-1]:
            wd = {c['ids'][nb - 1]: 1.0}
        else:
            k = int(uu - 0.5); t = uu - cen[k]
            wd = {c['ids'][k]: 1 - t, c['ids'][k + 1]: t}
        set_weights(panel_obj, v, wd)
    for po in {o for o, _ in c['geom_verts']}:
        wrep[po.name + f' {c["key"]} {c["side"]}'] = sum(1 for o, _ in c['geom_verts'] if o == po)
rep['weights'] = wrep
if UNTILT:
    moved_v = 0
    for o in meshes:
        gid = {g.index: int(g.name[7:]) for g in o.vertex_groups}
        Minv = o.matrix_world.inverted()
        for v in o.data.vertices:
            wv = {gid[g.group]: g.weight for g in v.groups if g.weight > 0}
            co = o.matrix_world @ v.co
            new = co.copy()
            for piv, FIX, ids in UNTILT.values():
                w = sum(x for b, x in wv.items() if b in ids)
                if w > 0:
                    new += w * ((piv + FIX @ (co - piv)) - co)
            if new != co:
                v.co = Minv @ new; moved_v += 1
    rep['untilt_vertices'] = moved_v
per_bone = {}
for o in meshes:
    for g in o.vertex_groups:
        bid = int(g.name[7:])
        if bid >= 300:
            n = sum(1 for v in o.data.vertices for x in v.groups if x.group == g.index and x.weight > 0)
            per_bone[bid] = per_bone.get(bid, 0) + n
rep['verts_per_chain_bone'] = {k: per_bone[k] for k in sorted(per_bone)}

# ---------------- CTC ----------------
def orient(v1):
    v0 = Vector((1, 0, 0)); v1 = v1.normalized()
    if v1.length < 1e-9 or (v0 - v1).length < 1e-9:
        return Matrix.Identity(3)
    v = v0.cross(v1); cc = v0.dot(v1)
    if abs(cc + 1) < 1e-9:
        return Matrix([[-1, 0, 0], [0, -1, 0], [0, 0, 1]])
    vx = Matrix([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return Matrix.Identity(3) + vx + (1 / (1 + cc)) * vx @ vx
PARAMS = {  # taken from chains that work in game
    'twintail': dict(src='community twin-tail chains', colF=4, chF=39, g=0.0, damp=0.1, trans=0.6, spring=0.02, wind=0.01),
    'ribbon':   dict(src='community ribbon chains', colF=4, chF=39, g=-100.0, damp=0.3, trans=0.5, spring=0.05, wind=0.2),
    'band':     dict(src='community cloth chains', colF=4, chF=39, g=-600.0, damp=0.4, trans=0.3, spring=0.05, wind=0.2),
    'coattail': dict(src='community cloth chains', colF=4, chF=39, g=-600.0, damp=0.4, trans=0.3, spring=0.05, wind=0.2),
    'cord':     dict(src='community cloth chains', colF=4, chF=39, g=-600.0, damp=0.4, trans=0.3, spring=0.05, wind=0.2),
    'apron':    dict(src='community short cloth chains', colF=4, chF=39, g=-600.0, damp=0.4, trans=0.3, spring=0.1, wind=0.2),
    'backribbon': dict(src='community cloth chains', colF=4, chF=39, g=-600.0, damp=0.4, trans=0.3, spring=0.05, wind=0.2)}
ctc = fctc.CTCFile()
hdr = ctc.Header
hdr.Unkn1, hdr.Unkn2 = 0, 1000
for c in CH:
    p = PARAMS[c['key']]
    ch = fctc.Chain()
    ch.NodeCount = len(c['ids'])
    ch.CollisionAttrFlag.asInt32 = p['colF']; ch.ChainAttrFlag.asInt32 = p['chF']
    ch.Gravity = [0.0, p['g'], 0.0]
    ch.Damping, ch.TransForceCoef, ch.SpringCoef, ch.WindRate = p['damp'], p['trans'], p['spring'], p['wind']
    ch.LimitForce, ch.FrictionCoef, ch.ReflectCoef, ch.WindLimit = 100.0, 0.0, 0.1, -1
    ctc.ChainList.append(ch)
    for k, bid in enumerate(c['ids']):
        nd = fctc.Node()
        nd.IsParent = 1 if k == 0 else 0
        nd.BoneFunctionID = bid
        nd.BoneColRadius, nd.AngleLimitRadius, nd.WidthRate, nd.Mass, nd.ElasticCoef = 3.0, math.pi / 4, 1.0, 1.0, 1.0
        if k + 1 < len(c['pts']):
            dw = c['pts'][k + 1] - c['pts'][k]
            M = orient(Vector((dw.x, dw.z, -dw.y)))
        else:
            M = Matrix.Identity(3)
        M4 = M.to_4x4().transposed()
        nd.NodeMatrix.matrix = [[round(M4[r][q], 6) for q in range(4)] for r in range(4)]
        ctc.NodeList.append(nd)
hdr.ChainCount, hdr.NodeCount = len(ctc.ChainList), len(ctc.NodeList)
fctc.writeCTCFile(ctc, out_ctc)
rep['ctc'] = {'chains': hdr.ChainCount, 'nodes': hdr.NodeCount,
              'chain_list': [{'key': c['key'], 'side': c['side'], 'bones': f"{c['ids'][0]}-{c['ids'][-1]}", 'params': PARAMS[c['key']],
                              'asym_before_cm': c.get('asym_before_cm'), 'fit_err_cm': c.get('fit_err_cm'),
                              'pts': [[round(x, 4) for x in p] for p in c['pts']]} for c in CH]}

# ---------------- CCL ----------------
skin = [o for o in meshes if o.name.endswith(('__' + CH_CFG['skin'], '__' + CH_CFG['panst']))]
dom = {}
for o in skin:
    gn = {g.index: int(g.name[7:]) for g in o.vertex_groups}
    for v in o.data.vertices:
        if v.groups:
            g = max(v.groups, key=lambda g: g.weight)
            dom.setdefault(gn[g.group], []).append((o.matrix_world @ v.co).copy())
CAPS = [(1, 2), (2, 3), (5, 6), (6, 7), (7, 8), (9, 10), (10, 11), (11, 12), (13, 14), (13, 18), (14, 15), (15, 16), (16, 17), (18, 19), (19, 20), (20, 21)]
cols = []
def pct(xs, q):
    return float(np.percentile(xs, q)) if xs else 0.0
pel = dom.get(13, [])
cols.append(dict(s=13, e=13, shape=0, sp=Vector(), ep=Vector(), r=pct([(v - MH[13]).length for v in pel], 60)))
for s_, e_ in CAPS:
    vs = dom.get(s_, []) if s_ != 13 else dom.get(e_, [])
    seg_a, seg_b = MH[s_], MH[e_]
    if s_ == 13:   # pelvis -> hip: use the upper-thigh vertices near the hip joint
        vs = [v for v in vs if (v - seg_b).length < 0.12]
    r = pct([seg_dist(v, seg_a, seg_b) for v in vs], 80)
    cols.append(dict(s=s_, e=e_, shape=1, sp=Vector(), ep=Vector(), r=r))
face = [o for o in meshes if o.name.endswith('__' + CH_CFG['face'])][0]
fv = [face.matrix_world @ v.co for v in face.data.vertices]
fc = sum(fv, Vector()) / len(fv)
hc = Vector((0.0, fc.y + 0.01, fc.z + 0.02))
hr = pct([(v - fc).length for v in fv], 85)
cols.append(dict(s=4, e=4, shape=0, sp=hc - MH[4], ep=Vector(), r=hr))
# keep colliders out of the chains' rest pose (a node already inside a collider makes the chain jitter)
NODE_R = 0.03
def col_dist(cdef, p):
    a_ = MH[cdef['s']] + cdef['sp']
    if cdef['shape'] == 0:
        return (p - a_).length
    return seg_dist(p, a_, MH[cdef['e']] + cdef['ep'])
for cdef in cols:
    cdef['r_measured'] = cdef['r']
    worst = min(col_dist(cdef, p) for c in CH for p in c['pts'][1:])
    if worst < cdef['r'] + NODE_R:
        cdef['r'] = max(worst - NODE_R - 0.005, 0.5 * cdef['r_measured'])
    cdef['closest_node_gap_cm'] = round(100 * (worst - cdef['r'] - NODE_R), 1)
ccl = fccl.CCLFile()
Rinv = R_REF.inverted()
for cdef in cols:
    cc = fccl.Collision()
    cc.StartID, cc.EndID, cc.ColShape = cdef['s'], cdef['e'], cdef['shape']
    cc.StartPos = [round(x * 100, 3) for x in (Rinv @ (MW.to_3x3().inverted() @ cdef['sp']))]
    cc.EndPos = [round(x * 100, 3) for x in (Rinv @ (MW.to_3x3().inverted() @ cdef['ep']))]
    cc.ColRadius = round(cdef['r'] * 100, 2)
    ccl.CollisionList.append(cc)
ccl.Header.ColCount = len(ccl.CollisionList)
ccl.Header.ColTotalOffset = 64 * len(ccl.CollisionList)
with open(out_ccl, 'wb') as f:
    ccl.write(f)
rep['ccl'] = [{'bones': f"{c['s']}-{c['e']}", 'shape': 'sphere' if c['shape'] == 0 else 'capsule', 'r_cm': round(c['r'] * 100, 2),
               'r_measured_cm': round(c['r_measured'] * 100, 2), 'closest_chain_node_gap_cm': c['closest_node_gap_cm']} for c in cols]

bpy.ops.wm.save_as_mainfile(filepath=out_blend)
json.dump(rep, open(out_rep, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('P4_DONE', json.dumps({'skeleton': rep['skeleton'], 'weights': rep['weights']}, ensure_ascii=False))
