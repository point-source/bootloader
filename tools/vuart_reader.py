# SPDX-License-Identifier: GPL-2.0-or-later
# Copy the m1n1 hypervisor's virtual UART to a file, prefixing each line with
# host time so it can be ordered against host-timestamped MMIO traces.
import sys, time, serial

dev, out = sys.argv[1], sys.argv[2]
while True:
    try:
        s = serial.Serial(dev, 115200, timeout=1)
        break
    except Exception:
        time.sleep(1)

buf = b""
with open(out, "ab", buffering=0) as f:
    while True:
        try:
            # Drain whatever has arrived without waiting for a full block, so the
            # target's USB buffer never backs up.
            d = s.read(max(1, s.in_waiting))
        except Exception:
            break
        if not d:
            continue
        buf += d
        *lines, buf = buf.split(b"\n")
        ts = b"[%.3f] " % time.time()
        for line in lines:
            f.write(ts + line + b"\n")
