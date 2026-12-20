"""Look test: write a new PL_Mt mrl3 from an existing one by byte patching (the addon's mrl3 round trip loses data).
- Renames the texture folder in every path (e.g. pl\\alice\\ -> pl\\alice_t1\\), so test packages do not overwrite
  each other's textures.
- Optional "emissive_suffix": points each material's tEmissiveMap at <albedo name><suffix> (appended to the texture
  table; the material table and the resource buffer move by 272 bytes per new texture, blockOffsets are shifted).
- Sets CBMhMaterialPLLocal values per material, chosen by the material's albedo texture name.
Layout (MHW_Model_Editor file_mrl3.py + dict/property_dict.json): header 40 B; texture entries 272 B (path at +16);
material entries 56 B (blockSize +16, resourceCount +22, blockOffset +48); per material block = resourceCount/2 x 16 B
resources (type, hash, value, 0; hash>>12 = resource code), then the constant buffers at the offsets given in value.
Usage: python p6_patch_mrl3_look.py <in.mrl3> <out.mrl3> <spec.json>
spec: {"folder": ["pl\\\\alice\\\\", "pl\\\\alice_t1\\\\"], "emissive_suffix": "_dark" | null,
       "emissive_skip": [...], "default": {prop: value}, "by_texture": {name: {prop: value}}}"""
import sys, json, struct
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kkport_env
DICT = kkport_env.plugin_dict_dir()
CB_PL = 73912          # CBMhMaterialPLLocal__disclosure
T_ALBEDO, T_EMISSIVE = 'tAlbedoMap__disclosure', 'tEmissiveMap__disclosure'
FIELDS = {  # name -> (offset in CBMhMaterialPLLocal, struct fmt, count)
    'BaseMapFactor': (0, 'f', 3),        # rgb only, alpha untouched
    'EmissiveMapFactor': (16, 'f', 3),
    'Metalic': (28, 'f', 1), 'Roughness': (32, 'f', 1), 'Specular': (36, 'f', 1),
    'SubSurfaceBlend': (40, 'f', 1), 'Translucency': (48, 'f', 1), 'BaseColorEmissive': (52, 'I', 1),
    'AnimEmitMin': (60, 'f', 1), 'AnimEmitSpeed': (64, 'f', 1),
}
src, dst, spec = Path(sys.argv[1]), Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text(encoding='utf-8'))
if dst.exists():
    raise SystemExit(f'refusing to overwrite {dst}')
mm = json.loads((DICT / 'master_material_dict.json').read_text(encoding='utf-8'))
b = bytearray(src.read_bytes())
magic, ver, ts, mc, tc, toff, moff = struct.unpack_from('<IIQIIQQ', b, 0)
assert magic == 5001805 and toff == 40 and moff == toff + tc * 272, (magic, toff, moff)
paths = [bytes(b[toff + i * 272 + 16: toff + (i + 1) * 272]).split(b'\0')[0].decode() for i in range(tc)]
tex_heads = [bytes(b[toff + i * 272: toff + i * 272 + 16]) for i in range(tc)]
mats = [bytearray(b[moff + i * 56: moff + (i + 1) * 56]) for i in range(mc)]
res_start = struct.unpack_from('<Q', mats[0], 48)[0]
assert all(struct.unpack_from('<Q', m, 48)[0] >= res_start for m in mats)
assert res_start == (moff + mc * 56 + 15) // 16 * 16
buf = bytearray(b[res_start:])

old_f, new_f = spec['folder']
paths = [p.replace(old_f, new_f) if p.startswith(old_f) else p for p in paths]
short = lambda p: p.rsplit('\\', 1)[-1]
report = []
for m in mats:
    mh = struct.unpack_from('<I', m, 8)[0]; md = mm[str(mh)]
    assert md['mmtrName'] == 'PL_Mt', md['mmtrName']
    rc = struct.unpack_from('<H', m, 22)[0] // 2; bo = struct.unpack_from('<Q', m, 48)[0] - res_start
    res = {}
    for r in range(rc):
        code, h, v, _ = struct.unpack_from('<4I', buf, bo + r * 16)
        name = md['resourceDict'].get(str(h >> 12), {}).get('name')
        res[name] = (bo + r * 16 + 8, v)   # position of the value field, value
    albedo = short(paths[res[T_ALBEDO][1] - 1])
    rec = {'material_hash': struct.unpack_from('<I', m, 4)[0], 'albedo': albedo}
    suf = spec.get('emissive_suffix')
    if suf and albedo not in spec.get('emissive_skip', []):
        em = paths[res[T_ALBEDO][1] - 1] + suf
        if em not in paths:
            paths.append(em); tex_heads.append(tex_heads[0])
        struct.pack_into('<I', buf, res[T_EMISSIVE][0], paths.index(em) + 1)
    rec['emissive'] = short(paths[struct.unpack_from('<I', buf, res[T_EMISSIVE][0])[0] - 1])
    cb = bo + res['CBMhMaterialPLLocal__disclosure'][1]
    props = dict(spec.get('default', {})); props.update(spec.get('by_texture', {}).get(albedo, {}))
    for k, val in props.items():
        off, fmt, n = FIELDS[k]
        vals = list(val) if isinstance(val, list) else [val] * n
        struct.pack_into(f'<{n}{fmt}', buf, cb + off, *vals)
    rec['props'] = {k: [round(x, 4) for x in struct.unpack_from(f'<{n}{fmt}', buf, cb + off)]
                    for k, (off, fmt, n) in FIELDS.items()}
    report.append(rec)

ntc = len(paths); nmoff = 40 + ntc * 272
nres = (nmoff + mc * 56 + 15) // 16 * 16; shift = nres - res_start
out = bytearray(struct.pack('<IIQIIQQ', magic, ver, ts, mc, ntc, 40, nmoff))
for head, p in zip(tex_heads, paths):
    e = bytearray(272); e[:16] = head; pb = p.encode(); assert len(pb) < 256; e[16:16 + len(pb)] = pb; out += e
for m in mats:
    o = struct.unpack_from('<Q', m, 48)[0]
    if o:
        struct.pack_into('<Q', m, 48, o + shift)
    out += m
out += bytes(nres - len(out)); out += buf
dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(out)
json.dump({'src': str(src), 'size': len(out), 'textures': paths, 'materials': report},
          open(dst.with_suffix('.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('P6_MRL3', dst.name, len(b), '->', len(out), 'bytes,', tc, '->', ntc, 'textures')
for r in report:
    print(' ', r['albedo'], '| em', r['emissive'], '| BMF', r['props']['BaseMapFactor'], 'EMF', r['props']['EmissiveMapFactor'],
          'R', r['props']['Roughness'], 'M', r['props']['Metalic'])
