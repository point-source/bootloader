# DP-over-USB4 trace plan (next HV session)

Goal: answer the Linux agent's DP questions (handoff of 2026-12-17, branch
`usb4/t6041-pcie-tunnel` @ 1e6480c71c, `usb4-notes/dp-tunnel-linux-findings.md`):

1. DCPEXT0 `dcpdptx-port-epic` traffic (connectTo = call 11, both words of command and reply;
   validateConnection, requestDisplay, setHPD, link config), in order.
2. USB4 config accesses to the host DP IN adapter 0:5 (ADP_DP_CS_0..2, DP_LOCAL/REMOTE/COMMON_CAP,
   DP_STATUS_CTRL, ADP_DP_CS_8): first read with DP_COMMON_CAP bit 31 (DPRX_DONE) = 1, and whether
   CMMS (ADP_DP_CS_2 bit 20) is ever set.
3. MMIO writes to ACIO / NHI / atc-phy0 / dpxbar between display HPD and DPRX_DONE.

Optional: a second hotplug on the other left port (atc1) or with a second display (DPIN1), to
disambiguate dpxbar+0x38 = 1 and dpxbar+0x14.

## Already known from run25 (vuart only, no host timestamps)

macOS log order on the first plug: DP paths activated (video/aux, 0:5 -> 1:0xd), startUsingTunnel
on 0:5, nvram write of display-crossbar0, "DP_BW" notification, "finished DPRX polling on DPIn port
[0:0x0:0x5] ... 101ms", and only then the DCPEXT0 "plug_gated: display HPD asserted" lines. DCP log
lines are relayed late, so this does not prove DCP did no AUX before DPRX_DONE. Run 27 settles it.

## Tools (all in the bootloader repo, branch usb4-trace)

- `proxyclient/hv/trace_nhi.py` (new): hooks the ring 0 TX/RX doorbells of acio0 in SYNC mode,
  reads descriptors and buffers through dart-acio0 (TX SID 0, RX SID 16), finds each packet's
  length from its CRC32C and decodes READ/WRITE/ERROR/EVENT with route, port, space, offset, data.
  `nhi_filter(route=0, port=5)` narrows printing; `nhi_raw(True)` dumps descriptors.
  Ring layout was checked against run25 doorbells (TX 10 slots, prod<<16; RX 17 slots, one per write).
  Untested on hardware.
- `trace_dcp.py`: DPTX port service on EP 0x2a; connectTo and validateConnection now hexdump.
  Untested under SPTM.
- `M1N1_HV_HOSTTIME=1` (set by hvrun.sh): host time on every HV log line, same clock as the vuart.
- `hvrun.sh` takes extra run_guest args in `RG_ARGS`.

## Before

- m1n1/development volume as default startup disk (Option at boot, "Always Use").
- Debug cable on the right port, display chain unplugged.

## Run 27: everything at once

1. Boot with the DCP tracer loaded from the start (DCPEXT0 is started at boot, and the AFK ring
   setup is only visible then):

   ```
   TRACE_DCP=dcpext0 RG_ARGS="-m proxyclient/hv/trace_dcp.py" ~/usb4-traces/tools/hvrun.sh 27 serial=3
   ```

   If boot hangs or faults inside the DCP/DART tracer, retry without RG_ARGS (run 28) and skip the
   DCP part.
2. After login, SIGINT run_guest and append to `run27.stdin`:

   ```
   run_script("proxyclient/hv/trace_acio.py")
   acio_trace("acio0", "atc0-dpxbar", "atc-phy0", verbose=1, regs={"acio0": [0, 4], "atc-phy0": [2, 5, 7, 8, 14, 39]})
   run_script("proxyclient/hv/trace_nhi.py")
   cont()
   ```

   verbose=1 is writes only (the NHI doorbells are still in there). The PHY power ranges that froze
   run25 are left out.
3. Plug the chain into the left port (atc0). Wait for the image. No replug.
4. Optional, same session: unplug, wait, plug into the other left port; before that,
   `nhi_trace("acio0", "acio1")` and add "atc1-dpxbar", "atc-phy1" to acio_trace.

## Reading the result

- Find the DP IN adapter's DP capability offset from the cap-chain reads on route 0 port 5 (PORT
  space), then map the offsets to ADP_DP_CS_0..2 / DP_*_CAP / DP_STATUS_CTRL / ADP_DP_CS_8.
- First RX READ of DP_COMMON_CAP with bit 31 set = DPRX_DONE. Compare its host timestamp with the
  DCPEXT0 EPIC lines and the dpxbar / atc-phy0 writes.
- Report as a time-ordered list of raw values with provenance (run27 file and line).

## Status (2026-12-17 evening): done

- Run 33 is the USB4 config/MMIO capture; run 48 is the DCPEXT0 EPIC capture. Write-ups are in ~/usb4-traces/dp-run33 and dp-run48, and on the fork (46730c3a5, 8b85e2221).
- For the next HV session:
  - Use `M1N1_HV_MAX_MEM_GIB=32 M1N1_HV_WDT_CPU=15`, with tools/hvbootloop2.sh and then tools/arm_tracers.sh.
  - Sign in within about 10 minutes, before the login window sleeps.
- trace_dcp: load from boot and apply tools/dcp_txpatch2.py if it is not yet in trace_dcp.py (a7b14936 has it).
