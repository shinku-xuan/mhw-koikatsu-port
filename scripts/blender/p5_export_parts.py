"""Phase 5 (Blender 4.5 + MHW Model Editor): export every mod3/ctc/ccl that the box package needs from a p4 blend.
The p4 blend is NOT saved; all work happens in memory.
Writes to <out_dir>:
  body.mod3                                   - the character (the version's body ctc/ccl are copied by the assembler)
  helm/arm/wst/leg .mod3/.ctc/.ccl         - placeholders: same non-physics skeleton as the body (bone positions
                                                identical, so the merged skeleton does not fight), one 0.5 mm triangle
                                                weighted to bone 1, two free-hanging dummy bones with a 2-node chain
                                                (no collision, nothing weighted) and an empty ccl (16 bytes, 0 colliders)
  parts_report.json
Usage: blender -b <p4/p7/p10.blend> --python p5_export_parts.py -- <out_dir> <character.json>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, math, contextlib, io
from pathlib import Path
import bpy, bmesh
from mathutils import Matrix, Vector

_a = sys.argv[sys.argv.index('--') + 1:]
out = Path(_a[0])
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import kkport_character
CH = kkport_character.load(_a[1])
out.mkdir(parents=True, exist_ok=True)
fctc = next(m for n, m in sys.modules.items() if n.endswith('modules.ctc.file_ctc'))
fccl = next(m for n, m in sys.modules.items() if n.endswith('modules.ccl.file_ccl'))
sc = bpy.context.scene
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
col = arm.users_collection[0]
rep = {'blend': bpy.data.filepath, 'armature': arm.name, 'collection': col.name, 'collection_props': list(col.keys())}


def export(collection, path):
    sc.mhw_mod3_toolpanel.exportMod3Collection = collection
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = bpy.ops.mhw_mod3.export_mhw_mod3('EXEC_DEFAULT', filepath=str(path))
    if 'FINISHED' not in r:
        print(buf.getvalue()[-3000:])
        raise RuntimeError(f'export failed: {path}')
    return path.stat().st_size


rep['body'] = {'size': export(col, out / 'body.mod3'),
               'meshes': sum(o.type == 'MESH' for o in col.objects), 'bones': len(arm.data.bones)}

# ---------- placeholders ----------
R_REF = arm.data.bones['MhBone_004'].matrix_local.to_3x3().copy()
skin_src = min((o for o in col.objects if o.type == 'MESH' and o.name.endswith('__' + CH['skin'])), key=lambda o: len(o.data.vertices))
DUMMY = {'helm': (456, 457), 'arm': (450, 451), 'wst': (452, 453), 'leg': (454, 455)}
for part, ids in DUMMY.items():
    pc = bpy.data.collections.new(f"f_{part}_{CH['prefix']}_placeholder.mod3")
    sc.collection.children.link(pc)
    for k in col.keys():
        pc[k] = col[k]
    a2 = arm.copy(); a2.data = arm.data.copy(); a2.name = f'{part}_armature'
    pc.objects.link(a2)
    bpy.context.view_layer.objects.active = a2
    for o in bpy.context.view_layer.objects:
        o.select_set(o == a2)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = a2.data.edit_bones
    for b in [b for b in eb if int(b.name[7:]) >= 300]:
        eb.remove(b)
    inv = a2.matrix_world.inverted()
    root_w = a2.matrix_world @ a2.data.bones['MhBone_001'].head_local
    prev = eb['MhBone_001']
    for k, bid in enumerate(ids):
        b = eb.new(f'MhBone_{bid:03d}')
        b.matrix = Matrix.Translation(inv @ (root_w - Vector((0, 0, 0.05 * k)))) @ R_REF.to_4x4()
        b.length = 0.02
        b.parent = prev; b.use_connect = False
        prev = b
    bpy.ops.object.mode_set(mode='OBJECT')
    for bid in ids:
        b = a2.data.bones[f'MhBone_{bid:03d}']
        b['Mod3_Bone_Unkn'] = 0.0
        b['Mod3_Bone_Symmetry'] = f'MhBone_{bid:03d}'
    # one tiny triangle, keeps the mesh/material custom props of a real body mesh
    m = skin_src.copy(); m.data = skin_src.data.copy()
    m.name = 'Group_0_Sub_0__' + CH['skin']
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
    # ctc: one 2-node chain on the dummy bones, no collision
    ctc = fctc.CTCFile(); ctc.Header.Unkn1, ctc.Header.Unkn2 = 0, 1000
    ch = fctc.Chain(); ch.NodeCount = 2
    ch.CollisionAttrFlag.asInt32 = 0; ch.ChainAttrFlag.asInt32 = 39
    ch.Gravity = [0.0, -600.0, 0.0]
    ch.Damping, ch.TransForceCoef, ch.SpringCoef, ch.WindRate = 0.4, 0.3, 0.05, 0.2
    ch.LimitForce, ch.FrictionCoef, ch.ReflectCoef, ch.WindLimit = 100.0, 0.0, 0.1, -1
    ctc.ChainList.append(ch)
    # same convention as p4 (verified against working community mods): R maps +X to the direction to the next node in game space,
    # here straight down (0,-1,0) -> R = [[0,1,0],[-1,0,0],[0,0,1]], stored transposed
    down = Matrix(((0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))).transposed()
    for k, bid in enumerate(ids):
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
    rep[part] = {'size': size, 'bones': len(a2.data.bones), 'max_bone': max(int(b.name[7:]) for b in a2.data.bones),
                 'dummy_bones': list(ids), 'verts': len(m.data.vertices),
                 'bone_pos_err': max((a2.data.bones[b.name].head_local - arm.data.bones[b.name].head_local).length
                                     for b in a2.data.bones if int(b.name[7:]) < 300)}
json.dump(rep, open(out / 'parts_report.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('P5_PARTS', json.dumps(rep, ensure_ascii=False))
