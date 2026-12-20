"""Make an invisible slinger + clutch claw under a new slinger ID, so one armor can hide its slinger
without touching the global wp/slg files (the box's "Hidden Slinger and Ammo" only replaces slgXXX_0000.mod3,
leaves *_claw.mod3, and its replacement mesh is a ~25 cm tube that relies on thick vanilla forearms to cover it).

Every mesh of the vanilla slinger / claw is reduced to one 0.01 mm triangle (skeleton, materials and weights kept),
mrl3 is copied byte for byte (texture paths keep pointing at the vanilla slinger in the chunks).
The armor's evam (arm/mod/*.evam, u32 at 0x10 = slinger ID) must then point at <new_id>.

Usage: blender -b --python p8_make_hidden_slinger.py -- <vanilla_root> <src_id> <out_nativePC> <new_id>
  vanilla_root : folder containing wp/slg/slg<src>_0000/mod/ (extract with tools/nochunk_extract.ps1)
  e.g. ... -- vanilla/ 26 Output/Alice/v1/nativePC 251   (vanilla/ = extracted wp/slg/slg026_0000)
"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json, shutil, contextlib, io, struct
from pathlib import Path
import bpy, bmesh
from mathutils import Vector

a = sys.argv[sys.argv.index('--') + 1:]
root, src, out, new = Path(a[0]).resolve(), int(a[1]), Path(a[2]).resolve(), int(a[3])
sname, nname = f'slg{src:03d}_0000', f'slg{new:03d}_0000'
sdir = root / 'wp' / 'slg' / sname / 'mod'
odir = out / 'wp' / 'slg' / nname / 'mod'
odir.mkdir(parents=True, exist_ok=True)

rep = {'src': str(sdir), 'out': str(odir), 'files': {}}

for suffix in ('', '_claw'):
    srcf = sdir / f'{sname}{suffix}.mod3'
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mhw_mod3.import_mhw_mod3(filepath=str(srcf), directory=str(srcf.parent), files=[{'name': srcf.name}],
                                     loadMaterials=False, loadMrl3Data=False, loadPhysics=False,
                                     importAllLODs=False, clearScene=True)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    col = arm.users_collection[0]
    meshes = [o for o in col.objects if o.type == 'MESH']
    info = {'meshes': len(meshes), 'verts_before': sum(len(o.data.vertices) for o in meshes), 'bones': len(arm.data.bones)}
    for o in meshes:
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.faces.ensure_lookup_table()
        keep = bm.faces[0]
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f is not keep], context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        bm.verts.ensure_lookup_table()
        c = bm.verts[0].co.copy()
        for i, v in enumerate(bm.verts):
            v.co = c + Vector(((0, 0, 0), (1e-5, 0, 0), (0, 1e-5, 0))[i % 3])
        bm.to_mesh(o.data); bm.free()
    info['verts_after'] = sum(len(o.data.vertices) for o in meshes)
    dst = odir / f'{nname}{suffix}.mod3'
    if dst.exists():
        raise SystemExit(f'refusing to overwrite {dst}')
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = bpy.ops.mhw_mod3.export_mhw_mod3('EXEC_DEFAULT', filepath=str(dst))
    if 'FINISHED' not in r:
        print(buf.getvalue()[-3000:]); raise RuntimeError(f'export failed {dst}')
    info['size'] = dst.stat().st_size
    rep['files'][dst.name] = info
    mrl = sdir / f'{sname}{suffix}.mrl3'
    shutil.copyfile(mrl, odir / f'{nname}{suffix}.mrl3')
    rep['files'][f'{nname}{suffix}.mrl3'] = {'copied_from': str(mrl), 'size': mrl.stat().st_size}

json.dump(rep, open(out.parent / f'hidden_{nname}_report.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('HIDDEN_SLINGER', json.dumps(rep, ensure_ascii=False))
