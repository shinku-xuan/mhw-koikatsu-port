"""Vanilla-style skirt binding: move the four MHW skirt helper bones (064/067 front L/R, 066/069 back L/R) onto the
skirt surface and give the skirt most of its weight on them; the CTC chains keep the remainder for the swing.

Why: a skirt driven only by CTC chains + CCL colliders is poked through by the thighs when running (case B, v3), and
blending 25-35 % thigh weight on top (case B, v4) is still far too little (in game both thighs came out in front of
the skirt). The game's own long skirts are bound almost entirely to these helpers (survey of 49 vanilla female wst
mod3: e.g. f_wst057 front 98 % on 064/067 down to 53 cm below the pelvis, f_wst013/031/047 back on 066/069).
064/067 are "one-way valves" (caimogu post 1400824): they rotate with the thigh when it lifts forward, do not translate,
and stay still when the leg goes back or sideways, so the front centre is not torn apart by the two legs.
The game uses the helper rest position from the mod3 (every vanilla armor puts them somewhere else, always just
outside the skirt surface, ~8-16 cm above the hip joint and ~9-14 cm in front of / behind the thigh).
Case B's skeleton (KKBP mapping) had them parked at the pelvis centre and unused.

Per skirt vertex (only vertices already on the skirt chains: mask = clamp((sw-0.05)/0.35), sw = chain weight):
  az     = angle around the hip line, 0 = straight front, 180 = straight back (from x and y - hip_y)
  front  = w_front * (1 - smooth(az_f0, az_f1, az))      -> 064 (x>0) / 067 (x<0)
  back   = w_back  * smooth(az_b0, az_b1, az)              -> 066 (x>0) / 069 (x<0)
  height = 1 - smooth(hip_z + z_full, hip_z + z_top, z)    (0 at the waistband, full from just below the hip joint)
  L/R    = smooth(-xfade, xfade, x)
  existing weights * (1 - total), helpers get the rest; keep the 8 largest weights, renormalise.

Usage: blender -b <in.blend> --python p10_skirt_helper_weights.py -- <out.blend> <report.json> <chain_lo> <chain_hi> <mesh_suffix>...
   case B v5: ... -- mhw_port/<char>_B_p10.blend logs/<char>_B_p10_skirt.json 350 405 _skirt _skirt_frill   (input <char>_B_p7.blend)
Set P10_OVERWRITE=1 to overwrite the output blend.
"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, os, math
from pathlib import Path
import bpy, numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index('--') + 1:]
out_blend, out_rep, lo, hi, suffixes = a[0], a[1], int(a[2]), int(a[3]), a[4:]
if Path(out_blend).exists() and not os.environ.get('P10_OVERWRITE'):
    raise SystemExit(f'refusing to overwrite {out_blend}')
P = dict(w_front=0.9, w_back=0.5, az_f0=65.0, az_f1=115.0, az_b0=70.0, az_b1=125.0,
         z_top=0.12, z_full=-0.04, xfade=0.05, maxw=8,
         # helper rest position relative to the left thigh head (m); right side mirrored in x
         front_off=(0.015, -0.095, 0.10), back_off=(0.03, 0.095, 0.10))
HELP = {'FL': 64, 'FR': 67, 'BL': 66, 'BR': 69}

arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
assert arm.matrix_world == arm.matrix_world.Identity(4)
bn = lambda i: f'MhBone_{i:03d}'
hip = np.array(arm.data.bones[bn(14)].head_local)
hip_z, hip_y = float(hip[2]), float(hip[1])
rep = {'params': P, 'hip_cm': [round(x * 100, 1) for x in hip], 'helpers': {}, 'meshes': {}}

# 1. move the helper bones (translation only, orientation unchanged; they have no children and no weights yet)
targets = {}
for key, i in HELP.items():
    off = P['front_off'] if key[0] == 'F' else P['back_off']
    sx = 1 if key[1] == 'L' else -1
    targets[i] = Vector((sx * (abs(hip[0]) + off[0]), hip_y + off[1], hip_z + off[2]))
bpy.context.view_layer.objects.active = arm
for ob in bpy.context.selected_objects:
    ob.select_set(False)
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for i, t in targets.items():
    eb = arm.data.edit_bones[bn(i)]
    assert not eb.children, f'{bn(i)} has children'
    old = eb.head.copy(); d = t - old
    eb.head += d; eb.tail += d
    rep['helpers'][i] = {'old_cm': [round(x * 100, 1) for x in old], 'new_cm': [round(x * 100, 1) for x in t]}
bpy.ops.object.mode_set(mode='OBJECT')

meshes = [o for o in arm.users_collection[0].objects if o.type == 'MESH' and o.name.split('.')[0].endswith(tuple(suffixes))]
assert meshes, f'no mesh with suffix {suffixes}'
for o in arm.users_collection[0].objects:   # helpers must be unused before we start
    if o.type == 'MESH' and o not in meshes:
        for i in HELP.values():
            g = o.vertex_groups.get(bn(i))
            if g:
                assert not any(gg.group == g.index and gg.weight > 0 for v in o.data.vertices for gg in v.groups), (o.name, i)


def smooth(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


for o in meshes:
    gn = {g.index: g.name for g in o.vertex_groups}
    for i in HELP.values():
        if bn(i) not in o.vertex_groups:
            o.vertex_groups.new(name=bn(i))
    vg = {g.name: g for g in o.vertex_groups}
    st = {'verts': len(o.data.vertices), 'bound': 0, 'total_max': 0.0, 'front_mean': [], 'back_mean': [], 'max_infl': 0, 'dropped_w_max': 0.0}
    for v in o.data.vertices:
        cur = {gn[g.group]: g.weight for g in v.groups if g.weight > 0}
        tot = sum(cur.values())
        if tot <= 0:
            continue
        cur = {k: w / tot for k, w in cur.items()}
        sw = sum(w for k, w in cur.items() if k.startswith('MhBone_') and lo <= int(k[7:]) <= hi)
        mask = min(max((sw - 0.05) / 0.35, 0.0), 1.0)
        if mask <= 0:
            continue
        p = o.matrix_world @ v.co
        az = math.degrees(math.atan2(abs(p.x), -(p.y - hip_y)))
        hgt = 1 - smooth(hip_z + P['z_full'], hip_z + P['z_top'], p.z)
        f = P['w_front'] * (1 - smooth(P['az_f0'], P['az_f1'], az)) * hgt * mask
        b = P['w_back'] * smooth(P['az_b0'], P['az_b1'], az) * hgt * mask
        if f + b <= 1e-4:
            continue
        wl = smooth(-P['xfade'], P['xfade'], p.x)
        new = {k: w * (1 - f - b) for k, w in cur.items()}
        for i, share in ((HELP['FL'], f * wl), (HELP['FR'], f * (1 - wl)), (HELP['BL'], b * wl), (HELP['BR'], b * (1 - wl))):
            new[bn(i)] = new.get(bn(i), 0.0) + share
        items = sorted(((k, w) for k, w in new.items() if w > 1e-4), key=lambda kv: -kv[1])
        keep, drop = items[:P['maxw']], items[P['maxw']:]
        st['dropped_w_max'] = max(st['dropped_w_max'], sum(w for _, w in drop))
        s = sum(w for _, w in keep)
        for g in list(v.groups):
            o.vertex_groups[g.group].remove([v.index])
        for k, w in keep:
            vg[k].add([v.index], w / s, 'REPLACE')
        st['bound'] += 1; st['max_infl'] = max(st['max_infl'], len(keep)); st['total_max'] = max(st['total_max'], f + b)
        if f > 0.01: st['front_mean'].append(f)
        if b > 0.01: st['back_mean'].append(b)
    st['front_verts'], st['back_verts'] = len(st['front_mean']), len(st['back_mean'])
    st['front_mean'] = round(float(np.mean(st['front_mean'])), 3) if st['front_mean'] else 0
    st['back_mean'] = round(float(np.mean(st['back_mean'])), 3) if st['back_mean'] else 0
    st['total_max'] = round(st['total_max'], 3)
    rep['meshes'][o.name] = st

bpy.ops.wm.save_as_mainfile(filepath=str(Path(out_blend).resolve()))
json.dump(rep, open(out_rep, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('P10_SKIRT', json.dumps(rep, ensure_ascii=False))
