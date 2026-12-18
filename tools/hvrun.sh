#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Target serial (USB device name suffix) comes from tools/local.env: TARGET_SERIAL=...
. "$(dirname "$0")/local.env" 2>/dev/null
PROXY=/dev/cu.usbmodem${TARGET_SERIAL}1; VUART=/dev/cu.usbmodem${TARGET_SERIAL}3
REPO=${REPO:-$HOME/Documents/Git/Public/bootloader-usb4}
# usage: hvrun.sh N  -- chainload build/m1n1.bin, boot guest, log to ~/usb4-traces/runN.*
pkill -f "proxyclient/tools/run_guest.py"; pkill -f "vuart_reader.py"; pkill -f "$VUART"; pkill -f "tail -f $HOME/usb4-traces/run"; sleep 1
export M1N1_HEAP_MB=${M1N1_HEAP_MB:-512}
export M1N1_HV_HOSTTIME=${M1N1_HV_HOSTTIME:-1}
# Extra run_guest.py arguments, e.g. RG_ARGS="-m hv/trace_dcp.py"
RG_ARGS=${RG_ARGS:-}
N=$1; shift; BA="${@:-serial=3}"; T=~/usb4-traces; cd $REPO
for i in $(seq 1 120); do ls $PROXY >/dev/null 2>&1 && break; sleep 1; done
sleep 3
M1N1DEVICE=$PROXY .venv/bin/python proxyclient/tools/chainload.py build/m1n1.bin > $T/run$N.chainload 2>&1 || { echo chainload failed; exit 1; }
sleep 3
for i in $(seq 1 60); do ls $PROXY >/dev/null 2>&1 && break; sleep 1; done
: > $T/run$N.stdin; : > $T/run$N.vuart
( sleep 8; exec .venv/bin/python -u ~/usb4-traces/tools/vuart_reader.py $VUART $T/run$N.vuart ) &
tail -f $T/run$N.stdin | M1N1DEVICE=$PROXY .venv/bin/python -u proxyclient/tools/run_guest.py $RG_ARGS -l $T/run$N.log "$HOME/Downloads/ipsw/kc/25G83__Mac16,6/kernelcache.release.Mac16,5_6_7_8_9_11" -- $BA > $T/run$N.console 2>&1
