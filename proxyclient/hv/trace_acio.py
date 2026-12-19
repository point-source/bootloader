# SPDX-License-Identifier: GPL-2.0-or-later
#
# Raw MMIO tracer for the USB4 / Thunderbolt blocks (ACIO, the tunnelled PCIe
# root complexes and the Type-C PHYs).
#
# Nothing here has register names yet: the point is to capture what the guest
# does to these blocks while a USB4 device is plugged in, so register maps can
# be written from the traces. Nodes are found by name in the ADT, so the same
# script works on every SoC.
#
# Usage:
#   run_guest.py -m hv/trace_acio.py <macOS kernel>
#
# From the hypervisor shell afterwards:
#   acio_list()                    - show every node that matched and its ranges
#   acio_trace("acio1", "apciec1") - trace only these nodes (stops the others)
#   acio_trace("atc-phy0", "atc0-dpxbar", regs={"atc-phy0": [2, 5, 7]})
#                                  - limit a node to some of its reg ranges
#   acio_trace_all()               - trace every matched node again
#   acio_stop()                    - stop all tracers from this script
#   acio_verbose(n)                - 1: writes only, 2: reads and writes,
#                                    3: same as 2 plus the guest PC
#
# Tracing the PHYs or the DARTs is noisy; they are off by default. Add their
# prefixes to ACIO_DEFAULT_PREFIXES or pass them to acio_trace().

import re
import time

from m1n1.hv import TraceMode
from m1n1.trace import Tracer
from m1n1.utils import irange

# Node-name prefixes under /arm-io that belong to USB4. Matching is on
# "<prefix><index>" with an optional "-suffix", e.g. acio0, apciec1, atc-phy0.
ACIO_ALL_PREFIXES = ["acio", "apciec", "atc-phy", "dart-acio", "dart-apciec"]
ACIO_DEFAULT_PREFIXES = ["acio", "apciec"]


class AcioRawTracer(Tracer):
    """Trace every reg range of one ADT node and log accesses as
    node[reg]+offset. Back-to-back reads of the same register that return
    the same value are folded into a single "repeated N times" line."""

    def __init__(self, hv, devpath, verbose=2, mode=TraceMode.ASYNC, regs=None):
        super().__init__(hv, verbose=verbose, ident=f"{type(self).__name__}@{devpath}")
        self.devpath = devpath
        self.regs = regs
        self.dev = hv.adt[devpath]
        self.label = devpath.rsplit("/", 1)[-1]
        self.mode = mode
        self.zones = []
        self._last_read = None
        self._repeat = 0

    def init_state(self):
        self.state.counts = {}

    def start(self):
        if not hasattr(self.dev, "reg"):
            self.log("node has no reg property, nothing to trace")
            return
        for i in range(len(self.dev.reg)):
            if self.regs is not None and i not in self.regs:
                continue
            addr, size = self.dev.get_reg(i)
            if not size:
                continue
            # regs may map an index to a list of (offset, size) windows
            # inside that range, to trace only part of it.
            windows = [(0, size)]
            if isinstance(self.regs, dict) and self.regs[i] is not None:
                windows = self.regs[i]
            for off, wsize in windows:
                self.zones.append((i, addr + off, wsize))
                self.hv.add_tracer(irange(addr + off, wsize), self.ident, self.mode,
                                   self.evt_raw, self.evt_raw, reg_index=i, base=addr)

    def stop(self):
        self._flush_repeat()
        super().stop()

    def _flush_repeat(self):
        if self._repeat:
            self.log(f"MMIO:   (previous read repeated {self._repeat} more times)")
        self._repeat = 0
        self._last_read = None

    def evt_raw(self, evt, reg_index=0, base=0):
        self._cache.update(evt.addr, evt.data)
        write = bool(evt.flags.WRITE)
        key = (reg_index, evt.addr - base)
        rw = "w" if write else "r"
        self.state.counts[key + (rw,)] = self.state.counts.get(key + (rw,), 0) + 1

        if not write and self.verbose < 2:
            return

        if not write and self._last_read == (evt.addr, evt.data):
            self._repeat += 1
            return
        self._flush_repeat()
        if not write:
            self._last_read = (evt.addr, evt.data)

        t = "W" if write else "R"
        m = "+" if evt.flags.MULTI else " "
        width = 1 << evt.flags.WIDTH
        pc = f" pc={evt.pc:#x}" if self.verbose >= 3 else ""
        # Host time of arrival. Events are batched, so this is only good for ordering
        # against other host-timestamped logs (such as the vuart) to within a batch.
        ts = time.time()
        self.log(f"[{ts:.3f}] MMIO: {t}.{width:<2}{m} {self.label}[{reg_index}]+"
                 f"{evt.addr - base:#07x} @{evt.addr:#x} = {evt.data:#x}{pc}")

    def summary(self):
        """Print how often each register was accessed, busiest first."""
        for (idx, off, rw), n in sorted(self.state.counts.items(), key=lambda x: -x[1]):
            print(f"  {self.label}[{idx}]+{off:#07x} {rw} x{n}")


def _acio_find_nodes(prefixes):
    pat = re.compile(r"^(%s)\d+(-.*)?$" % "|".join(re.escape(p) for p in prefixes))
    nodes = []
    for node in hv.adt["/arm-io"]:
        if pat.match(node.name):
            nodes.append(f"/arm-io/{node.name}")
    return nodes


_acio_tracers = {}


def acio_list():
    for path in _acio_find_nodes(ACIO_ALL_PREFIXES):
        node = hv.adt[path]
        compat = getattr(node, "compatible", ["?"])
        active = " (tracing)" if path in _acio_tracers else ""
        print(f"{path}: {', '.join(compat)}{active}")
        for i in range(len(getattr(node, "reg", []))):
            addr, size = node.get_reg(i)
            print(f"    reg[{i}] {addr:#x} +{size:#x}")


def acio_stop():
    for t in _acio_tracers.values():
        t.stop()
    _acio_tracers.clear()


def _acio_start(paths, verbose, regs=None):
    acio_stop()
    regs = regs or {}
    for path in paths:
        t = AcioRawTracer(hv, path, verbose=verbose, regs=regs.get(path.rsplit("/", 1)[-1]))
        t.start()
        _acio_tracers[path] = t
        print(f"trace_acio: tracing {path} ({len(t.zones)} ranges)")
        for i, addr, size in t.zones:
            print(f"    {t.label}[{i}] {addr:#x} +{size:#x}")


def acio_trace(*names, verbose=2, regs=None):
    """Trace only the named nodes. Accepts either full node names
    ("acio1", "atc-phy0") or bare prefixes ("apciec" = every apciecN).
    regs limits a node to some of its reg ranges, e.g.
    regs={"atc-phy0": [2, 5, 7, 8, 14, 39]}, or as a dict of index to a list of
    (offset, size) windows (None = the whole range), e.g.
    regs={"pmgr": {0: [(0x300, 0x100)]}}. Any node in /arm-io can be named."""
    existing = {c.name for c in hv.adt["/arm-io"]}
    paths = []
    for n in names:
        if n in existing:
            paths.append(f"/arm-io/{n}")
        else:
            paths.extend(_acio_find_nodes([n]))
    if not paths:
        print(f"trace_acio: no nodes matched {names}")
    _acio_start(paths, verbose, regs)


def acio_trace_all(verbose=2):
    _acio_start(_acio_find_nodes(ACIO_DEFAULT_PREFIXES), verbose)


def acio_verbose(level):
    for t in _acio_tracers.values():
        t._flush_repeat()
        t.verbose = level


def acio_summary():
    for t in _acio_tracers.values():
        t.summary()


AcioRawTracer = AcioRawTracer._reloadcls()

acio_list()
acio_trace_all()
