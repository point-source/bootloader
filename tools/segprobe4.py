# SPDX-License-Identifier: GPL-2.0-or-later
print(f"SEGPROBE4 at 0x1005b992800: {p.read64(0x1005b992800):#x} {p.read64(0x1005b992808):#x}")
for pa in (0x11e4fc8c800, 0x1005a78a800, 0x10018bb4000 + 0x10000000, 0x11fb93dc000 - 0x100000):
    va = 0xfffffe0010bb4000 + pa - 0x10018bb4000
    print(f"SEGPROBE4 linear pa {pa:#x} va {va:#x} -> ipa {p.hv_translate(va, True, False):#x}")
print("SEGPROBE4 end")
