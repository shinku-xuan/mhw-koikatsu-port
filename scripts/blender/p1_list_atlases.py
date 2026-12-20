"""Stage 1, step 5 helper (Blender 4.5): list the atlas materials of the KKBP FBX so character.json can be written.

For every material of the FBX meshes: faces using it, which fbx_textures image it reads (<stem> main.light.png, stem =
material name without " Atlas" / " Atlas Blended"), image size, opaque fraction (alpha > 127) and an md5 of the image.
Materials whose images are byte-identical are grouped ("same_image_as"): give the second one "alias": true (or drop it
when it has no faces). Materials with 0 faces after kkbp_mhwprep_v2 (teeth/tongue were deleted there) go into "drop".
Also writes <out_dir>/atlas_sheet.png: a labelled 256 px thumbnail of every distinct atlas (alpha shown on grey), so
you can see which atlas holds the face, skin, eyes, hair and each outfit layer, and pick the short names.
Usage: blender -b --python p1_list_atlases.py -- <char.fbx> <fbx_textures dir> <out_dir>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, sys, json, hashlib
from pathlib import Path
import numpy as np

fbx, tex_dir, out = (Path(p).resolve() for p in sys.argv[sys.argv.index('--') + 1:])
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(fbx))

faces = {}
for o in (o for o in bpy.data.objects if o.type == 'MESH'):
    names = [s.material.name if s.material else None for s in o.material_slots]
    cnt = np.zeros(len(names), int)
    for p in o.data.polygons:
        cnt[p.material_index] += 1
    for n, c in zip(names, cnt):
        if n:
            base = n.split('.')[0] if n[-4:-3] == '.' and n[-3:].isdigit() else n
            f = faces.setdefault(base, {'faces': 0, 'meshes': []})
            f['faces'] += int(c); f['meshes'].append(o.name)

rows, by_md5, thumbs = {}, {}, []
for mat in sorted(faces):
    stem = mat.replace(' Atlas Blended', '').replace(' Atlas', '')
    png = tex_dir / f'{stem} main.light.png'
    r = {'faces': faces[mat]['faces'], 'meshes': sorted(set(faces[mat]['meshes'])), 'texture': png.name}
    if png.exists():
        md5 = hashlib.md5(png.read_bytes()).hexdigest()
        img = bpy.data.images.load(str(png)); w, h = img.size
        px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px)
        r.update({'size': [w, h], 'opaque_fraction': round(float((px[3::4] > 0.5).mean()), 3), 'md5': md5[:12]})
        if md5 in by_md5:
            r['same_image_as'] = by_md5[md5]
        else:
            by_md5[md5] = mat
            img.scale(256, 256); t = np.empty(256 * 256 * 4, np.float32); img.pixels.foreach_get(t)
            t = t.reshape(256, 256, 4); a = t[..., 3:4]
            thumbs.append((mat, t[..., :3] * a + 0.5 * (1 - a)))
        bpy.data.images.remove(img)
    else:
        r['texture'] += ' (MISSING)'
    rows[mat] = r

# contact sheet: 4 columns, label = index (the index -> material table is printed and saved)
cols = 4; n = len(thumbs); rws = (n + cols - 1) // cols
sheet = np.ones((rws * 272, cols * 260, 4), np.float32)
for i, (mat, t) in enumerate(thumbs):
    r, c = divmod(i, cols); y0 = (rws - 1 - r) * 272; x0 = c * 260
    sheet[y0:y0 + 256, x0 + 2:x0 + 258, :3] = t
    # index marker: i+1 small dark squares along the top edge
    for k in range(i + 1):
        sheet[y0 + 258:y0 + 268, x0 + 4 + k * 12:x0 + 14 + k * 12, :3] = 0.1
    rows[mat]['sheet_index'] = i + 1
im = bpy.data.images.new('sheet', cols * 260, rws * 272, alpha=True)
im.pixels.foreach_set(sheet.ravel()); im.filepath_raw = str(out / 'atlas_sheet.png'); im.file_format = 'PNG'; im.save()
(out / 'atlases.json').write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding='utf-8')
for mat, r in rows.items():
    print('ATLAS', r.get('sheet_index', '-'), mat, 'faces', r['faces'], r.get('size'), 'opaque', r.get('opaque_fraction'),
          ('same_image_as ' + r['same_image_as']) if 'same_image_as' in r else '')
print('SHEET', out / 'atlas_sheet.png', '(markers above each thumbnail = sheet_index)')
