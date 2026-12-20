"""Assemble a 狩技MOD盒子 package (plain Python). Spec-driven (json, template: templates/package_spec_TEMPLATE.json):
{"number": "067", "parts_dir": ..., "mrl3": ..., "body_ctc": ..., "body_ccl": ..., "ev_dir": <output of mk_ev_files.py>,
 "tex_sources": {"pl\\\\alice\\\\alice_meta_": dir, "pl\\\\alice\\\\": dir2},   # longest prefix wins;
                                         file = <dir>/<original file name>.tex, original name = path tail (+ prefix tail)
 "slinger_nativePC": dir | "show", "readme": file, "stage": dir, "zip": file}
Every texture path in the mrl3 that starts with pl\\ is resolved and copied (missing -> error); game default textures
(Assets\\...) are not copied. helm gets ev_dir/std.evhl, body ev_dir/std.evbd, arm ev_dir/std.evam (u32 @0x10
rewritten to the bundled transparent slinger; "show" keeps the id written by mk_ev_files.py). Nothing inside the equipment files carries the armor number.
Usage: python -I kk_assemble_package.py <spec.json>"""
import sys, json, shutil, hashlib, zipfile, struct, re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import od_mrl3_tool as M

spec = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
num = spec['number']; assert len(num) == 3 and num.isdigit()
stage, zpath = Path(spec['stage']), Path(spec['zip'])
if stage.exists() or zpath.exists():
    raise SystemExit(f'refusing to overwrite {stage} / {zpath}')
EV = Path(spec['ev_dir'])
STD = {'evhl': (EV / 'std.evhl',), 'evbd': (EV / 'std.evbd',), 'evam': (EV / 'std.evam',)}
for k, (p,) in STD.items():
    if not p.exists():
        raise SystemExit(f'{p} missing: run tools/mk_ev_files.py first')
parts, mrl3 = Path(spec['parts_dir']), Path(spec['mrl3'])
files = stage / 'files' / 'nativePC'
eq = files / 'pl' / 'f_equip' / f'pl{num}_0000'
plan = []
for part in ('helm', 'body', 'arm', 'wst', 'leg'):
    d = eq / part / 'mod'; stem = f'f_{part}{num}_0000'
    plan.append((parts / f'{part}.mod3', d / f'{stem}.mod3'))
    plan.append((mrl3, d / f'{stem}.mrl3'))
    if part == 'body':
        plan += [(Path(spec['body_ctc']), d / f'{stem}.ctc'), (Path(spec['body_ccl']), d / f'{stem}.ccl')]
    else:
        plan += [(parts / f'{part}.ctc', d / f'{stem}.ctc'), (parts / f'{part}.ccl', d / f'{stem}.ccl')]
    ext = {'helm': 'evhl', 'body': 'evbd', 'arm': 'evam'}.get(part)
    if ext:
        plan.append((STD[ext][0], d / f'{stem}.{ext}'))
srcs = sorted(spec['tex_sources'].items(), key=lambda kv: -len(kv[0]))
tex_list = []
for _, p in M.parse(mrl3)['tex']:
    if not p.lower().startswith('pl\\'):
        continue
    pre, d = next((k, v) for k, v in srcs if p.startswith(k))
    tail = p[len(pre):]
    orig = (pre.rsplit('\\', 1)[-1] + tail) if not pre.endswith('\\') else tail
    s = Path(d) / f'{orig}.tex'
    if not s.exists():
        raise SystemExit(f'texture source missing for {p}: {s}')
    plan.append((s, files / (p.replace('\\', '/') + '.tex'))); tex_list.append(p)
slg_root = None if spec['slinger_nativePC'] == 'show' else Path(spec['slinger_nativePC'])
evam = STD['evam'][0].read_bytes(); slg_id = None
if slg_root:
    (sd,) = [d for d in (slg_root / 'wp' / 'slg').iterdir() if d.is_dir()]
    slg_id = int(re.fullmatch(r'slg(\d{3})_0000', sd.name).group(1))
    assert evam[4:8] == b'EVAM' and len(evam) == 26
    evam = evam[:16] + struct.pack('<I', slg_id) + evam[20:]
    plan += [(f, files / f.relative_to(slg_root)) for f in sorted(sd.rglob('*')) if f.is_file()]
for s, d in plan:
    d.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(s, d)
if slg_root:
    (eq / 'arm' / 'mod' / f'f_arm{num}_0000.evam').write_bytes(evam)
shutil.copyfile(spec['readme'], stage / 'README-说明.txt')
with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for p in sorted(stage.rglob('*')):
        if p.is_file():
            z.write(p, p.relative_to(stage).as_posix())
rep = {'spec': sys.argv[1], 'number': num, 'slinger_id': slg_id, 'zip': str(zpath), 'zip_size': zpath.stat().st_size,
       'sha256': hashlib.sha256(zpath.read_bytes()).hexdigest(), 'textures': tex_list,
       'files': {p.relative_to(stage).as_posix(): p.stat().st_size for p in sorted(stage.rglob('*')) if p.is_file()}}
json.dump(rep, open(stage.parent / (zpath.stem + '_package_report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('OD_PKG', len(rep['files']), 'files', rep['zip_size'], 'bytes', rep['sha256'][:16])
