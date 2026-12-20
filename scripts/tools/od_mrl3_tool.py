"""mrl3 binary helper for outfit swaps (plain Python; never round-trips through the addon's mrl3 writer).
Layout (MHW_Model_Editor file_mrl3.py): header 40 B '<IIQIIQQ' magic, version, ts, matCount, texCount, texOff(40),
matOff; texture entries 272 B (16 B head + path); material entries 56 B: typeID, nameHash, mmtrHash, shaderHash,
blockSize (4 B each), surfaceCoef 2 B, resourceCount u16 (x2), alphaCoef 4 B, 20 B pad, blockOffset u64.
Each material block = resourceCount/2 x 16 B resources (code, hash, value, 0; hash>>12 = resource id, names in
dict/master_material_dict.json; names starting 't' are textures with value = texture index + 1, 0 = none;
'CB...' values are offsets of constant buffers relative to the block start), followed by its constant buffers.
Material name hash = zlib.crc32(name) ^ 0xffffffff.

  python od_mrl3_tool.py dump <file.mrl3> [names...]           -> list materials / textures
  python od_mrl3_tool.py merge <out.mrl3> <spec.json>           -> merge selected materials of several mrl3
spec: {"inputs": [{"mrl3": path, "materials": [names]}, ...],   (material order = spec order; textures deduplicated)
       "path_replace": [[old_prefix, new_prefix], ...]}          (optional: move textures into one package folder)"""
import sys, json, struct, zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kkport_env
DICT = kkport_env.plugin_dict_dir()
MM = json.loads((DICT / 'master_material_dict.json').read_text(encoding='utf-8'))


def nhash(name):
    return zlib.crc32(name.encode()) ^ 0xffffffff


def parse(path):
    b = Path(path).read_bytes()
    magic, ver, ts, mc, tc, toff, moff = struct.unpack_from('<IIQIIQQ', b, 0)
    assert magic == 5001805, path
    tex = [(b[toff + i * 272: toff + i * 272 + 16], b[toff + i * 272 + 16: toff + (i + 1) * 272].split(b'\0')[0].decode())
           for i in range(tc)]
    mats = []
    for i in range(mc):
        e = b[moff + i * 56: moff + (i + 1) * 56]
        typ, nh, mmh, shh, bsize = struct.unpack_from('<5I', e, 0)
        surf = list(e[20:22]); rc = struct.unpack_from('<H', e, 22)[0]; alpha = list(e[24:28])
        boff = struct.unpack_from('<Q', e, 48)[0]
        block = b[boff: boff + bsize]
        md = MM.get(str(mmh), {})
        res = []
        for r in range(rc // 2):
            code, h, v, _ = struct.unpack_from('<4I', block, r * 16)
            res.append({'pos': r * 16, 'code': code, 'id': h >> 12, 'name': md.get('resourceDict', {}).get(str(h >> 12), {}).get('name', f'?{h >> 12}'), 'value': v})
        mats.append({'entry': e, 'nameHash': nh, 'mmtr': md.get('mmtrName', f'?{mmh}'), 'surface': surf, 'alpha': alpha,
                     'blockSize': bsize, 'blockOffset': boff, 'block': block, 'res': res})
    return {'header': (magic, ver, ts), 'tex': tex, 'mats': mats, 'size': len(b)}


def dump(path, names=()):
    f = parse(path)
    byhash = {nhash(n): n for n in names}
    print(f'{path}: {f["size"]} B, {len(f["mats"])} materials, {len(f["tex"])} textures')
    for m in f['mats']:
        texs = {r['name']: (f['tex'][r['value'] - 1][1].rsplit('\\', 1)[-1] if 0 < r['value'] <= len(f['tex']) else None)
                for r in m['res'] if r['name'].startswith('t')}
        texs = {k.replace('__disclosure', ''): v for k, v in texs.items() if v and not v.startswith('Assets')}
        print(f"  {byhash.get(m['nameHash'], m['nameHash'])} mmtr={m['mmtr']} surf={m['surface']} alpha={m['alpha']} block={m['blockSize']} tex={texs}")
    return f


def merge(out, spec):
    out = Path(out)
    if out.exists():
        raise SystemExit(f'refusing to overwrite {out}')
    tex_paths, tex_heads, entries, blocks, rep = [], [], [], [], []
    repl = spec.get('path_replace', [])

    def rp(p):
        for o_, n_ in repl:
            if p.startswith(o_): return n_ + p[len(o_):]
        return p
    header = None
    for inp in spec['inputs']:
        f = parse(inp['mrl3'])
        header = header or f['header']
        byhash = {m['nameHash']: m for m in f['mats']}
        for name in inp['materials']:
            m = byhash.get(nhash(name))
            if m is None:
                raise SystemExit(f'material {name} not in {inp["mrl3"]}')
            block = bytearray(m['block'])
            used = []
            for r in m['res']:
                if r['name'].startswith('t') and r['value']:
                    head, p = f['tex'][r['value'] - 1]
                    p = rp(p)
                    if p not in tex_paths:
                        tex_paths.append(p); tex_heads.append(head)
                    struct.pack_into('<I', block, r['pos'] + 8, tex_paths.index(p) + 1)
                    used.append(p)
            entries.append(bytearray(m['entry'])); blocks.append(block)
            rep.append({'name': name, 'from': str(inp['mrl3']), 'mmtr': m['mmtr'], 'alpha': m['alpha'], 'surface': m['surface'], 'textures': used})
    mc, tc = len(entries), len(tex_paths)
    moff = 40 + tc * 272
    pos = (moff + mc * 56 + 15) // 16 * 16
    body = bytearray()
    for e, blk in zip(entries, blocks):
        struct.pack_into('<Q', e, 48, pos + len(body))
        body += blk
        body += bytes((-len(body)) % 16)
    o = bytearray(struct.pack('<IIQIIQQ', header[0], header[1], header[2], mc, tc, 40, moff))
    for h, p in zip(tex_heads, tex_paths):
        e = bytearray(272); e[:16] = h; pb = p.encode(); assert len(pb) < 256; e[16:16 + len(pb)] = pb; o += e
    for e in entries:
        o += e
    o += bytes(pos - len(o)); o += body
    out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(o)
    json.dump({'size': len(o), 'textures': tex_paths, 'materials': rep}, open(out.with_suffix('.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('MRL3_MERGED', out, len(o), 'bytes', mc, 'materials', tc, 'textures')
    # self-check: re-parse and compare every block's non-texture bytes and resolved texture paths
    g = parse(out)
    k = 0
    for inp in spec['inputs']:
        f = parse(inp['mrl3']); byhash = {m['nameHash']: m for m in f['mats']}
        for name in inp['materials']:
            a, b2 = byhash[nhash(name)], g['mats'][k]; k += 1
            assert a['entry'][:48] == b2['entry'][:48] and a['blockSize'] == b2['blockSize']
            for ra, rb in zip(a['res'], b2['res']):
                if ra['name'].startswith('t') and ra['value']:
                    assert rp(f['tex'][ra['value'] - 1][1]) == g['tex'][rb['value'] - 1][1]
                else:
                    assert ra['value'] == rb['value']
            ta = bytearray(a['block']); tb = bytearray(b2['block'])
            for r in a['res']:
                if r['name'].startswith('t'):
                    ta[r['pos'] + 8: r['pos'] + 12] = b'\0' * 4; tb[r['pos'] + 8: r['pos'] + 12] = b'\0' * 4
            assert ta == tb, name
    print('MRL3_SELFCHECK_OK')


if __name__ == '__main__':
    if sys.argv[1] == 'dump':
        dump(sys.argv[2], sys.argv[3:])
    elif sys.argv[1] == 'merge':
        merge(sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding='utf-8')))
