# SPDX-License-Identifier: GPL-2.0-or-later
#
# Decode the USB4 control packets that the guest sends and receives on NHI
# ring 0 (the connection manager's config-space reads and writes, hotplug
# events and errors).
#
# The ring lives in DRAM behind the ACIO DART, so MMIO tracing alone only sees
# the doorbells. This script hooks the ring 0 TX producer and RX doorbell
# writes in SYNC mode: before the write reaches the hardware, the descriptors
# the guest just filled (TX) or is handing back (RX) are read through the DART
# and decoded. The packet format is the one in the USB4 spec (and Linux's
# drivers/thunderbolt/tb_msgs.h): big-endian dwords, CRC32C at the end.
#
# Usage, from the hypervisor shell (or run_guest.py -m hv/trace_nhi.py):
#   run_script("proxyclient/hv/trace_nhi.py")   - starts on acio0
#   nhi_trace("acio0", "acio1")                 - trace these ACIOs instead
#   nhi_stop()
#   nhi_filter(route=0, port=5)                 - only print matching packets
#   nhi_filter()                                - print everything
#   nhi_raw(True)                               - also hexdump the descriptors

import struct
import time

from m1n1.hv import TraceMode
from m1n1.hw.dart import DART
from m1n1.utils import irange

NHI_TX_RING0 = 0x10000
NHI_RX_RING0 = 0x80000
# Ring register layout: +0 base lo, +4 base hi, +8 doorbell, +0xc size
# (RX: frame size << 16 | ring size).

PKG_TYPES = {
    1: "READ", 2: "WRITE", 3: "ERROR", 4: "NOTIFY_ACK", 5: "EVENT",
    6: "XDOMAIN_REQ", 7: "XDOMAIN_RESP", 8: "OVERRIDE", 9: "RESET",
    10: "ICM_EVENT", 11: "ICM_CMD", 12: "ICM_RESP", 13: "PREP_SLEEP",
}
SPACES = {0: "PATH", 1: "PORT", 2: "SWITCH", 3: "COUNTERS"}
ERRORS = {
    0: "PORT_NOT_CONNECTED", 1: "LINK_ERROR", 2: "INVALID_CONFIG_SPACE",
    4: "NO_SUCH_PORT", 7: "ACK_PLUG_EVENT", 8: "LOOP", 12: "HEC_ERROR",
    13: "FLOW_CONTROL_ERROR", 15: "LOCK", 32: "DP_BW", 33: "ROP_CMPLT",
    34: "POP_CMPLT", 35: "PCIE_WAKE", 36: "DP_CON_CHANGE",
    37: "DPTX_DISCOVERY", 38: "LINK_RECOVERY", 39: "ASYM_LINK",
}


def _crc32c_table():
    tbl = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ 0x82F63B78 if c & 1 else c >> 1
        tbl.append(c)
    return tbl


_CRC_TBL = _crc32c_table()


def crc32c(data):
    c = 0xffffffff
    for b in data:
        c = _CRC_TBL[(c ^ b) & 0xff] ^ (c >> 8)
    return c ^ 0xffffffff


def _packet_len(buf):
    """Find the packet length (in bytes, without CRC) by checking the CRC at
    every dword boundary. Returns None if nothing matches."""
    for n in range(8, len(buf) - 3, 4):
        if struct.unpack(">I", buf[n:n + 4])[0] == crc32c(buf[:n]):
            return n
    return None


class NHIRing0Tracer:
    def __init__(self, hv, acio="acio0"):
        self.hv = hv
        self.acio = acio
        self.ident = f"NHIRing0Tracer@{acio}"
        self.nhi = hv.adt[f"/arm-io/{acio}"].get_reg(0)[0]
        dart_path = f"/arm-io/dart-{acio}"
        # The DART is set up on the first doorbell: before that the ACIO may be
        # power-gated, and touching its DART registers then is an external abort.
        self.dart_path = dart_path
        self.dart = None
        self.tx_sid = self._mapper_sid(f"{dart_path}/mapper-{acio}-tx-0", 0)
        self.rx_sid = self._mapper_sid(f"{dart_path}/mapper-{acio}-rx-0", 16)
        self.last_tx = None
        self.last_rx = None
        self.tx_ring = None
        self.rx_ring = None
        self.filter = None
        self.raw = False
        self.zones = []

    # --- plumbing -----------------------------------------------------------

    def _mapper_sid(self, path, default):
        try:
            return self.hv.adt[path].reg
        except Exception:
            return default

    def log(self, msg):
        ts = "" if getattr(self.hv, "host_timestamps", False) else f"[{time.time():.3f}] "
        self.hv.log(f"{ts}[{self.acio} nhi] {msg}", show_cpu=False)

    def start(self):
        for off, fn in ((NHI_TX_RING0 + 8, self.evt_tx), (NHI_RX_RING0 + 8, self.evt_rx)):
            zone = irange(self.nhi + off, 4)
            self.hv.add_tracer(zone, self.ident, TraceMode.SYNC, write=fn)
            self.zones.append(zone)
        self.log(f"tracing ring 0, NHI {self.nhi:#x}, TX SID {self.tx_sid}, RX SID {self.rx_sid}")

    def stop(self):
        for zone in self.zones:
            self.hv.del_tracer(zone, self.ident)
        self.zones = []

    def _ring(self, base_off):
        lo = self.hv.p.read32(self.nhi + base_off)
        hi = self.hv.p.read32(self.nhi + base_off + 4)
        size = self.hv.p.read32(self.nhi + base_off + 0xc)
        return (hi << 32) | lo, size

    def _read(self, sid, iova, size):
        if self.dart is None:
            self.dart = DART.from_adt(self.hv.u, self.dart_path)
        try:
            return self.dart.ioread(sid, iova, size)
        except Exception as e:
            # Page tables may have changed (ACIO power cycle): retry uncached once.
            self.dart.invalidate_cache()
            try:
                return self.dart.ioread(sid, iova, size)
            except Exception as e2:
                self.log(f"DART read of {iova:#x}+{size:#x} (SID {sid}) failed: {e2}")
                return None

    def _slots(self, last, new, nslots):
        if not nslots:
            return []
        if last is None or nslots > 0x400:
            return [(new - 1) % nslots]
        out = []
        i = last
        while i != new and len(out) < nslots:
            out.append(i)
            i = (i + 1) % nslots
        return out

    # --- doorbells ----------------------------------------------------------

    def evt_tx(self, evt):
        prod = (evt.data >> 16) & 0xffff
        base, size = self._ring(NHI_TX_RING0)
        nslots = size & 0xffff
        if (base, size) != self.tx_ring:
            self.log(f"TX ring 0 at {base:#x}, size reg {size:#x}")
            self.tx_ring = (base, size)
            self.last_tx = None
            if self.dart is not None:
                self.dart.invalidate_cache()
        for slot in self._slots(self.last_tx, prod, nslots):
            self._desc("TX", self.tx_sid, base, slot)
        self.last_tx = prod

    def evt_rx(self, evt):
        cons = evt.data & 0xffff
        base, size = self._ring(NHI_RX_RING0)
        nslots = size & 0xffff
        if (base, size) != self.rx_ring:
            self.log(f"RX ring 0 at {base:#x}, size reg {size:#x}")
            self.rx_ring = (base, size)
            self.last_rx = None
            if self.dart is not None:
                self.dart.invalidate_cache()
        for slot in self._slots(self.last_rx, cons, nslots):
            self._desc("RX", self.rx_sid, base, slot, frame=(size >> 16) or 0x100)
        self.last_rx = cons

    def _desc(self, d, sid, base, slot, frame=0x100):
        raw = self._read(sid, base + slot * 16, 16)
        if raw is None:
            return
        phys, w2, w3 = struct.unpack("<QII", raw)
        length = w2 & 0xfff
        eof = (w2 >> 12) & 0xf
        sof = (w2 >> 16) & 0xf
        flags = w2 >> 20
        if self.raw:
            self.log(f"{d} desc[{slot}] {raw.hex()} buf={phys:#x} len={length:#x} "
                     f"sof={sof} eof={eof} flags={flags:#x}")
        rd = length if (d == "TX" and length) else frame
        buf = self._read(sid, phys, rd)
        if buf is None:
            return
        n = _packet_len(buf)
        if n is None:
            self.log(f"{d} slot {slot}: no CRC match (desc len={length:#x} sof={sof}) "
                     f"{buf[:min(len(buf), 64)].hex()}")
            return
        self._decode(d, buf[:n], sof if d == "TX" else (eof or sof))

    # --- packet decode ------------------------------------------------------

    def _decode(self, d, pkt, ptype):
        w = list(struct.unpack(f">{len(pkt) // 4}I", pkt))
        route = ((w[0] & 0x3fffff) << 32) | w[1]
        reply = (w[0] >> 31) & 1
        rest = w[2:]
        tname = PKG_TYPES.get(ptype, f"type{ptype}")

        if len(rest) >= 1 and ptype in (1, 2, 0):
            a = rest[0]
            off = a & 0x1fff
            ln = (a >> 13) & 0x3f
            port = (a >> 19) & 0x3f
            space = (a >> 25) & 3
            seq = (a >> 27) & 3
            data = rest[1:]
            if self.filter and not self._match(route, port):
                return
            # Without a type (RX with no sof/eof), infer from the payload size.
            if ptype == 0:
                tname = "READ?" if len(data) == ln and ln else "WRITE?"
            s = (f"{d} {tname:<6} route={route:#x} port={port} {SPACES[space]:<8} "
                 f"off={off:#x} len={ln} seq={seq}{' reply' if reply else ''}")
            if data:
                s += " data=" + " ".join(f"{x:08x}" for x in data)
            if ptype == 0:
                s += " raw=" + " ".join(f"{x:08x}" for x in w)
            self.log(s)
        elif ptype == 3 and len(rest) >= 1:
            e = rest[0]
            err = e & 0xff
            port = (e >> 8) & 0x3f
            pg = (e >> 30) & 3
            if self.filter and not self._match(route, port):
                return
            self.log(f"{d} ERROR  route={route:#x} port={port} "
                     f"{ERRORS.get(err, err)} pg={pg}{' reply' if reply else ''}")
        elif ptype == 5 and len(rest) >= 1:
            e = rest[0]
            port = e & 0x3f
            if self.filter and not self._match(route, port):
                return
            self.log(f"{d} EVENT  route={route:#x} port={port} "
                     f"{'unplug' if e >> 31 else 'plug'}")
        else:
            if self.filter and not self._match(route, None):
                return
            self.log(f"{d} {tname} route={route:#x} words=" + " ".join(f"{x:08x}" for x in w))

    def _match(self, route, port):
        r, p = self.filter
        if r is not None and route != r:
            return False
        if p is not None and port is not None and port != p:
            return False
        return True


# Keep running tracers across a reload of this script.
_nhi_tracers = globals().get("_nhi_tracers", {})


def nhi_stop():
    for t in _nhi_tracers.values():
        t.stop()
    _nhi_tracers.clear()


def nhi_trace(*acios):
    """Trace ring 0 of the named ACIOs (default acio0), replacing any running tracers."""
    nhi_stop()
    for acio in acios or ("acio0",):
        try:
            hv.adt[f"/arm-io/{acio}"]
        except KeyError:
            # e.g. the port the HV tether uses is pruned from the guest ADT
            print(f"trace_nhi: /arm-io/{acio} not in the guest ADT, skipping")
            continue
        t = NHIRing0Tracer(hv, acio)
        t.start()
        _nhi_tracers[acio] = t


def nhi_filter(route=None, port=None):
    for t in _nhi_tracers.values():
        t.filter = None if route is None and port is None else (route, port)


def nhi_raw(on=True):
    for t in _nhi_tracers.values():
        t.raw = on


if not _nhi_tracers:
    nhi_trace("acio0")
