# SPDX-License-Identifier: GPL-2.0-or-later
from m1n1.proxy import GUARD
ECAM = 0x1c50000000
def cfg(b, d, f, o): return ECAM + (b << 20) + (d << 15) + (f << 12) + o
p.set_exc_guard(GUARD.SKIP | GUARD.SILENT)
c0 = p.get_exc_count()
def walk(bus, depth=0):
    if depth > 6: return
    for dev in range(32):
        vid = p.read32(cfg(bus, dev, 0, 0))
        if vid == 0xffffffff: continue
        hdr = (p.read32(cfg(bus, dev, 0, 0xc)) >> 16) & 0x7f
        cls = p.read32(cfg(bus, dev, 0, 8)) >> 8
        line = f"ECAMWALK {'  '*depth}{bus:02x}:{dev:02x}.0 id={vid:#010x} class={cls:06x} hdr={hdr}"
        if hdr == 1:
            br = p.read32(cfg(bus, dev, 0, 0x18))
            sec, sub = (br >> 8) & 0xff, (br >> 16) & 0xff
            line += f" sec={sec} sub={sub}"
            print(line)
            if sec > bus: walk(sec, depth + 1)
        else:
            bar0 = p.read32(cfg(bus, dev, 0, 0x10))
            print(line + f" bar0={bar0:#x}")
walk(1)
print(f"ECAMWALK faults={p.get_exc_count() - c0}")
p.set_exc_guard(GUARD.OFF)
print("ECAMWALK end")
