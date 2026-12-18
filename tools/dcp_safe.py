# SPDX-License-Identifier: GPL-2.0-or-later
# Make the running DCP tracer log undecodable mailbox messages instead of stopping the guest.
_dcp_orig_handle_msg = getattr(DCPTracer, "_dcp_orig_handle_msg", DCPTracer.handle_msg)
def _dcp_safe_handle_msg(self, direction, r0, r1):
    try:
        return _dcp_orig_handle_msg(self, direction, r0, r1)
    except Exception as e:
        self.log(f"undecodable mailbox message dir={direction} r0={getattr(r0, "value", r0)} r1={getattr(r1, "value", r1)}: {type(e).__name__}: {e}")
DCPTracer._dcp_orig_handle_msg = _dcp_orig_handle_msg
DCPTracer.handle_msg = _dcp_safe_handle_msg
print("dcp_safe: installed")
