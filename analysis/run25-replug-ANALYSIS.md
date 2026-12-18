# run25: plug, unplug and replug of the LG 40WP95C + OWC dock on atc0 (T6041), writes-only trace

Written by an analysis subagent on 2026-12-17 and saved by the main session. No Apple binary was inspected and no web resources were used.

**Correction from the main session:** the report claims that the DT's iommu-map covers only buses 0-14 and 122-127. That is wrong. Commit c9d16db maps every bus from 0 to 127, one entry per bus (SID = bus), so the dock's buses 45-48 are covered.

## Summary

1. **Phases.** The first plug runs from L473 to L34726. The NHI doorbells end at L34722, and dock RID2SID follows at L34723-26.
   - The last 19 writes (L34727-45) are a USB2 PHY power-down, then a power-up that matches the first plug's L483-487.
   - The unplug wrote nothing to the NHI, apciec0, the dpxbar or the CIO PHY, so teardown is power-gating.
   - The replug trace stops just before the CIO PHY power-on (`atc-phy0[39]+0=5`).
   - Run26 then survived a replug with no tracer, so the freeze came from tracing.
2. **RID2SID.** There are four entries, at index 1-4:

   | value | device |
   |---|---|
   | 0x80012e00 | FireWire |
   | 0x80022f00 | xHCI |
   | 0x80033000 | xHCI |
   | 0x80042d00 | i210 |

   - Layout: bit 31 = valid, SID in bits 16 and up, RID in bits 15:0.
   - Index equals SID. Index 0 is unused. Only DMA endpoints get entries; bridges get none.
   - macOS allocates SIDs sequentially from 1. Linux instead takes the SID from the iommu-map (SID = bus) and starts at index 0.
   - With 256 entries, both approaches should work.
3. **PDF.** No per-hop SOF/EOF write appears anywhere in the trace.
   - macOS starts only ring 0. Its only SOF/EOF write is RX0 options +0x14 (0x80014) = 0xffffffff.
   - Every other acio0 write is an ADT tunable. One of them, `fw_int_ctl_management_tunables` at [0]+0x4000..0x416c, is per-hop but fixed.
   - The T8132-style pdf range is not in acio0's ADT reg list. That confirms the "make pdf optional" fix.
   - The IRQ status register 0xd0000 is acked with 0x0fffffff. Linux acks only BIT(idx).
4. **Bring-up compared with run18.** Both have 383 writes, with identical values. The only difference is that link-up handling raced ahead of the Slot Control setup at the end.
5. **DP.**
   - There is no lane switch: the lanes stay in CIO mode. macOS programs a DP PLL ([7]/[8]) and a few PHY enables.
   - The dpxbar is routed to DPIN0 (bit 0). Linux's t602x mux code uses bit 8 (DPPHY).
   - Linux's 12 s teardown is `TB_DPRX_TIMEOUT` = 12000 ms in tunnel.c.
   - "Failed to get dp-phy: -517" is `devm_phy_optional_get("dp-phy")` in dcp.c returning -EPROBE_DEFER.
   - macOS finishes DPRX polling before any crossbar or PHY writes.
   - In the macOS trace, DCPEXT0 drives atc0. The Linux DT ties dispext0 to HDMI and gives atc0 to dcpext1 with mux-index 2.

## Register map for the traced ranges

| tracer name | address | meaning |
|---|---|---|
| acio0[0] | 0x381f00000 | NHI |
| acio0[1..3] | 0x381ac0000 / ac4000 / ac8000 | top / hbw / lbw fabric |
| acio0[4] | 0x381e44000 | PCIe adapter |
| atc-phy0[0] | 0x382a90000 | USB2 PHY: USBCTL 0x0, CTL 0x4, SIG 0x8, MISCTUNE 0x1c |
| atc-phy0[1] | 0x382800000 | +0 = 9 is EVT_USB2_CTL |
| atc-phy0[2] | 0x383000000 | ACIOPHY core |
| atc-phy0[5,7,8,10,14] | | PHY common and PLL blocks (atc-t6040-dp.h offsets) |
| atc-phy0[38] | 0x383140000 | 64-bit commands at +0x8800/+0x8808 |
| atc-phy0[39] | 0x383200000 | CIO PHY power at +0 |
| atc-phy0[41] | 0x380000000 | power-on table |
| atc-phy0[42] | 0x380020000 | the same range as apciec0[5], so writes there are logged twice |
| atc0-dpxbar | 0x38324c000 | display crossbar |

## Unplug and replug (L34727-45)

```
USB2 PHY power-down (most likely the unplug):
  CTL=0x6, USBCTL=0x104, CTL=0xe, CTL=0xf, MISCTUNE=0x208c0813, MISCTUNE=0x608c0813, SIG=0x1c07007 x5
USB2 PHY power-up (start of the replug):
  CTL=0x7, CTL=0x6, CTL=0x4, [1]+0=0x9, CTL=0x4, MISCTUNE=0x408c0813, MISCTUNE=0x8c0813, USBCTL=0x2   <- end of trace
```

## NHI ring 0 setup (L790-804)

```
TX0:
  0x10000=0x18000  0x10004=0x100   (IOVA 0x100_0001_8000)
  0x1000c=0xa      0x10014=0x2     0x10010=0xc0000000
  0xd004c=8        0xd0010=0x1
RX0:
  0x80000=0x80000  0x80004=0x100   0x8000c=0x01000011
  0x80014=0xffffffff               0x80010=0xc0000000
  0xd007c=8        0xd0040=0xc     0xd0010=0x1001
Doorbells:
  TX 0x10008 = prod<<16
  RX 0x80008 = cons
  IRQ ack 0xd0000 = 0x0fffffff
```

## DP modeset writes

```
34609 [14]+0=0x280001
34610-15 [2]+0xc: 0x11833fd0 -> ... -> 0x11833fef
34616 [5]+0=0x17f803    34617 [8]+0x34=0x8010c000
34618-20 [7]+0x80/84/88 = 0x1e0e021c / 0 / 0x644a00
34621-23 [8]+0x08=0x10001  +0x18=0x1e1  +0x00=0x81d5c
34624-25 [7]+0 = 0x10000001 -> 0x10010002
34626-30 [14]+0 = 0x28000d x4 -> 0x29000d
34631-33 [39]+0x14 = 0x90 x3
34634 xbar:
  +04=0x1fe +14=0x1fe +24=0x110
  +08=1 +18=1 +28=1 +34=0 +00=1 +0c=1 +1c=1 +38=1 +2c=1
Earlier, at HPD:
  [14]+0=0x280001, [39]+0x14=0x90 x4, xbar+0x30=0 x2
```

## Actionable items for Linux

1. Make "pdf" optional in thunderbolt/apple.c. On CIO v2, RX options +0x14 is the only SOF/EOF register.
2. DP tunnel:
   - Route the crossbar to DPIN0 with T604x semantics.
   - Provide a PLL-only DP PHY in USB4 mode.
   - Stop DCP from deferring forever on "dp-phy".
   - The 12 s teardown is the DPRX timeout.
3. RID2SID: Linux's bus-keyed SIDs should work. The DT covers buses 0-127; see the correction above.
