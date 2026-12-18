# SPDX-License-Identifier: GPL-2.0-or-later
ttbr1 = u.mrs("TTBR1_EL12") & 0xfffffffffffe
tcr = u.mrs("TCR_EL12")
t1sz = (tcr >> 16) & 0x3f
print(f"PTW2 ttbr1={ttbr1:#x} tcr={tcr:#x} t1sz={t1sz}")
M = 0x0000ffffffffc000
def walk(va):
    vabits = 64 - t1sz
    tbl = ttbr1; path = []
    lvl_shifts = [s for s in (47, 36, 25, 14) if s < vabits]
    for sh in lvl_shifts:
        bits = min(11, vabits - sh)
        idx = (va >> sh) & ((1 << bits) - 1)
        e = p.read64(tbl + idx * 8)
        path.append((sh, tbl, idx, e))
        if not (e & 1): break
        if sh == 14 or not (e & 2): break
        tbl = e & M
    return path
for va in (0xfffffe1e47c8c000, 0xfffffe1e46000000, 0xfffffe1e44000000):
    for sh, tbl, idx, e in walk(va):
        print(f"PTW2 va {va:#x} L(sh={sh}) table {tbl:#x}[{idx}] = {e:#x}")
print("PTW2 end")
