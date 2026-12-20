"""Ground check / fix (Blender 4.5 + MHW Model Editor): put the SOLES, not the lowest vertex, on the game floor.

The game keeps MhBone_000 at a fixed height above the ground: the soles belong 0.9865 m below bone 0. p2 put the lowest
vertex of the WHOLE model there; when that vertex is a cape tail, train, long skirt hem or an invisible ornament tip,
the real soles end up higher and the character floats in game (legs pulled straight on flat ground, stance wrong on
slopes). Fix (confirmed in game): move ONLY MhBone_000 up so the soles sit 0.9825 m below it (4 mm less than 0.9865,
so the legs reach the ground straight without bending). No other bone, mesh, weight or physics changes.

Soles are found from the weights, not from the mesh outline: vertices with >= --foot-weight (default 0.5) of their
weight on the foot/toe bones 16, 17, 20, 21, and VISIBLE: at least one face around the vertex has texture alpha > 0.5
(at its centre or at this corner) in the image of that face's material (invisible tips and ornament ends under the shoe are skipped;
when a material has no loadable image every vertex counts as visible and the report says "no_alpha_check").
The report lists, per mesh, the lowest visible foot vertex and the lowest skipped (invisible) one. Meshes can also be
excluded by name substring (--exclude a,b).

Usage:
  check only : blender -b <in.blend> --python p2_ground_fix.py -- <report.json>
  fix        : blender -b <in.blend> --python p2_ground_fix.py -- <report.json> <out.blend> [--exclude a,b] [--margin 0.004]
  options    : --foot-weight 0.5   --force (apply even when status is already ok)
  status     : ok = soles 0.9805-0.9885 m below bone 0; floats / sinks otherwise (the fix handles both)
After a fix, export ALL five parts again (p5_export_parts.py copies the body skeleton into the placeholders)."""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, sys, json, os
import numpy as np
from pathlib import Path
from mathutils import Vector

GROUND = 0.9865          # sole level below bone 0 (vanilla, checked in game)
FOOT = {'MhBone_016', 'MhBone_017', 'MhBone_020', 'MhBone_021'}
a = sys.argv[sys.argv.index('--') + 1:]
pos = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] not in ('--exclude', '--margin', '--foot-weight'))]
rep_path = Path(pos[0]); out_blend = Path(pos[1]) if len(pos) > 1 else None
opt = lambda k, d: a[a.index(k) + 1] if k in a else d
EXCL = [s for s in opt('--exclude', '').split(',') if s]
MARGIN = float(opt('--margin', 0.004)); FW = float(opt('--foot-weight', 0.5)); FORCE = '--force' in a
for p in [rep_path] + ([out_blend] if out_blend else []):
    if p.exists() and not os.environ.get('P2G_OVERWRITE'):
        raise RuntimeError(f'Refusing to overwrite {p}')

arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
meshes = sorted((o for o in arm.users_collection[0].objects if o.type == 'MESH'), key=lambda o: o.name)
b0 = arm.data.bones['MhBone_000']
z0 = (arm.matrix_world @ b0.head_local).z

_alpha = {}
def alpha_of(o, mi=0):
    """uint8 alpha array (H, W) of the first image in material slot mi of the mesh, or None."""
    m = o.data.materials[mi] if len(o.data.materials) > mi else None
    img = next((n.image for n in (m.node_tree.nodes if m and m.use_nodes else []) if n.type == 'TEX_IMAGE' and n.image), None)
    if img is None:
        return None
    if img.name not in _alpha:
        try:
            w, h = img.size
            if not (w and h):
                raise RuntimeError('no pixels')
            px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px)
            _alpha[img.name] = (px[3::4].reshape(h, w) * 255).astype(np.uint8)
        except Exception as e:
            print('no alpha for', img.name, e); _alpha[img.name] = None
    return _alpha[img.name]

def visible_verts(o, cand):
    """subset of vertex indices in cand that touch a face with alpha > 127 (face centre or that corner)."""
    uvl = o.data.uv_layers.active
    As = [alpha_of(o, i) for i in range(max(1, len(o.data.materials)))]
    if uvl is None or all(A is None for A in As):
        return set(cand), False
    uv = uvl.data
    vis = set()
    for f in o.data.polygons:
        vs = [o.data.loops[li].vertex_index for li in f.loop_indices]
        if not cand.intersection(vs):
            continue
        A = As[f.material_index] if f.material_index < len(As) else None
        if A is None:                       # this material has no image: count its vertices as visible
            vis.update(v for v in vs if v in cand); continue
        h, w = A.shape
        smp = lambda u, v: A[int(v * h) % h, int(u * w) % w] > 127
        cu = sum(uv[li].uv[0] for li in f.loop_indices) / f.loop_total
        cv = sum(uv[li].uv[1] for li in f.loop_indices) / f.loop_total
        cen = smp(cu, cv)
        for li in f.loop_indices:
            vi = o.data.loops[li].vertex_index
            if vi in cand and (cen or smp(*uv[li].uv)):
                vis.add(vi)
    return vis, True

per_mesh, lowest_any = {}, None
for o in meshes:
    gi = {g.index: g.name for g in o.vertex_groups}
    foot_idx = {i for i, n in gi.items() if n in FOOT}
    mw = o.matrix_world
    az, foot = None, {}
    for v in o.data.vertices:
        z = (mw @ v.co).z
        az = z if az is None or z < az else az
        if foot_idx:
            tot = sum(g.weight for g in v.groups if g.group in gi and gi[g.group].startswith('MhBone_'))
            fw = sum(g.weight for g in v.groups if g.group in foot_idx)
            if tot > 0 and fw / tot >= FW:
                foot[v.index] = z
    vis, checked = visible_verts(o, set(foot)) if foot else (set(), False)
    fz = min((foot[i] for i in vis), default=None)
    hz = min((z for i, z in foot.items() if i not in vis), default=None)
    per_mesh[o.name] = {'lowest_vertex_z': round(az, 4) if az is not None else None,
                        'lowest_foot_vertex_z': round(fz, 4) if fz is not None else None,
                        'lowest_invisible_foot_vertex_z': round(hz, 4) if hz is not None else None,
                        'invisible_foot_vertices': len(foot) - len(vis),
                        'alpha_check': checked if foot else None,
                        'excluded': any(s in o.name for s in EXCL)}
    if az is not None and (lowest_any is None or az < lowest_any[0]):
        lowest_any = (az, o.name)

cand = sorted((v['lowest_foot_vertex_z'], n) for n, v in per_mesh.items()
              if v['lowest_foot_vertex_z'] is not None and not v['excluded'])
if not cand:
    raise RuntimeError('no foot-weighted vertices found (weights on MhBone_016/017/020/021 missing?)')
sole, sole_mesh = cand[0]
no_alpha = [n for n, v in per_mesh.items() if v['alpha_check'] is False and not v['excluded']]
# a sole mesh that could not be alpha-checked is worth a look (it may be an invisible tip)
suspect = sole_mesh in no_alpha
target_z0 = sole + GROUND - MARGIN
dist = z0 - sole           # ok: 0.9805-0.9885 m (0.9825 after a fix, 0.9865 when p2 grounded the soles themselves)
status = 'ok' if 0.9805 <= dist <= 0.9885 else ('floats' if dist < 0.9805 else 'sinks')
lift = target_z0 - z0
rep = {'source': Path(bpy.data.filepath).name, 'bone0_z': round(z0, 4), 'sole_z': round(sole, 4), 'sole_mesh': sole_mesh,
       'sole_below_bone0': round(z0 - sole, 4), 'expected_below_bone0': round(GROUND - MARGIN, 4),
       'status': status,                                              # ok | floats | sinks
       'float_mm': round((GROUND - (z0 - sole)) * 1000, 1),          # vs 0.9865: > 0 floats, < 0 sinks; 4.0 after a fix
       'lowest_vertex_any': {'z': round(lowest_any[0], 4), 'mesh': lowest_any[1]},
       'lift_m': round(lift, 4), 'suspect_outlier': suspect, 'no_alpha_check': no_alpha, 'excluded': EXCL, 'margin': MARGIN, 'meshes': per_mesh}

# weights on bone 0 would make those vertices jump when bone 0 moves
w0 = {}
for o in meshes:
    g = o.vertex_groups.get('MhBone_000')
    if g:
        n = sum(1 for v in o.data.vertices for e in v.groups if e.group == g.index and e.weight > 0)
        if n: w0[o.name] = n
rep['vertices_weighted_to_bone0'] = w0

if out_blend:
    if suspect and not EXCL and not FORCE:
        raise RuntimeError('the sole mesh has no texture to check visibility; look at it, then --exclude it or --force')
    if w0 and not FORCE:
        raise RuntimeError(f'vertices weighted to MhBone_000 {w0}: they would move with it; reweight first or --force')
    if status == 'ok' and not FORCE:
        print(f'P2_GROUND nothing to do: soles {dist:.4f} m below bone 0 (use --force to apply anyway)')
        rep['applied'] = False
    else:
        for c in b0.children:
            assert not c.use_connect, f'{c.name} is connected to MhBone_000'
        before = {b.name: (arm.matrix_world @ b.head_local).copy() for b in arm.data.bones}
        bpy.context.view_layer.objects.active = arm
        for o in bpy.context.view_layer.objects:
            o.select_set(o == arm)
        bpy.ops.object.mode_set(mode='EDIT')
        eb = arm.data.edit_bones['MhBone_000']
        dl = arm.matrix_world.inverted().to_3x3() @ Vector((0, 0, lift))
        eb.head += dl; eb.tail += dl
        bpy.ops.object.mode_set(mode='OBJECT')
        moved = [n for n, p in before.items() if ((arm.matrix_world @ arm.data.bones[n].head_local) - p).length > 1e-7]
        assert moved == ['MhBone_000'], moved
        z0n = (arm.matrix_world @ arm.data.bones['MhBone_000'].head_local).z
        rep.update({'applied': True, 'bone0_z_new': round(z0n, 4), 'sole_below_bone0_new': round(z0n - sole, 4),
                    'moved_bones': moved})
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), copy=True)

rep_path.parent.mkdir(parents=True, exist_ok=True)
rep_path.write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding='utf-8')
print('P2_GROUND', json.dumps({k: rep[k] for k in ('status', 'bone0_z', 'sole_z', 'sole_mesh', 'float_mm', 'lift_m',
                                                    'suspect_outlier', 'lowest_vertex_any')}, ensure_ascii=False),
      'applied' if rep.get('applied') else '')
