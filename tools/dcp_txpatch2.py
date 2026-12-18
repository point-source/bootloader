# SPDX-License-Identifier: GPL-2.0-or-later
# Class-level version of dcp_txpatch: AFK endpoints created after a DCP restart get it too.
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

AFKEp.TxSend85 = msg(0x85, DIR.TX, AFKEPMessage)(_dcp_tx85)
_n = 0
for _ep in dcp_tracer.epmap.values():
    if isinstance(_ep, AFKEp):
        _ep.msgmap[(DIR.TX, 0x85)] = (_types.MethodType(_dcp_tx85, _ep), "TxSend85", AFKEPMessage)
        _n += 1
print(f"dcp_txpatch2: class patched, {_n} live endpoints patched")
