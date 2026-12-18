# SPDX-License-Identifier: GPL-2.0-or-later
# Run from the HV shell after a stall: show where every guest CPU is.
for _i in range(16):
    try:
        hv.cpu(_i)
        _c = hv.ctx
        print(f"CPUDUMP {_i}: elr={_c.elr:#x} lr={_c.regs[30]:#x} far={_c.far:#x} esr={_c.esr} spsr={_c.spsr}")
    except Exception as _e:
        print(f"CPUDUMP {_i}: {type(_e).__name__} {_e}")
print("CPUDUMP done")
