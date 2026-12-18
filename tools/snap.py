# SPDX-License-Identifier: GPL-2.0-or-later
import struct, os
from m1n1.proxy import GUARD
OUT = os.path.expanduser("~/usb4-traces/state-run24")
open(f"{OUT}/adt-guest.bin", "wb").write(hv.adt.build())
open(f"{OUT}/adt-guest.txt", "w").write(str(hv.adt))
ECAM = 0x1c50000000
def cfg(b, d, f, o): return ECAM + (b << 20) + (d << 15) + (f << 12) + o
p.set_exc_guard(GUARD.SKIP | GUARD.SILENT)
with open(f"{OUT}/pcie-config-apciec0.txt", "w") as f:
    def dump(b, d):
        words = [p.read32(cfg(b, d, 0, o)) for o in range(0, 0x100, 4)]
        f.write(f"== {b:02x}:{d:02x}.0\n")
        for i in range(0, 64, 8):
            f.write(f"  {i*4:03x}: " + " ".join(f"{w:08x}" for w in words[i:i+8]) + "\n")
    dump(0, 0)
    def walk(bus, depth=0):
        if depth > 6: return
        for dev in range(32):
            if p.read32(cfg(bus, dev, 0, 0)) == 0xffffffff: continue
            dump(bus, dev)
            if (p.read32(cfg(bus, dev, 0, 0xc)) >> 16) & 0x7f == 1:
                sec = (p.read32(cfg(bus, dev, 0, 0x18)) >> 8) & 0xff
                if sec > bus: walk(sec, depth + 1)
    walk(1)
# port/rc registers as left by macOS (read-only)
with open(f"{OUT}/apciec0-regs.txt", "w") as f:
    for name, base, size in (("rc", 0x384034000, 0x200), ("port0", 0x384020000, 0x1100), ("ltssm", 0x38402c000, 0x40), ("intr2axi", 0x384028000, 0x100)):
        f.write(f"== {name} {base:#x}\n")
        for o in range(0, size, 0x20):
            f.write(f"  {o:04x}: " + " ".join(f"{p.read32(base+o+i):08x}" for i in range(0, 0x20, 4)) + "\n")
p.set_exc_guard(GUARD.OFF)
print("SNAP end")
