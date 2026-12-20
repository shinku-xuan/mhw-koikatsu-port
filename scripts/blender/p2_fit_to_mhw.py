"""Phase 2 (Blender 4.5): fit the KK character mesh onto the MHW female skeleton without touching MHW bones.

Method: every KK bone gets an affine map D (rest -> fitted). Vertices are moved by linear blend of their own KK
weights, so joints blend smoothly. Body bones map onto MHW joints:
  * limb/spine bones: head goes to the MHW joint, bone points at the next MHW joint, stretched only along its
    length (girth uses the global scale S);
  * Hips, Head, clavicles, feet: rigid, uniform S (hands: uniform S_hand so the palm matches MHW);
  * every other bone (hair, skirt, accessories, chest ribbons...) follows its nearest body-bone ancestor rigidly.
Soles go onto the MHW floor. Then the KK weights are merged into MhBone_xxx groups (non-body bones -> ancestor's
MHW bone), limited to 4 and normalised, and the meshes are bound to the unmodified MHW armature.
A copy of the fitted meshes with the original KK vertex groups is kept (hidden) for the physics phase.

MODE "keep" (version B) instead keeps the KK proportions: the meshes are only scaled by S onto the MHW floor, and the
MHW armature's bone HEADS are moved to the matching KK joints (orientation/roll kept, so only the offsets differ),
like the custom skeletons of many community character mods. Bones without a KK counterpart (twist/helper/skirt/physics) are placed by the
inverse of the fit map of their nearest mapped ancestor. Left/right pairs are made exactly symmetric.

Template: any female body mod3 that has the full core skeleton, e.g. assets/empty_model/.../f_body067_0000.mod3
(vanilla skeleton). Only "keep" (version B, recommended) is checked with the vanilla template. "fit" (version A)
keeps the template joints, so the template's ankle must sit ~0.136 m above the floor level -0.9865 (true for the
skeletons of many community body mods, NOT for the vanilla bind pose, whose ankle is at -0.946); the script warns.
Usage: blender -b --python p2_fit_to_mhw.py -- <template body.mod3> <char.fbx> <out.blend> <report.json> [S] [fit|keep]"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, math
from pathlib import Path
import bpy, numpy as np
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree

args = sys.argv[sys.argv.index('--') + 1:]
mod3, fbx, out_blend, report_path = args[:4]
S = float(args[4]) if len(args) > 4 else 1.21
MODE = args[5] if len(args) > 5 else 'fit'
assert MODE in ('fit', 'keep')
if Path(out_blend).exists():
    raise RuntimeError(f'Refusing to overwrite {out_blend}')

# ---------- load ----------
m = Path(mod3)
bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(m), directory=str(m.parent), files=[{'name': m.name}],
    loadMaterials=False, loadMrl3Data=False, loadPhysics=False, importAllLODs=False, clearScene=True, importArmatureOnly=True)
mhw = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
mhw_col = mhw.users_collection[0]
before = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=fbx)
new = [o for o in bpy.data.objects if o not in before]
kk = next(o for o in new if o.type == 'ARMATURE')
meshes = [o for o in new if o.type == 'MESH']
kk_col = kk.users_collection[0]

MH = {int(b.name[7:]): (mhw.matrix_world @ b.head_local).copy() for b in mhw.data.bones}
KB = kk.data.bones
KH = {b.name: (kk.matrix_world @ b.head_local).copy() for b in KB}

# ---------- reference levels ----------
mesh_min_z = min((o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices)
KK_FLOOR = mesh_min_z                       # slipper soles
MHW_FLOOR = -0.9865                         # sole level below bone 0 (checked in game)
ANKLE_TOP, ANKLE_BOT = MH[16].z + 0.0057, MH[16].z - 0.0343   # shin->foot blend band around the template ankle
if MODE == 'fit' and abs((MH[16].z - MHW_FLOOR) - 0.1358) > 0.02:
    print(f'WARNING: template ankle is {MH[16].z - MHW_FLOOR:.3f} m above the floor (expected ~0.136); '
          f'version A ("fit") with this template is not checked - use "keep"')

D = {}          # bone name -> 4x4 Matrix (world rest -> world fitted)
INFO = {}       # bone name -> dict(kind, stretch...)

def rot_between(a, b):
    return a.normalized().rotation_difference(b.normalized()).to_matrix().to_4x4()

def stretch_map(h, c, H, C, girth):
    """Bone from h (head) toward c (child joint) -> H toward C; along-scale |C-H|/|c-h|, girth uniform."""
    u = (c - h).normalized()
    sy = (C - H).length / (c - h).length
    R = rot_between(c - h, C - H)
    # scale: girth everywhere, sy along u   ->  girth*I + (sy-girth) u u^T
    Smat = Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            Smat[i][j] = girth * (1.0 if i == j else 0.0) + (sy - girth) * u[i] * u[j]
    return Matrix.Translation(H) @ R @ Smat @ Matrix.Translation(-h), sy / girth

def rigid_map(anchor_src, anchor_dst, scale, R=None):
    R = R or Matrix.Identity(4)
    return Matrix.Translation(anchor_dst) @ R @ Matrix.Scale(scale, 4) @ Matrix.Translation(-anchor_src)

def side(name, L, R):
    return name.replace('Left', L).replace('Right', R)

# ---------- body bones ----------
hipmid_kk = (KH['Left leg'] + KH['Right leg']) / 2
hipmid_mh = (MH[14] + MH[18]) / 2
D['Hips'], INFO['Hips'] = rigid_map(hipmid_kk, hipmid_mh, S), {'kind': 'rigid'}
f_uc = (KH['Upper Chest'].z - KH['Chest'].z) / (KH['Neck'].z - KH['Chest'].z)
P_uc = MH[2].lerp(MH[3], f_uc)
for name, h, c, H, C in [('Spine', 'Spine', 'Chest', MH[1], MH[2]),
                         ('Chest', 'Chest', 'Upper Chest', MH[2], P_uc),
                         ('Upper Chest', 'Upper Chest', 'Neck', P_uc, MH[3]),
                         ('Neck', 'Neck', 'Head', MH[3], MH[4])]:
    D[name], st = stretch_map(KH[h], KH[c], H, C, S)
    INFO[name] = {'kind': 'stretch', 'along_vs_girth': round(st, 3)}
D['Head'], INFO['Head'] = rigid_map(KH['Head'], MH[4], S), {'kind': 'rigid'}

for sd, sgn, ids in (('Left', 1, dict(sh=5, arm=6, elb=7, wr=8, leg=14, knee=15, ank=16, toe=17, f0=31)),
                     ('Right', -1, dict(sh=9, arm=10, elb=11, wr=12, leg=18, knee=19, ank=20, toe=21, f0=48))):
    n = lambda s: f'{sd} {s}'
    D[n('shoulder')], INFO[n('shoulder')] = rigid_map(KH[n('arm')], MH[ids['arm']], S), {'kind': 'rigid'}
    D[n('arm')], st = stretch_map(KH[n('arm')], KH[n('elbow')], MH[ids['arm']], MH[ids['elb']], S)
    INFO[n('arm')] = {'kind': 'stretch', 'along_vs_girth': round(st, 3)}
    D[n('elbow')], st = stretch_map(KH[n('elbow')], KH[n('wrist')], MH[ids['elb']], MH[ids['wr']], S)
    INFO[n('elbow')] = {'kind': 'stretch', 'along_vs_girth': round(st, 3)}
    # hand: uniform scale so wrist->middle base matches, rotated onto MHW palm direction
    sx = 'L' if sd == 'Left' else 'R'
    mid = KH[f'MiddleFinger1_{sx}']
    f0 = ids['f0']
    MHmid = MH[f0 + 6]
    s_hand = (MHmid - MH[ids['wr']]).length / (mid - KH[n('wrist')]).length
    Rh = rot_between(mid - KH[n('wrist')], MHmid - MH[ids['wr']])
    D[n('wrist')] = rigid_map(KH[n('wrist')], MH[ids['wr']], s_hand, Rh)
    INFO[n('wrist')] = {'kind': 'rigid', 'scale': round(s_hand, 3), 'scale_vs_S': round(s_hand / S, 3)}
    fingers = {'Thumb': (['Thumb0', 'Thumb1', 'Thumb2'], [f0, f0 + 1, f0 + 2]),
               'Index': (['IndexFinger1', 'IndexFinger2', 'IndexFinger3'], [f0 + 3, f0 + 4, f0 + 5]),
               'Middle': (['MiddleFinger1', 'MiddleFinger2', 'MiddleFinger3'], [f0 + 6, f0 + 7, f0 + 8]),
               'Ring': (['RingFinger1', 'RingFinger2', 'RingFinger3'], [f0 + 10, f0 + 11, f0 + 12]),
               'Little': (['LittleFinger1', 'LittleFinger2', 'LittleFinger3'], [f0 + 13, f0 + 14, f0 + 15])}
    for fname, (kks, mhs) in fingers.items():
        kks = [f'{k}_{sx}' for k in kks]
        last_R = Rh
        for i in range(3):
            if i < 2:
                D[kks[i]], st = stretch_map(KH[kks[i]], KH[kks[i + 1]], MH[mhs[i]], MH[mhs[i + 1]], s_hand)
                last_R = rot_between(KH[kks[i + 1]] - KH[kks[i]], MH[mhs[i + 1]] - MH[mhs[i]])
                INFO[kks[i]] = {'kind': 'stretch', 'along_vs_girth': round(st, 3)}
            else:
                D[kks[i]] = rigid_map(KH[kks[i]], MH[mhs[i]], s_hand, last_R)
                INFO[kks[i]] = {'kind': 'rigid'}
    # legs: sole on the MHW floor, foot rigid
    H_ank = Vector((MH[ids['ank']].x, MH[ids['ank']].y, MHW_FLOOR + (KH[n('ankle')].z - KK_FLOOR) * S))
    D[n('leg')], st = stretch_map(KH[n('leg')], KH[n('knee')], MH[ids['leg']], MH[ids['knee']], S)
    INFO[n('leg')] = {'kind': 'stretch', 'along_vs_girth': round(st, 3)}
    D[n('knee')], st = stretch_map(KH[n('knee')], KH[n('ankle')], MH[ids['knee']], H_ank, S)
    INFO[n('knee')] = {'kind': 'stretch', 'along_vs_girth': round(st, 3)}
    D[n('ankle')] = rigid_map(KH[n('ankle')], H_ank, S)
    INFO[n('ankle')] = {'kind': 'rigid', 'ankle_target': [round(x, 4) for x in H_ank],
                        'mhw_ankle_joint': [round(x, 4) for x in MH[ids['ank']]]}

# ---------- MHW id per body bone ----------
MAP = {'Hips': 13, 'Spine': 1, 'Chest': 2, 'Upper Chest': 2, 'Neck': 3, 'Head': 4}
for sd, ids in (('Left', [5, 6, 7, 8, 14, 15, 16, 17, 31]), ('Right', [9, 10, 11, 12, 18, 19, 20, 21, 48])):
    sx = sd[0]
    for nm, i in zip(['shoulder', 'arm', 'elbow', 'wrist', 'leg', 'knee', 'ankle', 'toe'], ids):
        MAP[f'{sd} {nm}'] = i
    f0 = ids[8]
    for k, off in [('Thumb0', 0), ('Thumb1', 1), ('Thumb2', 2), ('IndexFinger1', 3), ('IndexFinger2', 4), ('IndexFinger3', 5),
                   ('MiddleFinger1', 6), ('MiddleFinger2', 7), ('MiddleFinger3', 8), ('RingFinger1', 10), ('RingFinger2', 11),
                   ('RingFinger3', 12), ('LittleFinger1', 13), ('LittleFinger2', 14), ('LittleFinger3', 15)]:
        MAP[f'{k}_{sx}'] = f0 + off

# ---------- other bones follow nearest body ancestor rigidly ----------
def body_ancestor(b):
    p = b.parent
    while p is not None and p.name not in D:
        p = p.parent
    return p

def rot_part(M):
    """rotation of a map (polar decomposition is overkill: maps are R*S with S symmetric along one axis)"""
    U, _, Vt = np.linalg.svd(np.array(M.to_3x3()))
    R = U @ Vt
    out = Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            out[i][j] = R[i, j]
    return out

follow = {}
for b in KB:
    if b.name in D:
        continue
    a = body_ancestor(b)
    if a is None:
        continue                       # Center / IK poles: no weights
    # first non-body bone under `a` decides the rigid map for its whole subtree
    top = b
    while top.parent is not None and top.parent.name not in D:
        top = top.parent
    if top.name not in follow:
        h = KH[top.name]
        follow[top.name] = Matrix.Translation(D[a.name] @ h) @ rot_part(D[a.name]) @ Matrix.Scale(S, 4) @ Matrix.Translation(-h)
    D[b.name] = follow[top.name]
    MAP.setdefault(b.name, MAP.get(a.name))
    INFO[b.name] = {'kind': 'follow', 'ancestor': a.name}

U = Matrix.Translation((0, 0, MHW_FLOOR)) @ Matrix.Scale(S, 4) @ Matrix.Translation((0, 0, -KK_FLOOR))
skeleton_report = {}
if MODE == 'keep':
    KKFOR = {}
    for kname, i in MAP.items():
        if kname in INFO and INFO[kname]['kind'] != 'follow':
            KKFOR.setdefault(i, kname)
    targets = {}
    for b in mhw.data.bones:
        i = int(b.name[7:])
        if i in KKFOR:
            targets[b.name] = U @ KH[KKFOR[i]]
            continue
        a = b.parent
        while a is not None and int(a.name[7:]) not in KKFOR:
            a = a.parent
        if a is None:
            continue
        k = KKFOR[int(a.name[7:])]
        targets[b.name] = U @ (D[k].inverted() @ MH[i])
    # exact left/right symmetry
    for name, t in list(targets.items()):
        sym = mhw.data.bones[name].get('Mod3_Bone_Symmetry', name)
        if sym != name and sym in targets and name < sym:
            a, b = targets[name], targets[sym]
            avg = Vector(((a.x - b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2))
            targets[name] = avg; targets[sym] = Vector((-avg.x, avg.y, avg.z))
    rot_before = {b.name: b.matrix_local.to_3x3().copy() for b in mhw.data.bones}
    props_before = {b.name: dict(b.items()) for b in mhw.data.bones}
    bpy.context.view_layer.objects.active = mhw
    bpy.ops.object.mode_set(mode='EDIT')
    inv = mhw.matrix_world.inverted()
    for eb in mhw.data.edit_bones:
        eb.use_connect = False
    for eb in mhw.data.edit_bones:
        if eb.name in targets:
            delta = (inv @ targets[eb.name]) - eb.head
            eb.head += delta; eb.tail += delta
    bpy.ops.object.mode_set(mode='OBJECT')
    rot_err = max(max(abs(b.matrix_local.to_3x3()[r][c] - rot_before[b.name][r][c]) for r in range(3) for c in range(3))
                  for b in mhw.data.bones)
    props_lost = [b.name for b in mhw.data.bones if dict(b.items()).keys() != props_before[b.name].keys()]
    mhw.name = mhw.name.replace('Armature', 'Armature (KK proportions)')
    skeleton_report = {'moved_bones': len(targets), 'max_rotation_matrix_change': rot_err, 'bones_with_lost_props': props_lost,
                       'joints': {f'MhBone_{i:03d}': [round(x, 4) for x in mhw.matrix_world @ mhw.data.bones[f'MhBone_{i:03d}'].head_local]
                                  for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 13, 14, 15, 16, 17)}}
    MH = {int(b.name[7:]): (mhw.matrix_world @ b.head_local).copy() for b in mhw.data.bones}

# ---------- deform meshes by linear blend ----------
report = {'mode': MODE, 'skeleton': skeleton_report, 'S': S, 'kk_floor': round(KK_FLOOR, 4), 'mhw_floor': MHW_FLOOR, 'P_upper_chest': [round(x, 4) for x in P_uc],
          'bones': {k: v for k, v in INFO.items() if v['kind'] != 'follow'}, 'meshes': {}}
src_col = bpy.data.collections.new('KK_fitted_source (KK weights, for physics)')
bpy.context.scene.collection.children.link(src_col)
for o in meshes:
    me = o.data
    gname = {g.index: g.name for g in o.vertex_groups}
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float64); me.vertices.foreach_get('co', co); co = co.reshape(n, 3)
    W = o.matrix_world
    wco = np.array([list(W @ Vector(c)) for c in co])
    weights = []
    for v in me.vertices:
        ws = [(gname[g.group], g.weight) for g in v.groups if g.weight > 1e-5 and gname[g.group] in D]
        weights.append(ws)
    # vertices without usable weights borrow the nearest weighted vertex's weights
    good = [i for i, ws in enumerate(weights) if ws]
    kd = KDTree(len(good))
    for k, i in enumerate(good):
        kd.insert(wco[i], k)
    kd.balance()
    borrowed = 0
    for i, ws in enumerate(weights):
        if not ws:
            _, k, _ = kd.find(wco[i])
            weights[i] = weights[good[k]]; borrowed += 1
    Dn = {k: np.array(v) for k, v in D.items()}
    new = np.empty_like(wco)
    hom = np.c_[wco, np.ones(n)]
    if MODE == 'keep':
        new = (hom @ np.array(U).T)[:, :3]
    else:
        for i, ws in enumerate(weights):
            tot = sum(w for _, w in ws)
            M = sum(Dn[b] * (w / tot) for b, w in ws)
            new[i] = (M @ hom[i])[:3]
    Winv = np.array(W.inverted())
    local = (np.c_[new, np.ones(n)] @ Winv.T)[:, :3]
    # keep a source copy with KK groups
    src = o.copy(); src.data = me.copy(); src.name = o.name + ' (KK groups)'
    src.modifiers.clear(); src.parent = None; src.matrix_world = W
    src_col.objects.link(src)
    src.data.vertices.foreach_set('co', local.astype(np.float32).ravel()); src.data.update()
    me.vertices.foreach_set('co', local.astype(np.float32).ravel()); me.update()
    # ---------- remap groups to MhBone ----------
    newws = []
    hist = {}
    for ws in weights:
        acc = {}
        for b, w in ws:
            t = MAP.get(b)
            if t is not None:
                acc[t] = acc.get(t, 0) + w
        # ankle: MHW rotates the foot (16/20) about a pivot ~10 cm above KK's ankle joint, and working body mods weight
        # everything below that pivot to the foot. Move the shin/foot split up to it: blend 15->16 between
        # ANKLE_TOP and ANKLE_BOT (fitted z), keeping the shin+foot total.
        zf = new[len(newws)][2]
        for shin, foot in (((15, 16), (19, 20)) if MODE == 'fit' else ()):
            c = acc.get(shin, 0) + acc.get(foot, 0)
            if c > 0 and (shin in acc or foot in acc):
                t = min(1.0, max(0.0, (ANKLE_TOP - zf) / (ANKLE_TOP - ANKLE_BOT)))
                t = t * t * (3 - 2 * t)
                acc[foot] = c * t
                acc[shin] = c * (1 - t)
                if acc[shin] <= 1e-6: acc.pop(shin)
                if acc[foot] <= 1e-6: acc.pop(foot)
        top = sorted(acc.items(), key=lambda x: -x[1])[:4]
        tot = sum(w for _, w in top)
        top = [(t, w / tot) for t, w in top if w / tot > 1e-4]
        hist[len(top)] = hist.get(len(top), 0) + 1
        newws.append(top)
    o.vertex_groups.clear()
    groups = {}
    for i, top in enumerate(newws):
        for t, w in top:
            g = groups.get(t)
            if g is None:
                g = groups[t] = o.vertex_groups.new(name=f'MhBone_{t:03d}')
            g.add([i], w, 'REPLACE')
    for md in list(o.modifiers):
        if md.type == 'ARMATURE':
            o.modifiers.remove(md)
    mw = o.matrix_world.copy()
    o.parent = mhw; o.matrix_world = mw
    md = o.modifiers.new('Armature', 'ARMATURE'); md.object = mhw
    for c in list(o.users_collection):
        c.objects.unlink(o)
    mhw_col.objects.link(o)
    missing = sorted(t for t in groups if t not in MH)
    report['meshes'][o.name] = {'verts': n, 'borrowed_weights': borrowed, 'influences': {str(k): v for k, v in sorted(hist.items())},
                                'mhw_groups': sorted(groups), 'missing_in_mhw_armature': missing}

kk_col.hide_render = True
for c in bpy.context.view_layer.layer_collection.children:
    if c.collection in (kk_col, src_col):
        c.exclude = True
# fitted extents
pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
report['fitted_bounds'] = [[round(min(p[i] for p in pts), 4) for i in range(3)], [round(max(p[i] for p in pts), 4) for i in range(3)]]
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
print('FIT_DONE', json.dumps({k: report[k] for k in ('mode', 'S', 'fitted_bounds')}))
