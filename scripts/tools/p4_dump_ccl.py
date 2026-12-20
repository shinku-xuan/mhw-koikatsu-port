"""Dump an MHW .ccl (layout from MHW_Model_Editor file_ccl.py). Usage: python p4_dump_ccl.py <file.ccl>"""
import struct, sys
def read_ccl(path):
    b = open(path, 'rb').read()
    magic, ver, cnt, tot = struct.unpack_from('<4I', b, 0)
    out, off = [], 16
    while off + 64 <= len(b):
        s, e = struct.unpack_from('<HH', b, off + 4)
        shape = b[off + 8]
        sp = struct.unpack_from('<3f', b, off + 16); ep = struct.unpack_from('<3f', b, off + 32); r = struct.unpack_from('<f', b, off + 44)[0]
        out.append(dict(start=s, end=e, shape=shape, startPos=sp, endPos=ep, radius=r, raw_tail=b[off+48:off+64].hex()))
        off += 64
    return dict(version=ver, count=cnt, total=tot, size=len(b)), out
if __name__ == '__main__':
    for p in sys.argv[1:]:
        h, cols = read_ccl(p)
        print(p.split('/')[-1], h)
        for c in cols:
            print('   ', c['start'], c['end'], 'shape', c['shape'], 'sp', [round(x, 2) for x in c['startPos']], 'ep', [round(x, 2) for x in c['endPos']], 'r', round(c['radius'], 2), c['raw_tail'])
