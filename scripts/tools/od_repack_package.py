r"""Make a new box package from an existing one when only materials/textures/README change (plain Python).

Spec (json):
{"src_zip": <old package zip>, "number": "067",            # new default armor number (folder/file names only)
 "mrl3": <new mrl3>,                                         # replaces every pl/f_equip/.../*.mrl3 (all parts share it)
 "tex_sources": {"pl\\alice\\rcp_": <dir>, ...},            # where pl\ textures the new mrl3 needs but the old zip
                                                             # lacks come from (longest prefix wins; same naming rule as
                                                             # od_assemble_package: file = <dir>/<prefix tail + rest>.tex)
 "replace_parts": {"body.mod3": <file>, ...},                 # optional: replace one part's file (<part><ext>), e.g. a
                                                             # re-exported body mod3 with a mesh piece deleted
 "replace_tex": {"pl\\alice\\alice_body": <file.tex>, ...},  # optional: replace a texture that the old zip
                                                             # already has (e.g. same name, new mips); must be referenced
 "readme": <README-说明.txt>, "stage": <new dir>, "zip": <new zip>}
Every other file is copied byte for byte (mod3, ctc, ccl, ev*, slinger). pl\ textures that no mrl3 in the new package
references any more are dropped and listed. Refuses to overwrite. Writes <zip stem>_package_report.json.
Usage: python -I od_repack_package.py <spec.json>"""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import od_mrl3_tool as M  # noqa: E402

spec = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
num = spec['number']; assert len(num) == 3 and num.isdigit()
stage, zpath = Path(spec['stage']), Path(spec['zip'])
if stage.exists() or zpath.exists():
    raise SystemExit(f'refusing to overwrite {stage} / {zpath}')
src = zipfile.ZipFile(spec['src_zip'])
new_mrl3 = Path(spec['mrl3']).read_bytes()
replace = {k: Path(v).read_bytes() for k, v in spec.get('replace_parts', {}).items()}
replaced = []
EQ = re.compile(r'(files/nativePC/pl/f_equip/)pl(\d{3})_0000/(helm|body|arm|wst|leg)/mod/f_\3\2_0000(\.\w+)$')
olds = {m.group(2) for n in src.namelist() if (m := EQ.match(n))}
if len(olds) != 1:
    raise SystemExit(f'expected one equipment number in the source zip, got {olds}')
files = {}
for n in src.namelist():
    if n.endswith('/'):
        continue
    m = EQ.match(n)
    if m:
        dst = f'{m.group(1)}pl{num}_0000/{m.group(3)}/mod/f_{m.group(3)}{num}_0000{m.group(4)}'
        key = m.group(3) + m.group(4)
        if key in replace:
            files[dst] = replace[key]; replaced.append(dst)
        else:
            files[dst] = new_mrl3 if m.group(4) == '.mrl3' else src.read(n)
    elif n.lower().startswith('readme'):
        continue
    else:
        files[n] = src.read(n)
# textures needed by all mrl3 in the new package
need = set()
for n, b in files.items():
    if n.endswith('.mrl3'):
        tmp = stage.parent / '_od_repack_tmp.mrl3'; tmp.parent.mkdir(parents=True, exist_ok=True); tmp.write_bytes(b)
        need |= {p for _, p in M.parse(tmp)['tex'] if p.lower().startswith('pl\\')}
        tmp.unlink()
want = {'files/nativePC/' + p.replace('\\', '/') + '.tex': p for p in need}
srcs = sorted(spec.get('tex_sources', {}).items(), key=lambda kv: -len(kv[0]))
added = []
for zn, p in sorted(want.items()):
    if zn in files:
        continue
    hit = next(((k, v) for k, v in srcs if p.startswith(k)), None)
    if not hit:
        raise SystemExit(f'texture {p} not in the source zip and no tex_sources entry')
    pre, d = hit
    tail = p[len(pre):]
    orig = (pre.rsplit('\\', 1)[-1] + tail) if not pre.endswith('\\') else tail
    f = Path(d) / f'{orig}.tex'
    if not f.exists():
        raise SystemExit(f'texture source missing for {p}: {f}')
    files[zn] = f.read_bytes(); added.append(zn)
replaced_tex = []
for p, f in spec.get('replace_tex', {}).items():
    zn = 'files/nativePC/' + p.replace('\\', '/') + '.tex'
    if zn not in want:
        raise SystemExit(f'replace_tex {p} is not referenced by the new mrl3')
    files[zn] = Path(f).read_bytes(); replaced_tex.append(zn)
if set(replace) - {d.rsplit('/', 1)[1].replace(f'{num}_0000', '').replace('f_', '') for d in replaced}:
    raise SystemExit(f'replace_parts not all used: {sorted(replace)} vs {replaced}')
dropped = sorted(n for n in files if n.startswith('files/nativePC/pl/') and '/f_equip/' not in n
                 and n.endswith('.tex') and n not in want)
for n in dropped:
    del files[n]
files['README-说明.txt'] = Path(spec['readme']).read_bytes()
for n, b in files.items():
    d = stage / n; d.parent.mkdir(parents=True, exist_ok=True); d.write_bytes(b)
with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for p in sorted(stage.rglob('*')):
        if p.is_file():
            z.write(p, p.relative_to(stage).as_posix())
rep = {'spec': sys.argv[1], 'src_zip': spec['src_zip'], 'old_number': olds.pop(), 'number': num, 'zip': str(zpath),
       'zip_size': zpath.stat().st_size, 'sha256': hashlib.sha256(zpath.read_bytes()).hexdigest(),
       'added_textures': added, 'dropped_textures': dropped, 'replaced_parts': replaced, 'replaced_textures': replaced_tex,
       'files': {p.relative_to(stage).as_posix(): p.stat().st_size for p in sorted(stage.rglob('*')) if p.is_file()}}
json.dump(rep, open(stage.parent / (zpath.stem + '_package_report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('OD_REPACK', len(rep['files']), 'files', rep['zip_size'], 'bytes', rep['sha256'][:16], 'added', len(added), 'dropped', dropped, 'replaced', replaced, 'replaced_tex', replaced_tex)
