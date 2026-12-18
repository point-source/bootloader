# SPDX-License-Identifier: GPL-2.0-or-later
# Compare last-known macOS register values (from a trace_nhi log) against a Linux dp-dump.sh dump.
import sys, re
sys.path.insert(0, __import__('os').path.dirname(__file__))
from nhi_parse import parse
trace, dump, tmax = sys.argv[1], sys.argv[2], float(sys.argv[3])
last = {}   # (route, space, port, off) -> (t, val, how)
pend = {}
for r in parse(trace):
    if r['t'] > tmax: break
    key0 = (r['route'], r['space'], r['port'] if r['space'] != 'SWITCH' else 0)
    if r['dir'] == 'TX' and r['op'] == 'WRITE':
        for i, v in enumerate(r['data']): last[key0 + (r['off'] + i,)] = (r['t'], v, 'wr')
    elif r['dir'] == 'RX' and r['op'] == 'READ':
        for i, v in enumerate(r['data']): last[key0 + (r['off'] + i,)] = (r['t'], v, 'rd')
# linux dump
sect = None; lin = {}
for l in open(dump):
    m = re.match(r'== router \d+-(\d+) regs', l)
    if m: sect = (int(m.group(1), 16), 'SWITCH', 0); continue
    m = re.match(r'== \d+-(\d+) port(\d+) (regs|path)', l)
    if m: sect = (int(m.group(1), 16), 'PORT' if m.group(3) == 'regs' else 'PATH', int(m.group(2))); continue
    if l.startswith('#') or not sect: continue
    f = l.split()
    if sect[1] == 'PATH':
        if len(f) >= 4: lin[sect + (int(f[0], 0),)] = (int(f[3], 0), '')
    elif len(f) >= 5:
        lin[sect + (int(f[0], 0),)] = (int(f[4], 0), 'cap=%s vs=%s' % (f[2], f[3]))
B = 1797549000
for k in sorted(set(lin) | {k for k in last if (k[0], k[1], k[2]) in {(a, b, c) for a, b, c, _ in lin}}):
    lv = lin.get(k); mv = last.get(k)
    if lv and mv and lv[0] == mv[1]: continue
    if not mv: continue
    print('r%-3x %-6s p%-2d 0x%03x  linux=%s  macos=%08x (%s @%.3f) %s' % (k[0], k[1], k[2], k[3],
          '%08x' % lv[0] if lv else '--------', mv[1], mv[2], mv[0] - B, lv[1] if lv else ''))
