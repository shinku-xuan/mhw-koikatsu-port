"""Build an mrl3 from copied material blocks with per-material edits (plain Python, byte level).
Toolchain copy of Projects/MaterialTest/scripts/mt_build_mrl3.py; "name" is optional (omitted = keep the source
material's name hash, used to copy materials whose names are unknown).

Never round-trips through the addon's mrl3 writer. Uses od_mrl3_tool.parse for reading.
Spec (json):
{
 "header_from": <mrl3 whose header (magic/version/timestamp) is reused>,
 "materials": [
   {"name": <new name>,
    "src": {"mrl3": <path>, "name": <material name> | "hash": <int> | "mmtr": <master material name>},
    "path_replace": [[old_prefix, new_prefix], ...],          # optional, applied to inherited texture paths
    "surface": [a, b], "alpha": [a, b, c, d],                 # optional header overrides
    "tex": {"tAlbedoMap": "pl\\\\x\\\\y", ...},               # optional slot overrides (slot must exist)
    "props": {"fRoughness__uiUNorm": 0.3, ...}},              # optional constant-buffer field overrides
   ...]
}
Writes <out>.mrl3 and <out>.json (report with decoded final values) and re-parses the result to verify
that every byte not explicitly changed equals the source.
Usage: python -I od_mrl3_build.py <spec.json> <out.mrl3>
"""
import copy
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import od_mrl3_tool as M  # noqa: E402

PD = json.loads((M.DICT / 'property_dict.json').read_text(encoding='utf-8'))
FMT = {'float': (4, 'f'), 'uint': (4, 'I'), 'int': (4, 'i'), 'ubyte': (1, 'B'), 'byte': (1, 'b'), 'bbool': (4, 'I')}


def field_layout(res_id):
    """name -> (offset_in_cb, fmt_char, count) for a constant buffer resource id."""
    out, off = {}, 0
    for fname, (_, ftype) in PD[str(res_id)]['fields'].items():
        if ftype in FMT:
            sz, f = FMT[ftype]; cnt = 1
        else:
            bt, c = ftype[:-1].split('['); sz, f = FMT[bt]; cnt = int(c); sz *= cnt
        out[fname.replace('__disclosure', '')] = (off, f, cnt)
        off += sz
    return out


def find_src(f, sel):
    for m in f['mats']:
        if ('name' in sel and m['nameHash'] == M.nhash(sel['name'])) or ('hash' in sel and m['nameHash'] == sel['hash']) \
                or ('mmtr' in sel and m['mmtr'] == sel['mmtr']):
            return m
    raise SystemExit(f'source material not found: {sel}')


def cb_fields(m):
    """field name -> (absolute offset in block, fmt, count) over all known CB resources of a material."""
    fields = {}
    for r in m['res']:
        if r['name'].startswith('CB') and str(r['id']) in PD:
            for fn, (o, f, c) in field_layout(r['id']).items():
                if not fn.startswith('align'):
                    fields.setdefault(fn, []).append((r['value'] + o, f, c))
    return fields


def main():
    spec = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    out = Path(sys.argv[2])
    if out.exists():
        raise SystemExit(f'refusing to overwrite {out}')
    header = M.parse(spec['header_from'])['header']
    tex_paths, tex_heads, entries, blocks, report, plan = [], [], [], [], [], []
    cache = {}
    for ms in spec['materials']:
        sp = ms['src']['mrl3']
        f = cache.setdefault(sp, M.parse(sp))
        m = find_src(f, ms['src'])
        repl = ms.get('path_replace', [])
        block, entry = bytearray(m['block']), bytearray(m['entry'])
        want = M.nhash(ms['name']) if 'name' in ms else m['nameHash']
        struct.pack_into('<I', entry, 4, want)
        ms['_hash'] = want
        if 'surface' in ms:
            entry[20:22] = bytes(ms['surface'])
        if 'alpha' in ms:
            entry[24:28] = bytes(ms['alpha'])
        tex_over = dict(ms.get('tex', {}))
        slots = {}
        for r in m['res']:
            if not (r['name'].startswith('t') and r['value']):
                continue
            slot = r['name'].replace('__disclosure', '')
            head, p = f['tex'][r['value'] - 1]
            if slot in tex_over:
                p = tex_over.pop(slot)
            else:
                for o_, n_ in repl:
                    if p.startswith(o_):
                        p = n_ + p[len(o_):]
                        break
            if p not in tex_paths:
                tex_paths.append(p); tex_heads.append(head)
            struct.pack_into('<I', block, r['pos'] + 8, tex_paths.index(p) + 1)
            slots[slot] = p
        if tex_over:
            raise SystemExit(f'{ms.get("name", want)}: slots not present in source material: {list(tex_over)}')
        fields = cb_fields(m)
        changed = []
        for fn, val in ms.get('props', {}).items():
            if fn not in fields:
                raise SystemExit(f'{ms.get("name", want)}: property {fn} not in {m["mmtr"]}')
            for off, fch, cnt in fields[fn]:
                vals = val if isinstance(val, list) else [val]
                if len(vals) != cnt:
                    raise SystemExit(f'{ms.get("name", want)}: {fn} needs {cnt} values')
                struct.pack_into(f'<{cnt}{fch}', block, off, *vals)
                changed.append((off, struct.calcsize(f'<{cnt}{fch}')))
        entries.append(entry); blocks.append(block)
        plan.append((m, changed, slots))
        report.append({'name': ms.get('name', f'hash_{want}'), 'src': sp, 'src_hash': m['nameHash'], 'mmtr': m['mmtr'],
                       'surface': list(entry[20:22]), 'alpha': list(entry[24:28]), 'textures': slots,
                       'props_set': ms.get('props', {})})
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
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(o)

    # ---- self check ----
    g = M.parse(out)
    assert len(g['mats']) == mc
    for (m, changed, slots), gm, ms in zip(plan, g['mats'], spec['materials']):
        assert gm['nameHash'] == ms['_hash'] and gm['blockSize'] == m['blockSize']
        assert gm['entry'][8:20] == m['entry'][8:20] and gm['entry'][22:24] == m['entry'][22:24]
        a, b = bytearray(m['block']), bytearray(gm['block'])
        for r in m['res']:
            if r['name'].startswith('t') and r['value']:
                slot = r['name'].replace('__disclosure', '')
                gr = next(x for x in gm['res'] if x['pos'] == r['pos'])
                assert g['tex'][gr['value'] - 1][1] == slots[slot]
                a[r['pos'] + 8:r['pos'] + 12] = b[r['pos'] + 8:r['pos'] + 12] = b'\0' * 4
        for off, sz in changed:
            a[off:off + sz] = b[off:off + sz] = b'\0' * sz
        assert a == b, ms.get('name', ms['_hash'])
    # decode final values of the overridden props for the report
    for rep, gm in zip(report, g['mats']):
        fields = cb_fields(gm)
        rep['props_final'] = {fn: [list(struct.unpack_from(f'<{c}{fc}', gm['block'], off)) for off, fc, c in fields[fn]]
                              for fn in rep['props_set']}
    json.dump({'out': str(out), 'size': len(o), 'materials': report, 'textures': tex_paths},
              open(out.with_suffix('.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('MRL3_BUILT', out, len(o), 'bytes', mc, 'materials', tc, 'textures; SELFCHECK_OK')


if __name__ == '__main__':
    main()
