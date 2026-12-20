"""ASK THE USER FIRST (references/03 section 5.3): binding the hands to the MHW arm lengths keeps the vanilla
weapon position / hit timing but the weapon may float outside the character's hand; skipping this step (Koikatsu arm
proportions) keeps the weapon in the hand but shifts it from the vanilla position and changes hits. Neither is free;
the user chooses, every time (new character, new version, rebuild). Run this only when the user picked the MHW arm.
Set the arm-chain segment lengths (shoulder->upper arm->elbow->wrist, bones 5->6->7->8 and 9->10->11->12)
to reference lengths, keeping our own T-pose directions. Bone 5/9 stays where it is.
Reference: assets/empty_model/skeleton_reference.json (vanilla female skeleton, 136.5 / 275.0 / 260.0 mm), or explicit
lengths with --lengths a,b,c (mm). NOTE: the vanilla arm is ~11 cm longer than a typical Koikatsu arm; the packages
that were checked in game used --lengths 87.7,253.9,220.6 (measured from a community empty model). Vanilla lengths
are not checked in game yet - see references/03_阶段5-6_修复导出打包.md.
Bones: 6/7/8 (10/11/12) get the new joint positions; descendants of the wrist (fingers, wrist twist) move with the
wrist; physics bones (>= 300) move rigidly with their non-physics ancestor; other helper bones (twists, elbow helpers)
move by the displacement interpolated at their projection on the old arm polyline.
Mesh: every vertex moves by sum(weight_i * displacement_i), with the same interpolation for arm bones, so the mesh
stays bound exactly as before (the joints only slide along the arm; hand size is not changed).
Usage: blender -b <in.blend> --python p7_sync_arm_bones.py -- <skeleton_reference.json> <out.blend> <report.json> [--lengths a,b,c]"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, sys, json
import numpy as np
from pathlib import Path
from mathutils import Vector

a = sys.argv[sys.argv.index('--') + 1:]
ref_json, out_blend, report = Path(a[0]), Path(a[1]), Path(a[2])
if out_blend.exists():
    raise SystemExit(f'refusing to overwrite {out_blend}')
REFJ = json.loads(ref_json.read_text(encoding='utf-8'))
REF = REFJ['bones']
LEN = [float(x) / 1000 for x in a[a.index('--lengths') + 1].split(',')] if '--lengths' in a else None
assert LEN is None or len(LEN) == 3
SIDES = {'L': [5, 6, 7, 8], 'R': [9, 10, 11, 12]}
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
assert arm.matrix_world == arm.matrix_world.Identity(4)
bones = arm.data.bones
bid = lambda n: int(n[7:]) if n.startswith('MhBone_') else None
H = {bid(b.name): Vector(b.head_local) for b in bones if bid(b.name) is not None}
ref = {int(k): Vector(v) for k, v in REF.items()}

rep = {'reference': str(ref_json.name), 'lengths_mm': [x * 1000 for x in LEN] if LEN else 'from reference', 'sides': {}}
poly = {}     # side -> (old joints, displacements)
for side, ch in SIDES.items():
    old = [H[i] for i in ch]
    new = [old[0].copy()]
    segs = []
    for k in range(3):
        u = (old[k + 1] - old[k]).normalized()
        L_old = (old[k + 1] - old[k]).length; L_ref = LEN[k] if LEN else (ref[ch[k + 1]] - ref[ch[k]]).length
        new.append(new[k] + u * L_ref)
        segs.append({'seg': f'{ch[k]}->{ch[k + 1]}', 'old_mm': round(L_old * 1000, 2), 'vanilla_mm': round(L_ref * 1000, 2)})
    disp = [n - o for n, o in zip(new, old)]
    poly[side] = (old, disp)
    rep['sides'][side] = {'segments': segs, 'joint_shift_mm': {ch[k]: round(disp[k].length * 1000, 2) for k in range(4)},
                          'wrist_old': [round(x, 5) for x in old[3]], 'wrist_new': [round(x, 5) for x in new[3]]}


def interp(side, p):
    old, disp = poly[side]
    best = None
    for k in range(3):
        s0, s1 = old[k], old[k + 1]
        d = s1 - s0
        t = max(0.0, min(1.0, (p - s0).dot(d) / d.length_squared))
        dist = (p - (s0 + d * t)).length
        if best is None or dist < best[0]:
            best = (dist, disp[k].lerp(disp[k + 1], t))
    return best[1]


# classify bones: side, kind
def ancestors(b):
    out = []
    while b.parent:
        b = b.parent; out.append(bid(b.name))
    return out
kind = {}
for b in bones:
    i = bid(b.name)
    if i is None:
        continue
    anc = ancestors(b)
    for side, ch in SIDES.items():
        if i in ch[1:]:
            kind[i] = (side, 'joint')
        elif ch[0] in anc or i == ch[0]:
            if i == ch[0]:
                kind[i] = (side, 'fixed')
            elif i >= 300:
                root = next(x for x in anc if x < 300)
                kind[i] = (side, ('rigid', root))
            elif ch[3] in anc:
                kind[i] = (side, ('rigid', ch[3]))
            else:
                kind[i] = (side, 'interp')
bone_disp = {}
for i, (side, k) in kind.items():
    ch = SIDES[side]
    if k == 'joint':
        bone_disp[i] = poly[side][1][ch.index(i)]
    elif k == 'fixed':
        bone_disp[i] = Vector((0, 0, 0))
    elif k == 'interp':
        bone_disp[i] = interp(side, H[i])
for i, (side, k) in kind.items():
    if isinstance(k, tuple):
        r = k[1]
        bone_disp[i] = bone_disp[r] if r in bone_disp else interp(side, H[r])
rep['moved_bones'] = {i: round(v.length * 1000, 2) for i, v in sorted(bone_disp.items()) if v.length > 1e-6}

# mesh
mesh_rep = {}
for o in arm.users_collection[0].objects:
    if o.type != 'MESH':
        continue
    assert o.data.shape_keys is None, o.name
    mw = o.matrix_world; inv3 = mw.inverted().to_3x3()
    gname = {g.index: g.name for g in o.vertex_groups}
    mx, n = 0.0, 0
    for v in o.data.vertices:
        ws = [(bid(gname[g.group]), g.weight) for g in v.groups if g.weight > 0 and bid(gname[g.group]) is not None]
        tot = sum(w for _, w in ws)
        if tot <= 0:
            continue
        p = mw @ v.co
        d = Vector((0, 0, 0))
        for i, w in ws:
            if i not in kind:
                continue
            side, k = kind[i]
            if k in ('joint', 'interp', 'fixed'):
                d += interp(side, p) * (w / tot)
            else:
                d += bone_disp[i] * (w / tot)
        if d.length > 1e-7:
            v.co = v.co + inv3 @ d; n += 1; mx = max(mx, d.length)
    if n:
        mesh_rep[o.name] = {'moved_verts': n, 'max_mm': round(mx * 1000, 2)}
rep['meshes'] = mesh_rep

# armature
bpy.context.view_layer.objects.active = arm
for ob in bpy.context.selected_objects:
    ob.select_set(False)
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for eb in arm.data.edit_bones:
    i = bid(eb.name)
    if i in bone_disp:
        eb.head += bone_disp[i]; eb.tail += bone_disp[i]
bpy.ops.object.mode_set(mode='OBJECT')
chk = {i: [round(x, 5) for x in arm.data.bones[f'MhBone_{i:03d}'].head_local] for i in (5, 6, 7, 8, 9, 10, 11, 12)}
rep['new_joints'] = chk
for side, ch in SIDES.items():
    rep['sides'][side]['new_lengths_mm'] = [round((Vector(chk[ch[k + 1]]) - Vector(chk[ch[k]])).length * 1000, 2) for k in range(3)]
bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), copy=False)
report.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding='utf-8')
print('P7_ARM', json.dumps(rep['sides'], ensure_ascii=False))
print('P7_ARM meshes', mesh_rep)
