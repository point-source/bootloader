# SPDX-License-Identifier: GPL-2.0-or-later
# Newer DCP firmware signals AP->DCP ring writes with message type 0x85 (as DCP->AP
# does). Read and dump the TX ring on those, so AP commands (e.g. dptx connectTo)
# are captured. Applies to the running DCP tracer's AFK endpoints.
import types as _types

def _dcp_tx85(self, msg):
    self.log(f">TX msg:{msg}")
    if self.txbuf is None:
        self.create_bufs()
    if self.txbuf is None:
        self.log(">TX: no TX ring known")
        return True
    for data in self.txbuf.read():
        self.handle_ipc(data, dir=">")
    return True

_n = 0
for _ep in dcp_tracer.epmap.values():
    if isinstance(_ep, AFKEp):
        _ep.msgmap[(DIR.TX, 0x85)] = (_types.MethodType(_dcp_tx85, _ep), "TxSend85", AFKEPMessage)
        _n += 1
print(f"dcp_txpatch: patched {_n} endpoints")
