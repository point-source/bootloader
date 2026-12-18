#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# usage: arm_tracers.sh N -- interrupt runN at the login window and enable the acio1 tracers.
T=~/usb4-traces; N=$1
P=$(pgrep -f "python.*run_guest.py" | head -1); kill -INT $P
for i in $(seq 1 30); do tail -1 $T/run$N.console | grep -a -q ">>>" && break; sleep 1; done
cat >> $T/run$N.stdin <<'EOS'
run_script("proxyclient/hv/trace_acio.py")
acio_trace("acio1", "atc1-dpxbar", "atc-phy1", verbose=1, regs={"acio1": [0, 4], "atc-phy1": [2, 5, 7, 8, 14, 39]})
run_script("proxyclient/hv/trace_nhi.py")
nhi_trace("acio1")
run_script("proxyclient/hv/trace_acio_asc.py")
cont()
EOS
for i in $(seq 1 60); do grep -a -q "Returning from exception" <(tail -5 $T/run$N.console) && break; sleep 1; done
echo "=== tracers armed on run$N"
