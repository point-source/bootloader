#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# usage: hvbootloop.sh FIRST_RUN MAX_TRIES [hvrun args...]
# Boot macOS under the HV until it reaches loginwindow. On an XNU panic, resume
# the guest so XNU prints its panic message to the vuart, save it, reboot the
# target from the HV shell and try again. Env (TRACE_DCP, RG_ARGS, ...) is passed
# through to hvrun.sh. Leaves the successful run attached.
T=~/usb4-traces
N=$1; MAX=$2; shift 2
for try in $(seq 1 $MAX); do
    echo "=== try $try: run$N $(date +%T)"
    : > $T/run$N.console
    nohup ~/usb4-traces/tools/hvrun.sh $N "$@" > $T/run$N.hvrun 2>&1 &
    result=timeout
    for i in $(seq 1 150); do
        sleep 2
        if strings $T/run$N.vuart 2>/dev/null | grep -q "loginwindow.app/Contents/MacOS/loginwindow"; then result=login; break; fi
        if grep -a -q "XNU panic suspended" $T/run$N.console 2>/dev/null; then result=panic; break; fi
        if grep -a -q "Device not configured\|chainload failed" $T/run$N.console $T/run$N.hvrun 2>/dev/null; then result=reset; break; fi
    done
    echo "=== run$N: $result"
    [ $result = login ] && exit 0
    if grep -a -q "chainload failed" $T/run$N.hvrun 2>/dev/null; then
        echo "=== proxy not answering: target needs a power-cycle"; exit 2
    fi
    if [ $result = timeout ]; then
        pid=$(pgrep -f "python.*run_guest.py" | head -1)
        [ -n "$pid" ] && kill -INT $pid
        sleep 8
        echo 'p.reboot()' >> $T/run$N.stdin
        sleep 5
    fi
    if [ $result = panic ]; then
        grep -a -A3 "Panic context" $T/run$N.console | head -4
        echo 'cont()' >> $T/run$N.stdin
        sleep 20
        echo "--- vuart panic text:"
        strings $T/run$N.vuart | grep -a -A25 "panic(cpu" | head -40
        pid=$(pgrep -f "python.*run_guest.py" | head -1)
        [ -n "$pid" ] && kill -INT $pid
        sleep 5
        echo 'p.reboot()' >> $T/run$N.stdin
        sleep 5
    fi
    pkill -f run_guest.py; pkill -f vuart_reader.py
    sleep 30
    N=$((N + 1))
done
exit 1
