# SPDX-License-Identifier: GPL-2.0-or-later
# Run inside the HV shell while macOS has the tunnel up. Read-only.
# Tests whether CPU ECAM reads below the apciec0 root port work.
from m1n1.proxy import GUARD
ECAM = 0x1c50000000
def cfg(bus, dev, fn, off):
    return ECAM + (bus << 20) + (dev << 15) + (fn << 12) + off
print("ECAMTEST begin")
rp_id = p.read32(cfg(0, 0, 0, 0))
busreg = p.read32(cfg(0, 0, 0, 0x18))
sec, sub = (busreg >> 8) & 0xff, (busreg >> 16) & 0xff
print(f"ECAMTEST rootport id={rp_id:#x} busreg={busreg:#x} sec={sec} sub={sub}")
p.set_exc_guard(GUARD.SKIP | GUARD.SILENT)
try:
    targets = [(b, 0) for b in range(sec, min(sub, sec + 6) + 1)] if sec else [(1, 0)]
    targets += [(sec + 1 if sec else 2, 5)]  # an empty slot
    for bus, dev in targets:
        before = p.get_exc_count()
        v = p.read32(cfg(bus, dev, 0, 0))
        after = p.get_exc_count()
        print(f"ECAMTEST bus {bus} dev {dev}: id={v:#010x} faults={after - before}")
finally:
    p.set_exc_guard(GUARD.OFF)
print("ECAMTEST end")
