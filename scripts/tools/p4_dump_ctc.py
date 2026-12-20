"""Dump an MHW .ctc (pure Python, layout from MHW_Model_Editor file_ctc.py). Usage: python p4_dump_ctc.py <file.ctc> [--nodes]"""
import struct, sys, json
def read_ctc(path):
    b = open(path, 'rb').read()
    magic, ver, u1, u2, nch, nnd, attr = struct.unpack_from('<7I', b, 0)
    hf = struct.unpack_from('<11f', b, 28)
    hdr = dict(version=ver, unkn=(u1, u2), chains=nch, nodes=nnd, attr=attr, step=hf[0], gravScale=hf[1], globalDamp=hf[2],
               globalTrans=hf[3], springScale=hf[4], wind=hf[5:8], windW=hf[8:11], tail=b[72:80].hex())
    chains, off = [], 80
    for i in range(nch):
        n, caf, chf, ua1, ua2 = struct.unpack_from('<I4B', b, off)
        colattr, colgrp, coltype = struct.unpack_from('<3i', b, off + 8)
        grav = struct.unpack_from('<3f', b, off + 32)
        damp, trans, spring, limit, fric, refl, wind = struct.unpack_from('<7f', b, off + 48)
        wlim = struct.unpack_from('<h', b, off + 76)[0]
        chains.append(dict(n=n, colFlag=caf, chainFlag=chf, ua=(ua1, ua2), colAttr=colattr, colGroup=colgrp, colType=coltype,
                           gravity=grav, damping=damp, transForce=trans, spring=spring, limitForce=limit, friction=fric,
                           reflect=refl, windRate=wind, windLimit=wlim, nodes=[]))
        off += 80
    for c in chains:
        for j in range(c['n']):
            m = struct.unpack_from('<16f', b, off)
            ub1, isp, ub2, angm = struct.unpack_from('<4B', b, off + 65)
            shape, uen, bid = struct.unpack_from('<BBH', b, off + 70)
            rad, alim, width, mass, elastic = struct.unpack_from('<5f', b, off + 80)
            c['nodes'].append(dict(bone=bid, isParent=isp, ub=(ub1, ub2), angleMode=angm, shape=shape, unknEnum=uen,
                                   radius=rad, angleLimit=alim, width=width, mass=mass, elastic=elastic,
                                   matrix=[round(x, 4) for x in m]))
            off += 112
    assert off == len(b), (off, len(b))
    return hdr, chains
if __name__ == '__main__':
    hdr, chains = read_ctc(sys.argv[1])
    print(json.dumps(hdr))
    for i, c in enumerate(chains):
        nd = c['nodes']
        print(i, f"n={c['n']} bones={[x['bone'] for x in nd]} colF={c['colFlag']} chF={c['chainFlag']} ua={c['ua']} col=({c['colAttr']},{c['colGroup']},{c['colType']}) "
              f"g={tuple(round(v,1) for v in c['gravity'])} damp={c['damping']:.3f} trans={c['transForce']:.3f} spring={c['spring']:.3f} "
              f"limit={c['limitForce']:.1f} fric={c['friction']:.2f} refl={c['reflect']:.2f} wind={c['windRate']:.2f}/{c['windLimit']}")
        if '--nodes' in sys.argv:
            for x in nd:
                print('    ', {k: (round(v, 3) if isinstance(v, float) else v) for k, v in x.items() if k != 'matrix'}, x['matrix'] if x['matrix'][:3] != [1,0,0] else 'I')
