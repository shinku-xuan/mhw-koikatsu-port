"""Dump CTC chains/nodes and CCL colliders (plain Python, no Blender). Usage: python p8_dump_physics.py <file.ctc|file.ccl> ..."""
import struct, sys, math
from pathlib import Path

def ctc(p):
    b = Path(p).read_bytes()
    nc, nn = struct.unpack_from('<II', b, 16)
    hdr = struct.unpack_from('<I9f', b, 24)
    print(f'CTC {p}\n  chains {nc} nodes {nn} attr {hdr[0]} step {hdr[1]:.4f} gravScale {hdr[2]} globalDamp {hdr[3]} globalTrans {hdr[4]} springScale {hdr[5]} wind {hdr[6:9]}')
    off_n = 80 + 80 * nc
    for i in range(nc):
        o = 80 + 80 * i
        cnt, colF, chF, u1, u2 = struct.unpack_from('<I4B', b, o)
        cattr, cgrp, ctyp = struct.unpack_from('<3i', b, o + 8)
        g = struct.unpack_from('<3f', b, o + 32)
        damp, trans, spring, lim, fric, refl, wind = struct.unpack_from('<7f', b, o + 48)
        wl = struct.unpack_from('<h', b, o + 76)[0]
        nodes = []
        for k in range(cnt):
            q = off_n + 112 * k
            u1n, isp, u2n, amode, _, cshape, uenum = struct.unpack_from('<7B', b, q + 65)
            bid = struct.unpack_from('<H', b, q + 72)[0]
            rad, ang, wr, mass, el = struct.unpack_from('<5f', b, q + 80)
            nodes.append((bid, rad, round(math.degrees(ang), 1), wr, mass, el, amode, cshape, uenum, isp))
        off_n += 112 * cnt
        ids = [n[0] for n in nodes]
        print(f'  chain{i:02d} n={cnt} bones {ids[0]}..{ids[-1]} colF {colF} chF {chF} u {u1},{u2} colAttr {cattr} grp {cgrp} type {ctyp} '
              f'g {g[1]:.0f} damp {damp:.2f} trans {trans:.2f} spring {spring:.3f} limF {lim:.0f} fric {fric:.2f} refl {refl:.2f} wind {wind:.2f}/{wl}')
        rads = sorted({n[1] for n in nodes}); angs = [n[2] for n in nodes]
        print(f'      nodeRad {rads} angle° {angs} width {sorted({n[3] for n in nodes})} mass {sorted({n[4] for n in nodes})} elastic {sorted({n[5] for n in nodes})} '
              f'amode/shape/enum {sorted({n[6:9] for n in nodes})}')

def ccl(p):
    b = Path(p).read_bytes()
    n = struct.unpack_from('<I', b, 8)[0]
    print(f'CCL {p}  colliders {n}')
    for i in range(n):
        o = 16 + 64 * i
        u0 = struct.unpack_from('<I', b, o)[0]
        s, e, shape = struct.unpack_from('<HHB', b, o + 4)
        pad = b[o + 9:o + 16].hex()
        sp = struct.unpack_from('<3f', b, o + 16); u28 = struct.unpack_from('<I', b, o + 28)[0]
        ep = struct.unpack_from('<3f', b, o + 32); r = struct.unpack_from('<f', b, o + 44)[0]
        tail = b[o + 48:o + 64].hex()
        print(f'  {s:3d}-{e:3d} shape {shape} r {r:6.2f} sp {[round(x,2) for x in sp]} ep {[round(x,2) for x in ep]} u0 {u0:#x} pad {pad} u28 {u28:#x} tail {tail}')

for p in sys.argv[1:]:
    (ctc if p.lower().endswith('.ctc') else ccl)(p)
