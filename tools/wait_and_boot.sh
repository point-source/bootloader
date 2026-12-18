#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# usage: wait_and_boot.sh N -- wait for the target's proxy, then run hvbootloop2.sh N 6.
source ${TRACES:-~/usb4-traces}/tools/local.env
for i in $(seq 1 2400); do ls /dev/cu.usbmodem${TARGET_SERIAL}1 >/dev/null 2>&1 && break; sleep 3; done
ls /dev/cu.usbmodem${TARGET_SERIAL}1 >/dev/null 2>&1 || { echo "proxy never appeared"; exit 3; }
echo "proxy up $(date +%T)"; sleep 5
M1N1_HV_MAX_MEM_GIB=32 M1N1_HV_WDT_CPU=15 exec ${TRACES:-~/usb4-traces}/tools/hvbootloop2.sh $1 6
