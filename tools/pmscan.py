# SPDX-License-Identifier: GPL-2.0-or-later
VB, PB = 0xfffffe0010bb4000, 0x10018bb4000
bad = []
start = 0x11e4e000000
for pa in range(start, start + 0x4000000, 0x4000):
    va = VB + pa - PB
    try:
        ipa = p.hv_translate(va, True, False)
    except Exception:
        ipa = -1
    if (ipa & ~0x3fff) != pa:
        bad.append((pa, ipa))
print(f"PMSCAN {len(bad)} bad of {0x4000000//0x4000} pages in {start:#x}+64MB")
runs = []
for pa, ipa in bad:
    if runs and pa == runs[-1][1] + 0x4000 and ipa == runs[-1][3] + 0x4000:
        runs[-1][1] = pa; runs[-1][3] = ipa
    else:
        runs.append([pa, pa, ipa, ipa])
for r in runs[:20]:
    print(f"PMSCAN pa {r[0]:#x}..{r[1]:#x} -> {r[2]:#x}..{r[3]:#x}")
print("PMSCAN end")
