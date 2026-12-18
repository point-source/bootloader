# run18: how macOS brings up the apciec0 USB4 PCIe tunnel, compared with Linux pcie-apple.c

Draft written by an analysis subagent on 2026-12-17 and saved unedited at the operator's request.
Not yet verified line by line. One spot check is done: CPU ECAM was seen only on bus 0, and piodma[1]+8 = 0x50228000 decodes to bus 2 dev 5.

Sources:
- `run18.log`, the m1n1 AcioRawTracer output. Line numbers below refer to it.
- `run18.vuart`, the guest kernel log. Read it with `strings`.
- From linux-gravity-dts, branch usb4/t6041-pcie-tunnel, commit c9d16db: `drivers/pci/controller/pcie-apple.c`, `drivers/thunderbolt/apple.c` and `arch/arm64/boot/dts/apple/t6041-usb4.dtsi`.

No Apple binary was disassembled. Everything here comes from MMIO values and the guest's own log.

Region names follow the DT `reg-names`:

| index | name |
|---|---|
| [0] | config |
| [1] | rc |
| [2] | port0 |
| [3] | fabric |
| [4] | debug |
| [5] | the ADT range at 0x380020000. It is **not** in the Linux DT. |
| [6] | ltssm |
| [7] | intr2axi |

The Linux DT's "adapter" entry is acio0 reg[4] (0x381e44000), not apciec0 reg[5].

## 0. Headline findings

1. **macOS never uses CPU ECAM below the root port.**
   - Across the whole run, apciec0[0] only sees bus 0 dev 0, at offsets 0x000-0x8bc.
   - Everything below the root port goes through the **apciec0-piodma** engine. That covers both IOPCIConfigurator passes and every later driver config access.
   - The engine's error-capture register holds ECAM-format addresses: 0x5000_0000 | bus<<20 | dev<<15 | fn<<12. 0x5000_0000 is the low 32 bits of the ECAM CPU base, 0x1c_5000_0000.
   - Linux reads and writes downstream config space with plain CPU loads and stores, through `pci_generic_config_read/write`.
2. **The port bring-up runs after the connection manager (CM) has activated the PCIe path.**
   - The link is up on the first INTSTAT read after LTSSM start.
   - The port had lost its state (APPCLK reads 0x100100: EN off, CGDIS on). macOS redoes the full init on every ACIO wake.
3. **The second-hop path (display → dock) causes no port-register traffic in macOS.** The dock is found only through config-space hotplug handling, using piodma, under the display's PCIe switch.
4. **Linux is missing several macOS writes:**
   - apciec0[5] at ACIO power-on
   - rc+0x74
   - the piodma init
   - the root-port slot, MSI and AER setup

   Linux also does writes that macOS never does: PORT_LINKCMDSTS = ~0, PORT_INTMSK = ~0, and the DBI RO-WR toggle.

## 1. Ordered apciec0 (non-piodma) sequence

### 1a. ACIO power-on

Trace start, L402-L671. In the vuart this is 456.06 s ("processWake / poweredStart / PHY on").

| line | access | Linux equivalent |
|---|---|---|
| 402-411 | apciec0[5]: +0x28 R 0xfc2f W 0; +0x2c R 7 W 0; +0x30 R 0x7f W 0; +0x34 R 0xff W 0; +0x58 R 0x10b W 0 | **None.** This region is not in the DT. These look like enable or mask registers being cleared. They are not W1C, since 0 is written. |
| 412-471 | acio0[1]: +0xc = 2, +0x0 0x50→0x4020, +0x2c 4→0. acio0[2]/[3]: RMW, several 0x8004→0x4 | ACIO rc tunables (`apple,tunable-rc` on the acio node), applied in thunderbolt/apple.c `apple_cio_start` |
| ~560-669 | acio0[0]+0x4058.. = 0x10000002, etc. | NHI tunables |
| 670-671 | **acio0[4]+0x1008 R 0 W 6**. This is the only adapter write in the run. | `apple,tunable-pcie-adapter` on "adapter". Linux applies it later, in `apple_pcie_init` at pcie child probe. Check what the tunable contains. |

After this come about 4757 NHI TX doorbells (acio0[0]+0x10008). They are the discovery of route 0x1 (LG 40WP95C, JHL8440) and route 0x301 (OWC dock). There is no apciec0 access in that stretch.

### 1b. PCIe port bring-up

L18599-L19070. It is one burst, with only 14 NHI doorbells interleaved.

| # | line | access | pcie-apple.c mapping / difference |
|---|---|---|---|
| 1 | 18599 | debug[4]+0x1000 R 1 W 0 | `apple,tunable-debug` (atc-apcie-debug-tunables). Linux applies it once at probe. |
| 2 | 18601-18650 | fabric[3]: reads 0x04..0xc4, then RMW **clear bit 15** (0x8004→0x4) at 0x10, 0x20, 0x2c, 0x38, 0x44, 0x58, 0x64, 0x74, 0x7c, 0x8c, 0x98, 0xa4, 0xb4, 0xbc, 0xc4 | `apple,tunable-fabric`. Check that the copied tunable has these 15 entries (mask 0x8000, value 0). |
| 3 | 18651 | port0+0x140: 0x10→0x11 | Not named in Linux. Probably part of the port tunable (`apcie-config-tunables` → `apple,tunable`). Verify. |
| 4 | 18653 | port0+0x2a0: 0→0xa | Same as row 3 |
| 5 | 18655 | port0+0x1090: 3→2 (clear bit 0) | Same as row 3. It sits next to PORT_T8132_TUNNEL_GATE (0x1088). |
| 6 | 18657 | port0+0x814 (PORT_PERST): 0→1 | **Order differs.** macOS deasserts PERST *before* it sets APPCLK_EN. Linux sets APPCLK_EN, clears CGDIS, and only then deasserts PERST. |
| 7 | 18659 | port0+0x800 (PORT_APPCLK): 0x100100→0x100101 | macOS sets APPCLK_EN but **leaves CGDIS set**. Linux clears CGDIS here, before the ready poll. |
| 8 | 18661 | port0+0x804 (PORT_STATUS): polled until it reads 1 | Same as Linux |
| 9 | 18663-18667 | ltssm+0x20 \|= 2; ltssm+0x1c = 4; ltssm+0x10 = 2; ltssm+0x14 = 1 | Same values, different order. Linux writes 0x10, 0x1c, 0x20, 0x14. macOS writes 0x20, 0x1c, 0x10, 0x14. |
| 10 | 18668 | port0+0x800: 0x100101→0x100001 | macOS clears CGDIS only now, after the ltssm init. |
| 11 | 18670-18683 | config: reads 0x04/0x34/0x40/0x50/0x70; 0x78 0x102010→0x100010 (DevCtl MRRS 512→128); 0x718 0x4000c000→0x40000000; 0x814 0→0x2000f060; **0x8bc read only (0x40)** | `apple,tunable-rc` on "config". macOS **does not** set the DBI RO-WR bit (0x8bc bit 0). Linux sets and clears it around the tunable. Probably harmless. |
| 12 | 18682 | port0+0x4020 = 3 | Same as Linux |
| 13 | 18683 | intr2axi+0x80 = 1 | Same as Linux |
| 14 | 18684-18939 | port0+0x828..0xc24 = 0 (256 RID2SID entries) | Linux's `max_rid2sid = 256` matches. Linux also probes each entry by writing 0xbad1d and reading it back. |
| 15 | 18940 | port0+0x100 (INTSTAT) W 0x80a8d000 | W1C of TUNNEL_ERR, CPL_TIMEOUT, CPL_ABORT, MSI_BAD_DATA, AF_TIMEOUT, LINK_DOWN and LINK_UP |
| 16 | 18941 | port0+0x10c (INTMSKCLR) W 0x80a8d000 | Unmasks the same set. Linux unmasks only LINK_UP, LINK_DOWN and TUNNEL_ERR. Linux also writes INTMSK = ~0, INTSTAT = ~0 and **PORT_LINKCMDSTS (0x210) = ~0**. macOS never touches 0x104 or 0x210. |
| 17 | 18942 | **rc[1]+0x74 = 0xffff** | **None in Linux** |
| 18 | 18943-18980 | piodma init (see §2) | **None in Linux.** There is no piodma in the DT. |
| 19 | 18981-18983 | port0+0x124 (MSICFG) = 1; +0x168 (MSIADDR) = 0xfffff000; +0x16c = 0 | Matches t8132_tunnel_hw and the default doorbell address |
| 20 | 18984-19015 | port0+0x3880..0x38fc = 0x80000020..0x8000003f | MSIMAP for vectors 32..63. Matches Linux with `apple,msi-vector-base = <32>` (msi-ranges start at 2103). |
| 21 | 19016-19066 | Root-port config programming. See the list after this table. | Generic PCI core work. The Linux DT places the 64-bit prefetch window at PCI 0x8_0000_0000 (identity map). macOS gives it 32-bit PCI addresses. |
| 22 | 19067-19068 | port0+0x1088 = 0 (a plain write, not RMW); R port0+0x108c = 0 | PORT_T8132_TUNNEL_GATE. Same as Linux, which does an RMW. 0x108c looks like the gate status. |
| 23 | 19069-19070 | port0+0x80 (LTSSMCTL) R 0, W 1 | Same as Linux |
| 24 | 19073 | INTSTAT reads 0x1000 (LINK_UP) **immediately**. LNKSTA (cfg 0x82) = 0x3101 (DLLLA = 1). | The path was already active, so the link trains instantly. |
| 25 | 19093-19140 | Root-port hotplug and link setup. See the list after this table. | Slot Control and Status respond even though the PCIe cap flags (0x420010) don't advertise a slot. macOS drives root-port hotplug through the root port's own MSI. Linux sets `is_hotplug_bridge` and relies on PORT_INT_LINK_UP/DOWN. |

Row 21, root-port config programming:
- header type 1, buses 0 / 1 / 0x80
- memory window 0x0010_0000-0x3fff_ffff
- **prefetch window 0x4000_0000-0x7fff_ffff** (64-bit type, but placed below 4G)
- IO window off
- command register 0x407
- AER severity and mask
- root-port MSI: 0x52 = 0x81, address 0xfffff000, data 0x20 (vector 32)
- DevCtl 0x5f (MPS 512)
- Slot Control 0x88 = 0x3c0

Row 25, root-port hotplug and link setup:
- Slot Status W1C 0x8
- **Slot Control 0x88 = 0x13e9**: ABP, PDC, HPIE and DLLSC enabled, indicators off
- LinkCtl 0xc00 (bandwidth-management interrupts)
- DevCtl2 0x98 = 0x400 (LTR)
- INTSTAT W1C 0x1000
- Slot Status reads 0x40 (presence detected)
- AER root status (0x130) cleared

### 1c. After bring-up

- **L19140-L24802:** only root-port slot and AER status reads, plus about 1584 NHI doorbells for the DP and USB3 tunnels and CLx. In the vuart this is 457.6 s to 459.8 s: macOS waits about 2.2 s before the first PCI configuration.
- **L25135:** macOS reads cfg 0x19 (secondary bus = 1). **piodma config traffic starts here.**
- **L25152-L25595:** while probing, the root port masks error reporting:
  1. DevCtl 0x5f→0x57 (URRE off) and AER CE mask 0x114 = 0x8000.
  2. Afterwards it clears UE status bit 20 (UR) via 0x104, CE status via 0x110 = 0xa000, and DevSta via 0x7a = 9.
  3. It restores 0x78 = 0x5f.
- **L38071:** once the dock's hierarchy joins, root-port DevCtl goes 0x5f→0x1f (MPS 512→128). This is the second "PCI configuration apciec0".
- After L19140 there is no further access to port0, rc, ltssm or intr2axi.

## 2. apciec0-piodma: a config-space engine that takes one request at a time (not a ring)

**Init (L18943-L18980):**
- piodma[0]+0x8 = 0x3ff
- piodma[2]+0x4 = 0
- piodma[3] (0x38403c000) gets the same clear-bit-15 RMW (0x8004→0x4) as the fabric, at +0x14, +0x1c and +0x24.
- piodma[0]+0x0 goes 2→0. +0x10 and +0x14 go 0xfff3→0xfff2.
- +0x24..+0x40 and +0xf0..+0x10c are zeroed, except +0xf4 = 1.

**Per request (1902 in total):**
- Submit, in this order: +0xd8 = tag (incrementing), +0x50 = 0x100, +0x4c = IOVA A, +0x48 = 0x100, +0x44 = IOVA B, then +0x54 = 0x411 to start.
- Completion:
  - piodma[2]+0: bit 0 = done, bit 1 = error (W1C)
  - piodma[0]+0x4 = 0x41 (W1C)
  - +0xdc holds the completed tag
  - +0xc is a counter that goes up by 0x10000 per op
- Almost every request uses the same two IOVAs (0x80011850 / 0x80008590). The target BDF and register must therefore be in a DRAM descriptor.
- Only one request is in flight at a time, so the engine is used as a doorbell, not as a ring.

**Errors (84):**
- piodma[2] reads 2. piodma[1]+0x4 = 6, +0x8 = the failing address, +0xc = 0x1c.
- Recovery: +0x54 = 7 (abort/flush), piodma[1]+0 toggled 1→0, then a retry. Each failing address is tried 3 times.
- The failing addresses decode to:
  - **bus 2 dev 5..31 fn 0**: empty slots on the JHL8440 switch's internal bus
  - **bus 4 dev 0**: a switch downstream port, probed before the dock link was up

**Hot registers:**
- piodma[0]+0x04: 3551 reads and 3551 writes
- piodma[2]+0x00: 3635 reads and 3635 writes
- +0x44..+0x54, +0xd8 and +0xdc: about 1986 writes each

Traffic runs from L25135 to L56275.

**Why it matters:** config reads to absent devices end in UR/CA. On a tunnel that can go away, they can also time out. macOS keeps these off the CPU, so a failure shows up as a piodma error status rather than a CPU fault. Linux's scan of bus 2 probes devfn 1..31 on the switch's internal bus with plain loads through the same ECAM window.

## 3. Ordering against the Thunderbolt events (vuart)

| vuart time | event | trace |
|---|---|---|
| 456.056-456.104 s | Cable detected, ACIO wake, PHY on, NHI rings allocated | L402-L671: apciec0[5] clears, ACIO rc tunables, NHI tunables, acio0[4]+0x1008 = 6 |
| 456.1-457.5 s | Discovery of routes 0x1 and 0x301, lane bonding, CLx | L671-L18598: NHI traffic only |
| 457.581 s | "activating downstream path SRC [0:0x0:0x3] DST [0:0x1:0x9]" plus the upstream path; startUsingTunnel / clientWillWake | L18599-L19070: full apciec0 bring-up and LTSSM start. **Link up at once.** |
| 457.6-459.8 s | DP and USB3 tunnels, CLx | L19140-L25134: root-port status polls only |
| ~459.8 s | "PCI configuration apciec0", PCIUpAdapter correlation | L25135: piodma config scan begins, UR masked at the root port |
| 459.979-459.984 s | DownAdapter correlation; "activating downstream path SRC [0:0x1:0xa] DST [0:0x301:0x6]" | 41 NHI doorbells interleaved in L25135-L28700. **No port-register access.** |
| later | Second "PCI configuration apciec0" | bus 4 dev 0 UR (L34884), then MPS 512→128 (L38071), then more piodma traffic |

The PCIe path to the first router is therefore active **before** macOS starts LTSSM. The tunnel to the dock needs nothing from the apciec block. It is plain hotplug below the JHL8440 switch.

## 4. Candidate fixes for Linux, ranked

1. **Config accesses below the root port** (`apple_pcie_cfg_ecam_ops` in pcie-apple.c).
   - macOS never uses CPU ECAM for bus 1 and above.
   - First, test from Linux whether CPU ECAM reads of bus 1 work, and what an absent device returns:
     - `config + 0x100000` (bus 1 vendor ID), after link-up
     - `config + (2<<20 | 5<<15)` (an absent device)
   - If either faults or hangs, there are two options:
     - a piodma-backed `pci_ops.read/write` for `bus->number != 0`. The DT would need the four apciec0-piodma ranges and their IRQ.
     - a way to make URs return ~0 without an SError
   - The piodma descriptor format isn't visible in MMIO. Working it out needs a dump of IOVAs 0x80011850 and 0x80008590 from the hypervisor (DART-translated). That is data, not code.
2. **Do the bring-up after the CM activates the PCIe path, and redo it on every ACIO power-up.** This covers `apple_pcie_tunnel_setup_link` and the tunables in `apple_pcie_init`.
   - macOS finds the port reset at wake (APPCLK = 0x100100) and starts LTSSM only once the path exists.
   - Linux applies the debug, fabric and adapter tunables at child probe, and starts LTSSM before `tb_tunnel_pci` exists.
   - At a minimum, make sure the port isn't left half-initialised when the 2 s wait times out.
   - Have the rescan path redo PERST, APPCLK and ltssm if APPCLK reads back with bit 0 clear.
3. **Stop writing `PORT_LINKCMDSTS` (0x210) = ~0 and `PORT_INTMSK` (0x104) = ~0 on the tunneled port**, in `apple_pcie_port_setup_irq`.
   - macOS never touches either register. On the tunnel, 0x210 may be a command register.
   - Instead, do what macOS does: INTSTAT W1C 0x80a8d000, then INTMSKCLR.
4. **Match the macOS clock and PERST order in `apple_pcie_tunnel_setup_link`:**
   1. Write PERST (0x814) = 1.
   2. Set APPCLK_EN *with CGDIS still set*.
   3. Poll 0x804.
   4. Do the ltssm writes: 0x20 |= 2, 0x1c = 4, 0x10 = 2, 0x14 = 1.
   5. Only then clear CGDIS (0x800 → 0x100001).
5. **Add the missing writes:**
   - rc+0x74 = 0xffff, before the MSI setup. Put it in `apple_pcie_port_setup_irq` or at the end of the tunnel setup_link.
   - apciec0 reg[5] (0x380020000) +0x28/+0x2c/+0x30/+0x34/+0x58 = 0 at ACIO power-on. This needs a DT reg entry. It belongs in thunderbolt/apple.c `apple_cio_start`, or in pcie-apple init if the region stays with the tunnel node.
   - piodma[3] +0x14/+0x1c/+0x24: clear bit 15. Cheap, and harmless even if piodma goes unused.
6. **Verify the copied tunables** by dumping `/proc/device-tree/.../apple,tunable*`. They should produce the values below; hard-code any that are missing.
   - debug+0x1000 &= ~1
   - fabric: clear bit 15 at the 15 offsets in §1b row 2
   - port0: 0x140 |= 1, 0x2a0 = 0xa, 0x1090 &= ~1
   - config: 0x78 MRRS → 128, 0x718 &= ~0xc000, 0x814 = 0x2000f060
   - adapter (acio0[4]): +0x1008 = 6
7. **Check the outbound windows in the DT `ranges`.**
   - macOS places the root port's prefetchable window at PCI 0x4000_0000-0x7fff_ffff (below 4G), and the non-prefetchable window at 0x0010_0000-0x3fff_ffff.
   - The ECAM base appears as 0x5000_0000 on the fabric side, which suggests the fabric keeps only the low 32 bits.
   - If so, Linux's identity-mapped 64-bit range (PCI 0x8_0000_0000) would put BARs where CPU accesses never arrive.
   - Compare against the ADT `ranges` of apciec0 and pcic0-bridge. This only matters once enumeration works.
8. **Lower priority:**
   - Root-port hotplug through Slot Control 0x13e9 and the root port's own MSI (vector 32)
   - Masking UR reporting during the scan (DevCtl URRE off, AER CE mask), as macOS does
   - The DBI RO-WR toggle at 0x8bc, which is unnecessary

Already consistent with macOS, no change needed:
- MSIADDR 0x168/0x16c
- MSICFG 0x124 = 1
- MSIMAP 0x3800 + 4*vector for vectors 32..63
- RID2SID at 0x828 (256 entries)
- 0x4020 = 3
- intr2axi+0x80 = 1
- TUNNEL_GATE 0x1088 cleared before LTSSMCTL = 1

## Update (run24, 2026-12-17): candidate fix #1 is ruled out

With the tunnel up under the hypervisor (guest paused), plain CPU ECAM reads through apciec0 config at 0x1c50000000 work for every bus below the root port. An absent device returns 0xffffffff with no fault, and no SError followed after resuming.

The tree as read by the CPU:

| BDF | Device |
|---|---|
| 01:00.0 / 02:00-04.0 | 8086:0b26 (JHL8440 in the display) |
| 2b:00.0 / 2c:00-04.0 | 8086:15d3 (Alpine Ridge in the OWC dock) |
| 30:00.0, 2f:00.0 | 1b73:1100 xHCI |
| 2e:00.0 | 11c1:5901 FireWire |
| 2d:00.0 | 8086:1533 i210 NIC |

macOS's use of piodma is therefore a choice it makes, not a requirement. Focus next on the bring-up order and timing (#2-#4) and the windows (#7).
