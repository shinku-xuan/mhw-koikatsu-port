r"""Make the three standard equipment helper files from the user's own vanilla game files (plain Python, no Blender).

  std.evhl  helm: hides the player's own face and hair while the helm slot is worn.
            = vanilla f_helm050_0010.evhl with the face-scale x at offset 0x0C set to +inf
              (the community "hide head" evhl uses exactly this 100-byte header; only that float differs from vanilla).
  std.evbd  body: vanilla f_body003_0000.evbd unchanged (the 16-byte value shared by 36 vanilla female bodies).
  std.evam  arm:  26 bytes  01 10 09 18 'EVAM' 03000000 ffffffff <slinger id u32> 00000000 01 01
            default slinger id 26 (vanilla pl026 arm uses exactly these bytes). The package script rewrites the id
            to the bundled transparent slinger.

Usage: python -I mk_ev_files.py <vanilla_root> <out_dir> [slinger_id=26]
  vanilla_root contains pl/f_equip/pl050_0010/helm/mod/f_helm050_0010.evhl and pl/f_equip/pl003_0000/body/mod/f_body003_0000.evbd
  (extract: tools/nochunk_extract.ps1 -Pattern '\\pl\\f_equip\\pl0(50_0010\\helm|03_0000\\body)\\mod\\.*\.ev(hl|bd)$')"""
import sys, struct, json, hashlib
from pathlib import Path

root, out = Path(sys.argv[1]), Path(sys.argv[2])
slg = int(sys.argv[3]) if len(sys.argv) > 3 else 26
eq = root / 'pl' / 'f_equip'
src_hl = eq / 'pl050_0010' / 'helm' / 'mod' / 'f_helm050_0010.evhl'
src_bd = eq / 'pl003_0000' / 'body' / 'mod' / 'f_body003_0000.evbd'
for p in (src_hl, src_bd):
    if not p.exists():
        raise SystemExit(f'missing vanilla file: {p}')
targets = [out / n for n in ('std.evhl', 'std.evbd', 'std.evam')]
if any(t.exists() for t in targets):
    raise SystemExit(f'refusing to overwrite files in {out}')
out.mkdir(parents=True, exist_ok=True)

hl = bytearray(src_hl.read_bytes())
assert hl[4:8] == b'EVHL' and struct.unpack_from('<f', hl, 0x0C)[0] == 1.0, 'unexpected evhl layout'
struct.pack_into('<f', hl, 0x0C, float('inf'))
bd = src_bd.read_bytes()
assert len(bd) == 16 and bd[4:8] == b'EVBD', 'unexpected evbd layout'
am = bytes.fromhex('01100918') + b'EVAM' + struct.pack('<I', 3) + b'\xff\xff\xff\xff' + struct.pack('<I', slg) + \
     struct.pack('<I', 0) + b'\x01\x01'
assert len(am) == 26
for t, data in zip(targets, (bytes(hl), bd, am)):
    t.write_bytes(data)
rep = {t.name: {'size': t.stat().st_size, 'md5': hashlib.md5(t.read_bytes()).hexdigest()} for t in targets}
rep['evam_slinger_id'] = slg
json.dump(rep, open(out / 'ev_files_report.json', 'w', encoding='utf-8'), indent=1)
print('EV_FILES', json.dumps(rep))
