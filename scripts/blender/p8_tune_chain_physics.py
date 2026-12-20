"""Patch CTC chain parameters and CCL collider radii in place-of-copy (byte patch, everything else untouched),
then check rest-pose clearance between every simulated chain node and every collider.

Usage: blender -b <body.blend> --python p8_tune_chain_physics.py -- <in.ctc> <in.ccl> <spec.json> <out.ctc> <out.ccl> <report.json>
spec.json:
{
  "chains":    [{"bones": [350, 405],              # chains whose first bone id lies in this range
                 "angles_deg": [10, 12, 15, ...],  # per node (root first); last value repeats if the chain is longer
                 "node_radius_cm": 1.5,            # optional; a list = per node (root first, last value repeats)
                 "damping": 0.5, "trans": 0.2, "spring": 0.12, "gravity": -600}],   # optional chain fields
  "colliders": {"14-15": 8.5, "13-13": 11.0}       # radius cm per "start-end" bone pair (all entries with that pair)
}
The blend supplies bone head positions (armature named f_body*); CCL StartPos/EndPos offsets are honoured
(local to the start/end bone, cm, rest orientation = MhBone_004 frame like p4_build_physics.py writes them).
"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, math, struct
from pathlib import Path
import bpy, numpy as np

a = sys.argv[sys.argv.index('--') + 1:]
in_ctc, in_ccl, spec_p, out_ctc, out_ccl, out_rep = a
for p in (out_ctc, out_ccl):
    if Path(p).exists():
        raise SystemExit(f'refusing to overwrite {p}')
spec = json.load(open(spec_p, encoding='utf-8'))
ctc = bytearray(Path(in_ctc).read_bytes())
ccl = bytearray(Path(in_ccl).read_bytes())

arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
MW = arm.matrix_world
H = {int(b.name[7:]): np.array(MW @ b.head_local) for b in arm.data.bones}
R = np.array(MW.to_3x3() @ arm.data.bones['MhBone_004'].matrix_local.to_3x3())


def chains(buf):
    nc = struct.unpack_from('<I', buf, 16)[0]
    off_n = 80 + 80 * nc
    for i in range(nc):
        o = 80 + 80 * i
        cnt = struct.unpack_from('<I', buf, o)[0]
        nodes = [off_n + 112 * k for k in range(cnt)]
        off_n += 112 * cnt
        yield i, o, nodes


def node_info(buf, q):
    isp = buf[q + 66]
    bid = struct.unpack_from('<H', buf, q + 72)[0]
    rad, ang = struct.unpack_from('<2f', buf, q + 80)
    return bid, isp, rad, ang


def colliders(buf):
    n = struct.unpack_from('<I', buf, 8)[0]
    for i in range(n):
        o = 16 + 64 * i
        s, e, shape = struct.unpack_from('<HHB', buf, o + 4)
        sp = np.array(struct.unpack_from('<3f', buf, o + 16)) / 100
        ep = np.array(struct.unpack_from('<3f', buf, o + 32)) / 100
        r = struct.unpack_from('<f', buf, o + 44)[0] / 100
        yield i, o, s, e, shape, sp, ep, r


def col_dist(c, p):
    _, _, s, e, shape, sp, ep, r = c
    A = H[s] + R @ sp
    if shape == 0:
        return float(np.linalg.norm(p - A)) - r
    B = H[e] + R @ ep
    ab = B - A
    t = np.clip((p - A) @ ab / (ab @ ab), 0, 1)
    return float(np.linalg.norm(p - (A + t * ab))) - r


def clearance(cbuf, lbuf):
    cols = list(colliders(lbuf))
    out = {}
    for i, o, nodes in chains(cbuf):
        for q in nodes:
            bid, isp, rad, _ = node_info(cbuf, q)
            if isp or bid not in H:
                continue
            for c in cols:
                g = col_dist(c, H[bid]) - rad / 100
                key = f'{c[2]}-{c[3]}'
                if key not in out or g < out[key][0]:
                    out[key] = (g, bid)
    return {k: {'min_gap_cm': round(v[0] * 100, 2), 'node': v[1]} for k, v in sorted(out.items(), key=lambda kv: kv[1][0])}


rep = {'in': [in_ctc, in_ccl], 'spec': spec, 'before': clearance(ctc, ccl), 'chains': [], 'colliders': []}

for cs in spec.get('chains', []):
    lo, hi = cs['bones']
    for i, o, nodes in chains(ctc):
        b0 = node_info(ctc, nodes[0])[0]
        if not lo <= b0 <= hi:
            continue
        before = dict(zip(('damping', 'trans', 'spring'), struct.unpack_from('<3f', ctc, o + 48)))
        before['gravity'] = struct.unpack_from('<f', ctc, o + 36)[0]
        for key, off in (('damping', 48), ('trans', 52), ('spring', 56)):
            if key in cs:
                struct.pack_into('<f', ctc, o + off, float(cs[key]))
        if 'gravity' in cs:
            struct.pack_into('<f', ctc, o + 36, float(cs['gravity']))
        angs = cs.get('angles_deg')
        for k, q in enumerate(nodes):
            if angs:
                struct.pack_into('<f', ctc, q + 84, math.radians(angs[min(k, len(angs) - 1)]))
            if 'node_radius_cm' in cs:
                nr = cs['node_radius_cm']
                nr = nr[min(k, len(nr) - 1)] if isinstance(nr, list) else nr
                struct.pack_into('<f', ctc, q + 80, float(nr))
        rep['chains'].append({'chain': i, 'bones': f'{b0}-{node_info(ctc, nodes[-1])[0]}', 'before': before,
                              'after_angles_deg': [round(math.degrees(node_info(ctc, q)[3]), 1) for q in nodes],
                              'after_node_radius_cm': [round(node_info(ctc, q)[2], 2) for q in nodes]})

for i, o, s, e, shape, sp, ep, r in list(colliders(ccl)):
    key = f'{s}-{e}'
    if key in spec.get('colliders', {}):
        struct.pack_into('<f', ccl, o + 44, float(spec['colliders'][key]))
        rep['colliders'].append({'pair': key, 'r_before_cm': round(r * 100, 2), 'r_after_cm': spec['colliders'][key]})

rep['after'] = clearance(ctc, ccl)
Path(out_ctc).write_bytes(ctc)
Path(out_ccl).write_bytes(ccl)
json.dump(rep, open(out_rep, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('TUNE_CHAINS', len(rep['chains']), 'COLLIDERS', len(rep['colliders']))
print('CLEARANCE_AFTER', json.dumps({k: v['min_gap_cm'] for k, v in rep['after'].items()}))
