"""Audit a 狩技盒子 outfit-swap package zip (plain Python, read-only).
Checks:
  - zip CRC (testzip), size, SHA256
  - layout: only README*.txt, files/nativePC/pl/f_equip/plNNN_0000/{helm,body,arm,wst,leg}/mod/*, files/nativePC/pl/<texdir>[/<sub>...]/*.tex,
    files/nativePC/wp/slg/slgNNN_0000/mod/* ; exactly one equipment number; every part has mod3+mrl3+ctc+ccl
  - no hard-coded armor number inside the binaries (plNNN_NNNN / f_<part>NNN)
  - every part's mrl3 is byte-identical; every pl\\ texture path in it exists in the zip
  - arm .evam u32 @0x10 = slinger id (and that slinger folder is in the zip), helm .evhl / body .evbd present
  - optional --prev <old.zip>: added / removed / changed files. mod3 files are compared with the 4-byte export
    timestamp at 0x28 masked, so a placeholder that was only re-exported does not show up as changed.
Strict by design: meant for packages built in this workspace (od_assemble_package.py / p5_assemble_package.py);
third-party packages (e.g. zips with a helm without ctc, or per-part mrl3) fail the layout checks.
Usage: python -I od_zip_audit.py <package.zip> [--prev <old.zip>] [--json <report.json>]
Exit code 1 if any check fails."""
import sys, zipfile, hashlib, re, struct, json
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')   # report is UTF-8 even when redirected (Windows console default is GBK)
args = sys.argv[1:]
if not args or args[0].startswith('-'):
    raise SystemExit(__doc__)
zp = Path(args[0])
opt = {args[i]: args[i + 1] for i in range(1, len(args) - 1, 2)}
z = zipfile.ZipFile(zp)
names = [i.filename for i in z.infolist() if not i.is_dir()]
rep = {'zip': str(zp), 'size': zp.stat().st_size, 'sha256': hashlib.sha256(zp.read_bytes()).hexdigest(),
       'entries': len(names), 'errors': []}
err = rep['errors'].append
bad = z.testzip()
if bad: err(f'CRC failed: {bad}')

EQ = re.compile(r'files/nativePC/pl/f_equip/pl(\d{3})_0000/(helm|body|arm|wst|leg)/mod/f_\2(\d{3})_0000\.(mod3|mrl3|ctc|ccl|evhl|evbd|evam)$')
TEX = re.compile(r'files/nativePC/pl/(?!f_equip/)(.+)/[^/]+\.tex$')   # texture dirs may be nested (pl/author/char01)
SLG = re.compile(r'files/nativePC/wp/slg/slg(\d{3})_0000/mod/[^/]+$')
nums, texdirs, slgs, parts = set(), set(), set(), {}
for n in names:
    if re.fullmatch(r'[^/]*README[^/]*\.txt', n): continue
    m = EQ.match(n)
    if m:
        if m.group(1) != m.group(3): err(f'number mismatch in {n}')
        nums.add(m.group(1)); parts.setdefault(m.group(2), set()).add(m.group(4)); continue
    m = TEX.match(n)
    if m: texdirs.add(m.group(1)); continue
    m = SLG.match(n)
    if m: slgs.add(int(m.group(1))); continue
    err(f'unexpected entry: {n}')
if not any(re.fullmatch(r'[^/]*README[^/]*\.txt', n) for n in names): err('no README')
if len(nums) != 1: err(f'equipment numbers: {sorted(nums)}')
for p in ('helm', 'body', 'arm', 'wst', 'leg'):
    need = {'mod3', 'mrl3', 'ctc', 'ccl'} | ({'helm': {'evhl'}, 'body': {'evbd'}, 'arm': {'evam'}}.get(p, set()))
    if need - parts.get(p, set()): err(f'{p} missing {sorted(need - parts.get(p, set()))}')
rep.update(number=sorted(nums), texture_dirs=sorted(texdirs), slinger_dirs=sorted(slgs),
           textures=sum(bool(TEX.match(n)) for n in names))

hard = [n for n in names if not n.endswith('.txt') and re.search(rb'pl\d{3}_\d{4}|f_(helm|body|arm|wst|leg)\d{3}', z.read(n))]
if hard: err(f'hard-coded armor number inside: {hard}')
mrl3 = {n: z.read(n) for n in names if n.endswith('.mrl3') and '/f_equip/' in n}
if len({hashlib.md5(b).hexdigest() for b in mrl3.values()}) > 1: err('part mrl3 files differ')
if mrl3:
    b = next(iter(mrl3.values()))
    tc, toff = struct.unpack_from('<I', b, 20)[0], struct.unpack_from('<Q', b, 24)[0]
    paths = [b[toff + i * 272 + 16: toff + (i + 1) * 272].split(b'\0')[0].decode() for i in range(tc)]
    lower = {n.lower() for n in names}
    own = [p for p in paths if p.lower().startswith('pl\\')]
    miss = [p for p in own if ('files/nativePC/' + p.replace('\\', '/') + '.tex').lower() not in lower]
    rep.update(mrl3_texture_paths=len(paths), mrl3_package_textures=len(own), mrl3_game_textures=len(paths) - len(own))
    if miss: err(f'mrl3 textures missing from zip: {miss}')
ev = [n for n in names if n.endswith('.evam')]
rep['evam_slinger'] = [struct.unpack_from('<I', z.read(n), 0x10)[0] for n in ev]
for s in rep['evam_slinger']:
    if s > 133 and s not in slgs: err(f'evam points at slinger {s} but slg{s:03d}_0000 is not in the zip')

if '--prev' in opt:
    zo = zipfile.ZipFile(opt['--prev'])

    def digest(zf, n):
        b = bytearray(zf.read(n))
        if n.endswith('.mod3') and len(b) > 0x2c: b[0x28:0x2c] = b'\0\0\0\0'
        return hashlib.md5(b).hexdigest()
    A = {i.filename: digest(zo, i.filename) for i in zo.infolist() if not i.is_dir()}
    B = {n: digest(z, n) for n in names}
    rep['vs_prev'] = {'prev': opt['--prev'], 'added': [n for n in B if n not in A], 'removed': [n for n in A if n not in B],
                      'changed': [n for n in B if n in A and A[n] != B[n]],
                      'unchanged': sum(1 for n in B if n in A and A[n] == B[n])}

print(json.dumps(rep, ensure_ascii=False, indent=1))
if '--json' in opt:
    out = Path(opt['--json'])
    if out.exists(): raise SystemExit(f'refusing to overwrite {out}')
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding='utf-8')
print('OD_ZIP_AUDIT', 'OK' if not rep['errors'] else f'FAILED ({len(rep["errors"])})')
sys.exit(1 if rep['errors'] else 0)
