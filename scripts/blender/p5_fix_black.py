"""Phase 5 fix for the black areas seen in game (Blender 4.5 + MHW Model Editor).
1. Back-side copies: KK makes some meshes double-sided by duplicating every face with reversed winding but the SAME
   (outward) vertex normals, at exactly the same position (case A's pantyhose: 4528 + 4528 faces). Our mrl3 uses
   surfaceCoef [0,225] = no backface culling, so MHW draws both; the reversed copy is seen from behind, its normal gets
   flipped inward for lighting, it shades dark and z-fights with the real layer -> black legs.
   Rule: of an exactly coincident pair of opposite faces, delete the one whose winding disagrees with its own vertex
   normals. Deleted in edit mode so custom normals survive.
2. Vertex colours -> white (1,1,1,1), as on the meshes of working community body mods (KK leftovers: skin was (0.1,0,0,1), most 0).
3. (--mrl3 in out) alphaCoef -> [0,112,4,4] on every material, a value used by working community character mods on face/hair/body (works in
   game). Ezekial711 wiki: the first byte is the cut-off, near 0 = alpha 0 becomes transparent; the PL_Mt template
   had 128, which keeps alpha 0 solid -> the black boxes around the eyes.
Usage: blender -b <p4.blend> --python p5_fix_black.py -- <out.blend> <report.json> [--mrl3 <in.mrl3> <out.mrl3>]"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, os
from pathlib import Path
import bpy, bmesh
from mathutils.kdtree import KDTree

a = sys.argv[sys.argv.index('--') + 1:]
out_blend, out_rep = Path(a[0]), Path(a[1])
mrl3_io = (Path(a[a.index('--mrl3') + 1]), Path(a[a.index('--mrl3') + 2])) if '--mrl3' in a else None
for p in [out_blend] + ([mrl3_io[1]] if mrl3_io else []):
    if p.exists() and not os.environ.get('P5_OVERWRITE'):
        raise RuntimeError(f'Refusing to overwrite {p}')
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
col = arm.users_collection[0]
rep = {'source': bpy.data.filepath, 'meshes': {}}

for o in sorted((o for o in col.objects if o.type == 'MESH'), key=lambda o: o.name):
    me = o.data
    cn = me.corner_normals
    disagree = []
    for p in me.polygons:
        s = sum(cn[li].vector.dot(p.normal) for li in p.loop_indices)
        disagree.append(s < 0)
    key = lambda p: tuple(sorted((round(me.vertices[v].co.x, 6), round(me.vertices[v].co.y, 6), round(me.vertices[v].co.z, 6)) for v in p.vertices))
    kd = KDTree(len(me.polygons))
    for p in me.polygons:
        kd.insert(p.center, p.index)
    kd.balance()
    doomed = set()
    pairs = 0
    for p in me.polygons:
        for co, j, d in kd.find_range(p.center, 1e-6):
            if j <= p.index:
                continue
            q = me.polygons[j]
            if p.normal.dot(q.normal) < -0.99 and key(p) == key(q):
                pairs += 1
                if disagree[p.index] != disagree[q.index]:
                    doomed.add(p.index if disagree[p.index] else q.index)
    info = {'faces_before': len(me.polygons), 'coincident_opposite_pairs': pairs, 'deleted_backside_copies': len(doomed)}
    if doomed:
        for p in me.polygons:
            p.select = p.index in doomed
        bpy.context.view_layer.objects.active = o
        for x in bpy.context.view_layer.objects:
            x.select_set(x == o)
        bpy.ops.object.mode_set(mode='EDIT')
        bm = bmesh.from_edit_mesh(o.data)          # edit-mode bmesh keeps the custom normals layer
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i in sorted(doomed)], context='FACES_ONLY')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        bmesh.update_edit_mesh(o.data)
        bpy.ops.object.mode_set(mode='OBJECT')
        me = o.data
        bad = 0
        for p in me.polygons:
            if sum(me.corner_normals[li].vector.dot(p.normal) for li in p.loop_indices) < 0:
                bad += 1
        info.update({'faces_after': len(me.polygons), 'faces_disagreeing_after': bad})
    for c in me.color_attributes:
        for d in c.data:
            d.color = (1.0, 1.0, 1.0, 1.0)
    info['color_attributes_set_white'] = [c.name for c in me.color_attributes]
    rep['meshes'][o.name] = info

if mrl3_io:
    # patch the 4 alphaCoef bytes in place (the addon's read/write round trip drops data: 14640 -> 9744 bytes).
    # layout (file_mrl3.py): header uint32 magic, uint32 version, uint64 time, uint32 matCount, uint32 texCount,
    # uint64 texOffset, uint64 matOffset; material entry 56 bytes, alphaCoef at +24 (after typeID, nameHash, mmtr,
    # shader, blockSize, surfaceCoef[2], resourceCount u16).
    import struct
    buf = bytearray(mrl3_io[0].read_bytes())
    assert struct.unpack_from('<I', buf, 0)[0] == 5001805
    n_mat = struct.unpack_from('<I', buf, 16)[0]
    mat_off = struct.unpack_from('<Q', buf, 32)[0]
    before, surf = [], []
    for k in range(n_mat):
        o_ = mat_off + 56 * k
        before.append(list(buf[o_ + 24:o_ + 28])); surf.append(list(buf[o_ + 20:o_ + 22]))
        buf[o_ + 24:o_ + 28] = bytes((0, 112, 4, 4))
    mrl3_io[1].write_bytes(bytes(buf))
    diff = [i for i, (x, y) in enumerate(zip(mrl3_io[0].read_bytes(), buf)) if x != y]
    rep['mrl3'] = {'in': str(mrl3_io[0]), 'out': str(mrl3_io[1]), 'materials': n_mat, 'alpha_before': before,
                   'surface': surf, 'bytes_changed': len(diff), 'size': len(buf)}

bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
json.dump(rep, open(out_rep, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('P5_FIX', json.dumps(rep, ensure_ascii=False))
