# SPDX-License-Identifier: GPL-2.0-or-later
# Parse trace_nhi.py output into (time, dir, op, route, port, space, off, data[]) records.
import re, sys
LINE = re.compile(r'^\[(\d+\.\d+)\] (TX|RX) (READ|WRITE)\??\s+route=0x([0-9a-f]+) port=(\d+) (\w+)\s+off=0x([0-9a-f]+) len=(\d+) seq=(\d+)(.*)$')
def parse(path):
    pend = {}
    for l in open(path, errors='replace'):
        m = LINE.match(l.strip())
        if not m: continue
        t, d, op, route, port, sp, off, ln, seq, rest = m.groups()
        rec = dict(t=float(t), dir=d, op=op, route=int(route, 16), port=int(port), space=sp,
                   off=int(off, 16), len=int(ln), seq=int(seq), data=[])
        dm = re.search(r'data=((?:[0-9a-f]{8} ?)+)', rest)
        if dm: rec['data'] = [int(x, 16) for x in dm.group(1).split()]
        if 'reply' in rest: rec['reply'] = True
        yield rec
