# SPDX-License-Identifier: GPL-2.0-or-later
#
# Trace the RTKit mailboxes of the USB4 coprocessors (acio-cpuN, and the
# Type-C PHY coprocessor acio-phy-cpuN), with the firmware syslog decoded.
#
# The ADT gives these nodes only the mailbox window (base + 0x8000) as
# reg[0] and the CPU control block as reg[1], so ASCRegs is mapped on
# reg[0] with a 0x8000 offset. reg[1] is left untraced.
#
# ACIO syslog buffers live in the coprocessor SRAM. As in the Linux
# thunderbolt/apple.c driver, an IOVA at or above 0x10000000 maps to
# SRAM start + (iova - 0x10000000). The SRAM range comes from
# ACIO_SRAM below (per acio index); unknown buffers are logged raw.
#
# Usage, from the hypervisor shell (it is safe to arm while running):
#   run hv/trace_acio_asc.py      (traces acio-cpu1 and acio-phy-cpu1)
#   asc_trace("acio-cpu0")       - trace another coprocessor
#   asc_verbose(1)               - decoded only (default 2: raw words too)

import struct

from m1n1.hw.asc import ASCRegs
from m1n1.trace.asc import ASCTracer, Management, Syslog, DIR, msg
from m1n1.fw.asc.syslog import Syslog_GetBuf, Syslog_Init, Syslog_Log

SRAM_IOVA_BASE = 0x10000000
# SRAM for acio-cpuN, from the Linux DT ("sram" reg of the cio node).
ACIO_SRAM = {
    "acio-cpu1": (0x389080000, 0x20000),
}


class AcioSyslog(Syslog):
    @msg(8, DIR.RX, Syslog_Init)
    def Init(self, m):
        self.state.count = m.COUNT
        self.state.entrysize = m.ENTRYSIZE
        self.log(f"syslog init: count {m.COUNT}, entrysize {m.ENTRYSIZE}")

    @msg(1, DIR.RX, Syslog_GetBuf)
    def GetBuf(self, m):
        self.log(f"syslog getbuf (fw): size {m.SIZE:#x} dva {m.DVA:#x}")
        if m.DVA:
            self.state.syslog_buf = m.DVA

    @msg(1, DIR.TX, Syslog_GetBuf)
    def GetBuf_Ack(self, m):
        self.log(f"syslog getbuf (ap): size {m.SIZE:#x} dva {m.DVA:#x}")
        self.state.syslog_buf = m.DVA

    @msg(5, DIR.RX, Syslog_Log)
    def Log(self, m):
        try:
            return super().Log(m)
        except Exception as e:
            self.log(f"syslog entry {m.INDEX} not readable: {type(e).__name__}: {e}")
            return True


class AcioASCTracer(ASCTracer):
    REGMAPS = [(ASCRegs, 0x8000), None]
    NAMES = ["asc", None]
    ENDPOINTS = {
        0: Management,
        2: AcioSyslog,
    }

    def __init__(self, hv, devpath, verbose=2):
        super().__init__(hv, devpath, verbose=verbose)
        self.sram = ACIO_SRAM.get(devpath.rsplit("/", 1)[-1])

    def ioread(self, dva, size):
        if self.sram and dva >= SRAM_IOVA_BASE:
            start, length = self.sram
            off = dva - SRAM_IOVA_BASE
            if off + size > length:
                raise ValueError(f"dva {dva:#x} outside SRAM")
            base = start + (off & ~7)
            n = (size + (off & 7) + 7) & ~7
            data = b"".join(struct.pack("<Q", self.hv.p.read64(base + i))
                            for i in range(0, n, 8))
            return data[off & 7:(off & 7) + size]
        raise ValueError(f"no mapping for dva {dva:#x}")

    def handle_msg(self, direction, r0, r1):
        # Never let a message this tracer cannot decode stop the guest.
        try:
            super().handle_msg(direction, r0, r1)
        except Exception as e:
            self.log(f"undecodable message dir={direction} r0={getattr(r0, 'value', r0)} "
                     f"r1={getattr(r1, 'value', r1)}: {type(e).__name__}: {e}")


class MailboxWatchTracer(ASCTracer):
    """Raw mailbox words for a standard ASC (mailbox at reg[0] + 0x8000),
    decoding only the management endpoint. Never reads shared memory, so it
    is safe on any coprocessor; use it to see whether one is active."""
    ENDPOINTS = {0: Management}

    def handle_msg(self, direction, r0, r1):
        try:
            super().handle_msg(direction, r0, r1)
        except Exception as e:
            self.log(f"undecodable message dir={direction}: {type(e).__name__}: {e}")


_asc_tracers = globals().get("_asc_tracers", {})


def asc_watch(*names, verbose=2):
    for name in names:
        if name in _asc_tracers:
            _asc_tracers[name].stop()
        t = MailboxWatchTracer(hv, f"/arm-io/{name}", verbose=verbose)
        t.start()
        _asc_tracers[name] = t
        print(f"watching {name} mailbox at {t.dev.get_reg(0)[0] + 0x8000:#x}")


def asc_trace(*names, verbose=2):
    for name in names:
        if name in _asc_tracers:
            _asc_tracers[name].stop()
        t = AcioASCTracer(hv, f"/arm-io/{name}", verbose=verbose)
        t.start()
        _asc_tracers[name] = t
        print(f"tracing {name} mailbox at {t.dev.get_reg(0)[0]:#x}")


def asc_verbose(v):
    for t in _asc_tracers.values():
        t.verbose = v


def asc_stop():
    for t in _asc_tracers.values():
        t.stop()
    _asc_tracers.clear()


# Set ASC_NO_DEFAULT = True in the shell before loading to arm nothing by
# default (e.g. to use only asc_watch(), which never reads shared memory).
if not _asc_tracers and not globals().get("ASC_NO_DEFAULT"):
    asc_trace("acio-cpu1", "acio-phy-cpu1")
