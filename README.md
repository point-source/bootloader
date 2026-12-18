# USB4 / Thunderbolt work notes (T6041, j614c)

Work-in-progress notes and tools for USB4 PCIe and DP tunnel bring-up on M4 Max (T6041), written with LLM assistance. Not for upstream.

The findings come from m1n1 hypervisor traces of macOS. Those are register, packet and mailbox traces only: no Apple binary was disassembled or decompiled. Payload layouts for the DCP's 26.6 "compact" EPIC format follow Linux's GPL `drivers/gpu/drm/apple/afk.c`.

- `analysis/`: write-ups.
  - `run18-hotplug-ANALYSIS.md`: apciec PCIe tunnel bring-up.
  - `run25-replug-ANALYSIS.md`: NHI ring setup, unplug/replug, crossbar and PHY writes.
  - `DP-TRACE-run33.md`: USB4 config-space sequence for the DP tunnel, and DPRX_DONE timing.
  - `DCP-DPTX-run48.md`: DCPEXT0 DPTX port calls (validateConnection/connectTo arguments) and link callbacks.
- `patches/`: the upstream candidate list (`upstream-candidates.md`, including what should go to upstream m1n1), Linux-side findings, and target notes.
- `tools/`: host-side scripts.
  - `hvrun.sh`: boot macOS under the HV with logging. Put `TARGET_SERIAL=...` in `tools/local.env`, which is not committed.
  - `hvbootloop2.sh`: boot until loginwindow, with panic, stall and watchdog handling.
  - `arm_tracers.sh`: enable the acio1 tracers at the login window.
  - `vuart_reader.py`: timestamped vuart capture.
  - `decode_compact.py`: decode trace_dcp raw dumps in the 26.6 compact EPIC format.
  - `dcp_safe.py` and `dcp_txpatch*.py`: runtime patches for trace_dcp, now folded into a7b14936.
  - HV-shell probe scripts.
  - `wip-debug*.diff`: the uncommitted debug instrumentation in src/.

The matching code is on branch `usb4-trace` of this fork. The Linux side is on point-source/linux `usb4/t6041-pcie-tunnel`.
