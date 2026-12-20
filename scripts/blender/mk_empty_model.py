r"""Blender 4.5 + MHW Model Editor: build a five-part EMPTY female armour set from the vanilla female skeleton.

What it makes (no third-party mod files are used; the only input is the user's own vanilla game files):
  * skeleton = union of the "core" bones of vanilla female armour pl001/pl002/pl003 (helm, body, arm, wst, leg).
    Core = ids < 150 and 247-254. 150-177 are per-armour physics bones (positions differ between armours) and are
    left out. Bones present in several files keep the position of the first file in INPUT ORDER (pl001 first), so the
    skirt helper bones 064-069 / 100 come from pl001.
  * every part (helm/body/arm/wst/leg) = that skeleton + one 0.5 mm triangle weighted 100 % to MhBone_001,
    + two dummy physics bones with a 2-node chain (no collision) and an empty 16-byte ccl, so the replaced armour's
    own ctc is never read. Dummy ids: helm 456-457, arm 450-451, wst 452-453, leg 454-455, body 458-459.
  * body.mrl3 = only the material the triangle uses, cut from vanilla f_body001_0000.mrl3, with its pl\f_equip\pl001
    textures re-pointed to the game's own Assets\default_tex\null_* files (so no file names an armour number).
  * skeleton_reference.json = world positions of every core bone (used by p7_sync_arm_bones.py) + arm segment lengths.
Nothing inside the files carries an armour number. The ev files (evhl/evbd/evam) are made by tools/mk_ev_files.py.

Usage:
  blender -b --python mk_empty_model.py -- <vanilla_root> <out_dir>
    vanilla_root: folder that contains pl/f_equip/pl001_0000/... (extract with tools/nochunk_extract.ps1, see
                  references/00_环境与原版文件.md)
    out_dir:      new folder (refuses to overwrite); gets helm/body/arm/wst/leg .mod3/.ctc/.ccl, body.mrl3,
                  skeleton_reference.json, empty_model_report.json
"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, math, contextlib, io
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import od_mrl3_tool
import bpy, bmesh
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index('--') + 1:]
root, out = Path(args[0]), Path(args[1])
if out.exists():
    raise SystemExit(f'refusing to overwrite {out}')
out.mkdir(parents=True)
EQ = root / 'pl' / 'f_equip'
PARTS = ('helm', 'body', 'arm', 'wst', 'leg')
INPUTS = [EQ / f'pl{n}_0000' / p / 'mod' / f'f_{p}{n}_0000.mod3' for n in ('001', '002', '003')
          for p in ('body', 'helm', 'arm', 'wst', 'leg')]
missing = [str(p) for p in INPUTS if not p.exists()]
if missing:
    raise SystemExit('vanilla files missing (extract them first):\n' + '\n'.join(missing))
core = lambda i: i < 150 or 247 <= i <= 254
fctc = next(m for n, m in sys.modules.items() if n.endswith('modules.ctc.file_ctc'))
fccl = next(m for n, m in sys.modules.items() if n.endswith('modules.ccl.file_ccl'))


def imp(p, armature_only, clear):
    before = set(bpy.data.objects)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(p), directory=str(p.parent), files=[{'name': p.name}],
            loadMaterials=False, loadMrl3Data=False, loadPhysics=False, importAllLODs=False, clearScene=clear,
            importArmatureOnly=armature_only)
    if 'FINISHED' not in r:
        raise RuntimeError(f'import failed: {p}')
    return [o for o in bpy.data.objects if o not in before]


# ---------- 1. base = vanilla body001 (keeps the collection header and a real mesh for its custom props) ----------
bpy.ops.wm.read_homefile(use_empty=True)
sc = bpy.context.scene
new = imp(INPUTS[0], False, True)
A = next(o for o in new if o.type == 'ARMATURE')
col = A.users_collection[0]
src_mesh = min((o for o in new if o.type == 'MESH'), key=lambda o: len(o.data.vertices))
assert A.matrix_world == Matrix.Identity(4)

# ---------- 2. collect bones of all inputs ----------
info = {}      # name -> dict(matrix, length, parent, props, src)
for p in INPUTS:
    objs = [A, src_mesh] if p == INPUTS[0] else imp(p, True, False)
    a = next(o for o in objs if o.type == 'ARMATURE')
    for b in a.data.bones:
        i = int(b.name[7:])
        if not core(i):
            continue
        rec = info.get(b.name)
        par = b.parent.name if b.parent else None
        if rec is None:
            info[b.name] = {'matrix': (a.matrix_world @ b.matrix_local).copy(), 'length': b.length, 'parent': par,
                            'props': {k: b[k] for k in b.keys()}, 'src': p.name}
        elif rec['parent'] is None and par is not None:
            rec['parent'] = par          # helm/arm files list 002 without its parent 001
    if p != INPUTS[0]:
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)

# ---------- 3. complete the base armature ----------
bpy.context.view_layer.objects.active = A
for o in bpy.context.view_layer.objects:
    o.select_set(o == A)
bpy.ops.object.mode_set(mode='EDIT')
eb = A.data.edit_bones
removed = [b.name for b in eb if not core(int(b.name[7:]))]
for n in removed:
    eb.remove(eb[n])
added = []
pending = [n for n in info if n not in eb]
while pending:
    progress = False
    for n in list(pending):
        par = info[n]['parent']
        if par is not None and par not in eb:
            continue
        b = eb.new(n)
        b.matrix = info[n]['matrix']
        b.length = info[n]['length']
        if par:
            b.parent = eb[par]
        b.use_connect = False
        pending.remove(n); added.append(n); progress = True
    if not progress:
        raise RuntimeError(f'unresolvable parents: {pending}')
for n, rec in info.items():          # fix parents of base bones that were None in body001 but known elsewhere
    if eb[n].parent is None and rec['parent'] and n != 'MhBone_000':
        eb[n].parent = eb[rec['parent']]
bpy.ops.object.mode_set(mode='OBJECT')
for n in added:
    for k, v in info[n]['props'].items():
        A.data.bones[n][k] = v
ids = sorted(int(b.name[7:]) for b in A.data.bones)
assert len(ids) <= 255
W = {int(b.name[7:]): (A.matrix_world @ b.head_local).copy() for b in A.data.bones}

# ---------- 4. parts ----------
def export(collection, path):
    sc.mhw_mod3_toolpanel.exportMod3Collection = collection
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = bpy.ops.mhw_mod3.export_mhw_mod3('EXEC_DEFAULT', filepath=str(path))
    if 'FINISHED' not in r:
        print(buf.getvalue()[-3000:])
        raise RuntimeError(f'export failed: {path}')
    return path.stat().st_size


R_REF = A.data.bones['MhBone_004'].matrix_local.to_3x3().copy()
DUMMY = {'helm': (456, 457), 'body': (458, 459), 'arm': (450, 451), 'wst': (452, 453), 'leg': (454, 455)}
root_w = W[1]
rep = {'inputs': [p.relative_to(root).as_posix() for p in INPUTS], 'bones': len(ids), 'bone_ids': ids,
       'removed_from_body001': removed, 'added': {n: info[n]['src'] for n in added}, 'parts': {}}
for part in PARTS:
    pc = bpy.data.collections.new(f'f_{part}_empty.mod3')
    sc.collection.children.link(pc)
    for k in col.keys():
        pc[k] = col[k]
    a2 = A.copy(); a2.data = A.data.copy(); a2.name = f'{part}_armature'
    pc.objects.link(a2)
    bpy.context.view_layer.objects.active = a2
    for o in bpy.context.view_layer.objects:
        o.select_set(o == a2)
    bpy.ops.object.mode_set(mode='EDIT')
    e2 = a2.data.edit_bones
    prev = e2['MhBone_001']
    for k, bid in enumerate(DUMMY[part]):
        b = e2.new(f'MhBone_{bid:03d}')
        b.matrix = Matrix.Translation(root_w - Vector((0, 0, 0.05 * k))) @ R_REF.to_4x4()
        b.length = 0.02
        b.parent = prev; b.use_connect = False
        prev = b
    bpy.ops.object.mode_set(mode='OBJECT')
    for bid in DUMMY[part]:
        b = a2.data.bones[f'MhBone_{bid:03d}']
        b['Mod3_Bone_Unkn'] = 0.0
        b['Mod3_Bone_Symmetry'] = f'MhBone_{bid:03d}'
    m = src_mesh.copy(); m.data = src_mesh.data.copy()
    m.name = src_mesh.name
    pc.objects.link(m)
    bm = bmesh.new(); bm.from_mesh(m.data)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.faces.ensure_lookup_table()
    keep = bm.faces[0]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f is not keep], context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    local_root = m.matrix_world.inverted() @ root_w
    for i, v in enumerate(bm.verts):
        v.co = local_root + Vector(((0.0005, 0, 0), (0, 0.0005, 0), (0, 0, 0.0005))[i % 3])
    bm.to_mesh(m.data); bm.free()
    m.vertex_groups.clear()
    g = m.vertex_groups.new(name='MhBone_001')
    g.add([v.index for v in m.data.vertices], 1.0, 'REPLACE')
    m.parent = a2
    for md in m.modifiers:
        if md.type == 'ARMATURE':
            md.object = a2
    size = export(pc, out / f'{part}.mod3')
    ctc = fctc.CTCFile(); ctc.Header.Unkn1, ctc.Header.Unkn2 = 0, 1000
    ch = fctc.Chain(); ch.NodeCount = 2
    ch.CollisionAttrFlag.asInt32 = 0; ch.ChainAttrFlag.asInt32 = 39
    ch.Gravity = [0.0, -600.0, 0.0]
    ch.Damping, ch.TransForceCoef, ch.SpringCoef, ch.WindRate = 0.4, 0.3, 0.05, 0.2
    ch.LimitForce, ch.FrictionCoef, ch.ReflectCoef, ch.WindLimit = 100.0, 0.0, 0.1, -1
    ctc.ChainList.append(ch)
    down = Matrix(((0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))).transposed()
    for k, bid in enumerate(DUMMY[part]):
        nd = fctc.Node(); nd.IsParent = 1 if k == 0 else 0; nd.BoneFunctionID = bid
        nd.BoneColRadius, nd.AngleLimitRadius, nd.WidthRate, nd.Mass, nd.ElasticCoef = 3.0, math.pi / 4, 1.0, 1.0, 1.0
        M4 = down if k == 0 else Matrix.Identity(4)
        nd.NodeMatrix.matrix = [[float(M4[r][q]) for q in range(4)] for r in range(4)]
        ctc.NodeList.append(nd)
    ctc.Header.ChainCount, ctc.Header.NodeCount = 1, 2
    fctc.writeCTCFile(ctc, str(out / f'{part}.ctc'))
    ccl = fccl.CCLFile(); ccl.Header.ColCount = 0; ccl.Header.ColTotalOffset = 0
    with open(out / f'{part}.ccl', 'wb') as f:
        ccl.write(f)
    rep['parts'][part] = {'mod3_size': size, 'bones': len(a2.data.bones), 'dummy_bones': list(DUMMY[part]),
                          'verts': len(m.data.vertices)}
rep['material'] = src_mesh.name.split('__', 1)[-1]
P = 'pl\\f_equip\\pl001_0000\\body\\mod\\f_body001_0000_'
od_mrl3_tool.merge(out / 'body.mrl3', {
    'inputs': [{'mrl3': str(EQ / 'pl001_0000' / 'body' / 'mod' / 'f_body001_0000.mrl3'), 'materials': [rep['material']]}],
    'path_replace': [[P + 'BML', 'Assets\\default_tex\\null_black'], [P + 'NM', 'Assets\\default_tex\\null_NM'],
                     [P + 'RMT', 'Assets\\default_tex\\null_RMT'], [P + 'CMM', 'Assets\\default_tex\\null_black']]})
bad = [t for _, t in od_mrl3_tool.parse(out / 'body.mrl3')['tex'] if not t.startswith('Assets\\')]
assert not bad, bad

# ---------- 5. reference data ----------
seg = lambda a, b: round((W[a] - W[b]).length * 1000, 1)
ref = {'source': 'vanilla female armour pl001/002/003 core skeleton (mk_empty_model.py)',
       'frame': 'Blender world, metres; vanilla bind pose (pelvis 013 at origin, arms horizontal)',
       'bones': {str(i): [round(c, 6) for c in W[i]] for i in ids},
       'arm_segments_mm': {'L': [seg(6, 5), seg(7, 6), seg(8, 7)], 'R': [seg(10, 9), seg(11, 10), seg(12, 11)]},
       'leg_hip_to_ankle_mm': {'L': seg(16, 14), 'R': seg(20, 18)}}
json.dump(ref, open(out / 'skeleton_reference.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
rep['arm_segments_mm'] = ref['arm_segments_mm']

# ---------- 6. read back ----------
for part in PARTS:
    objs = imp(out / f'{part}.mod3', False, True)
    a = next(o for o in objs if o.type == 'ARMATURE')
    ms = [o for o in objs if o.type == 'MESH']
    err = max((a.matrix_world @ a.data.bones[f'MhBone_{i:03d}'].head_local - W[i]).length for i in ids)
    rep['parts'][part].update({'readback_bones': len(a.data.bones), 'readback_verts': sum(len(o.data.vertices) for o in ms),
                               'readback_max_bone_err_m': err})
    assert len(a.data.bones) == len(ids) + 2 and err < 1e-5, (part, len(a.data.bones), err)
json.dump(rep, open(out / 'empty_model_report.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('EMPTY_MODEL', json.dumps({'bones': rep['bones'], 'arm': rep['arm_segments_mm'],
                                 'parts': {k: (v['readback_bones'], v['readback_verts']) for k, v in rep['parts'].items()}}))
