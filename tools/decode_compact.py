# SPDX-License-Identifier: GPL-2.0-or-later
# Decode the raw DCP AFK messages that trace_dcp.py logged as "undecodable"
# using the 26.6 "compact" EPIC layout (as implemented in Linux's
# drivers/gpu/drm/apple/afk.c): 8 bytes of ring item header, then
#   compact hdr: seq u8, flags u8, intf_id u16, length u32, timestamp u64
#   sub hdr:     type u8, category u8, unk u8, flags u8, reserved u32
#   category 1/2 (call/reply): desc {status u32, length u32}, then
#   epic_service_call {pad[2], group u16, command u32, data_len u32, magic 'xcpi', pad[48]}, data
# usage: decode_compact.py CONSOLE [endpoint-name] [min-time]
import re, struct, sys

path = sys.argv[1]
epname = sys.argv[2] if len(sys.argv) > 2 else "dptxport"
tmin = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0

hexre = re.compile(r"^\[([0-9.]+)\] \[cpu\d+\] \[DCPTracer@[^]]*\] \[(\w+)\] ([0-9a-f]{8}|\*)  ?(.*)$")
startre = re.compile(r"^\[([0-9.]+)\] \[cpu\d+\] \[DCPTracer@[^]]*\] \[(\w+)\] ([<>])EPIC: undecodable")

msgs = []
cur = None
for line in open(path, errors="replace"):
    line = line.rstrip("\n")
    m = startre.match(line)
    if m:
        cur = {"t": float(m.group(1)), "ep": m.group(2), "dir": m.group(3), "lines": []}
        msgs.append(cur)
        continue
    m = hexre.match(line)
    if m and cur is not None and m.group(2) == cur["ep"]:
        cur["lines"].append((m.group(3), m.group(4)))
        continue
    if line.startswith("[") and "] [" in line:
        cur = None

def assemble(lines):
    data = bytearray()
    prev = None
    pending_star = False
    for off, rest in lines:
        if off == "*" or rest.strip() == "*":
            pending_star = True
            continue
        o = int(off, 16)
        if pending_star and prev is not None:
            while len(data) < o:
                data += prev
            pending_star = False
        hexpart = rest.split("|")[0]
        b = bytes.fromhex(hexpart.replace(" ", ""))
        data = data[:o] + b
        prev = b
    return bytes(data)

for msg in msgs:
    if msg["ep"] != epname or msg["t"] < tmin:
        continue
    d = assemble(msg["lines"])
    if len(d) < 24:
        print(f'{msg["t"]:.3f} {msg["dir"]} short {d.hex()}')
        continue
    seq, flags, intf, length = struct.unpack_from("<BBHI", d, 8)
    body = d[16:]
    # control messages: no timestamp/subheader (length 4)
    if length <= 8:
        print(f'{msg["t"]:.3f} {msg["dir"]} seq={seq:#04x} intf={intf} ctl len={length} {body[:length].hex()}')
        continue
    if len(body) < 16:
        print(f'{msg["t"]:.3f} {msg["dir"]} seq={seq:#04x} intf={intf} len={length:#x} (continuation fragment)')
        continue
    stype, cat, unk, sflags, res = struct.unpack_from("<BBBBI", body, 8)
    p = body[16:]
    s = f'{msg["t"]:.3f} {msg["dir"]} seq={seq:#04x} intf={intf} len={length:#x} type={stype:#04x} cat={cat} unk={unk} fl={sflags:#04x}'
    if cat in (1, 2) and len(p) >= 8 + 64:
        status, dlen = struct.unpack_from("<II", p, 0)
        _, group, command, data_len, magic = struct.unpack_from("<HHIII", p, 8)
        data = p[8 + 64: 8 + 64 + data_len]
        s += f' status={status:#x} group={group} cmd={command} data_len={data_len:#x} magic={magic:#x}'
        s += "\n      data: " + data.hex(" ", 4)
    elif cat == 0 and stype == 0xc0 and len(p) >= 64:
        _, group, command, data_len, magic = struct.unpack_from("<HHIII", p, 0)
        data = p[64: 64 + data_len]
        s += f' REPORT group={group} cmd={command} data_len={data_len:#x}'
        s += "\n      data: " + data.hex(" ", 4)
    else:
        s += "\n      raw: " + p[:64].hex(" ", 4)
    print(s)
