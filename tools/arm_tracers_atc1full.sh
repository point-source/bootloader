#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# usage: arm_tracers_atc1full.sh N -- interrupt runN and trace every ATC1 range:
# all atc-phy1 ranges, with reg 2 widened to the whole 0x40000 core (covers
# reg 3-35 and the +0x16000 AUX block no ADT range lists; reg 38 minus the PHY coprocessor mailbox, which
# trace_acio_asc hooks), atc1-dpxbar, atc1-dpin0/1, all acio1 ranges, and the
# first PMGR1/PMGR3 pages (power states) and the CIO reset register.
# Mailbox-only watchers on dcpext1-3 (dcpext0 is traced by trace_dcp at boot). Reads and writes (verbose 2),
# except acio1 (NHI rings) which logs writes only. Plus trace_nhi and trace_acio_asc.
T=${TRACES:-~/usb4-traces}; N=$1
P=$(pgrep -f "python.*run_guest.py" | head -1); kill -INT $P
for i in $(seq 1 30); do tail -1 $T/run$N.console | grep -a -q ">>>" && break; sleep 1; done
cat >> $T/run$N.stdin <<'EOS'
run_script("proxyclient/hv/trace_acio.py")
_phy = {i: None for i in (0, 1, 36, 37, 39, 40, 41, 42, 43)}; _phy[2] = [(0x0, 0x40000)]; _phy[38] = [(0x0, 0x8000), (0xc000, 0x10000)]
acio_trace("acio1", "atc1-dpxbar", "atc1-dpin0", "atc1-dpin1", "atc-phy1", "usb-drd1", "pmgr", verbose=2, regs={"atc-phy1": _phy, "usb-drd1": [3, 6], "pmgr": {0: [(0x0, 0x4000), (0x22000, 0x100)], 1: [(0x0, 0x4000)]}})
_acio_tracers["/arm-io/acio1"].verbose = 1
run_script("proxyclient/hv/trace_nhi.py")
nhi_trace("acio1")
run_script("proxyclient/hv/trace_acio_asc.py")
asc_watch("dcpext1", "dcpext2", "dcpext3")
cont()
EOS
for i in $(seq 1 60); do grep -a -q "Returning from exception" <(tail -5 $T/run$N.console) && break; sleep 1; done
echo "=== full ATC1 tracers armed on run$N"
