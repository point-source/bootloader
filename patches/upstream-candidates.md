# Upstream candidates

These are changes from the USB4 work that should go back upstream. Bootloader
commits live on branch `usb4-trace` in
`~/Documents/Git/Public/bootloader-usb4`; the DT patch lives on branch
`usb4/t6041-pcie-tunnel` in `~/Documents/Git/Public/linux-gravity-dts`.

None of this is pushed yet. Each commit has `Assisted-By: LLM` and is authored
as point-source. Each one needs the operator's review and `Signed-off-by:`
before it can be pushed (see AGENTS.md "Push Discipline").

Clean-room status: the SPTM/hv fixes came from hypervisor debugging. The only
disassembly was local, of the faulting sites, which the AGENTS.md hypervisor
exception allows, so they are not tainted. No Apple binary content is in the
code or the commit messages beyond register and fault descriptions.

## Where they go

The SPTM emulator exists only in GravityLinux/bootloader; Asahi m1n1 has no
SPTM support. So the hv/SPTM fixes go to GravityLinux/bootloader. Pre-SPTM
guests program their own PAC keys, so the PAC-key fix is unlikely to matter to
Asahi m1n1.

## Commits

| Commit | Target | Summary | Tested |
|---|---|---|---|
| 662506a5 | GravityLinux/bootloader | kboot: acio: find the USB4 PCIe tunnel (apciec) node through the ADT `acio-parent` instead of DT aliases | Yes: tunables land in all 3 T6041 tunnel nodes |
| 5eec8c08 | GravityLinux/bootloader | proxyclient: hv: raw MMIO tracer for the ACIO/apciec/atc-phy blocks (`hv/trace_acio.py`) | Yes: used for hotplug traces in runs 18/24/25. Tracing atc-phy during a replug froze the machine, so leave the PHY out of replug traces |
| 3276f370 | GravityLinux/bootloader | sptm: map RO-zone frames writable at EL1 on locked SoCs (SPRR is locked on M4+, so XNU's SPRR-window writes fault) | Yes: M4 Max guest gets past the early panic |
| 7905d2f6 | GravityLinux/bootloader | hv: give secondary CPUs the boot CPU's PAC keys (they start at zero, which caused "JOP Hash Mismatch") | Yes: all 16 cores start, panic gone |
| 38c2fbd4 | GravityLinux/bootloader | proxyclient: hv: cap SPTM guest RAM so the physmap stays below the XNU kernel heap (0xfffffe1000000000). On 128 GiB machines, XNU's heap overlapped the physmap and caused random NVMe "mode not supported" and physical-aperture panics | Yes: no physmap clobbers, boots, survives USB4 replug (run26) Caveat (2026-12-17 runs 27-43): at the auto-cap (~63.7 GiB) boots often hit early kfree/early.kalloc heap panics; 32 GiB (M1N1_HV_MAX_MEM_GIB, bd4f99d7) booted 5/5. The 0xfffffe1000000000 boundary is not a safe limit; fix the cap before upstreaming. |
| 8f72f17a | GravityLinux/bootloader | proxyclient: `M1N1_HEAP_MB` to enlarge the m1n1 heap. HV page tables outgrow 128 MiB on large-RAM SPTM guests ("heapblock: out of memory" on USB4 unplug) | Yes: 512 MiB survives hotplug and replug |
| e895b96c5 (was c9d16db; point-source/linux usb4/t6041-pcie-tunnel) | GravityLinux/linux | arm64: dts: apple: t6041: describe the USB4 PCIe tunnels | Yes, on j614c (7.3.0-tbpcie+): left-port tunnel up in ~1.3 s, dock xHCI/i210/JHL7440 enumerate, DMA works, survives replug. Needs the PDF-optional fix and PCI_DYNAMIC_OF_NODES=n. Right ports untested. |
| ed57181f | GravityLinux/bootloader | hv: time the hv_rendezvous timeout (500 ms) instead of 1e6 polls; M4 Max cores in deep idle missed it under heavy sync tracing ("Failed to rendezvous, missing CPUs") | Yes: runs 47 (failed before) vs 48 (survived 3 replugs with NHI+DCP tracing) |
| ce5cd692 | GravityLinux/bootloader | proxyclient: hv: trace_acio: reg-range selection and host timestamps | Yes (run33/48) |
| dd7aa774 + f4c61356 + 5b810a52 | GravityLinux/bootloader | proxyclient: hv: trace_nhi.py, NHI ring 0 USB4 control packet decoder (squash before upstreaming) | Yes (run33). Known issue: cached DART tables go stale after an ACIO power cycle (TX decode degraded in run48 after replug); invalidate on ACIO wake |
| 2714bd39 | GravityLinux/bootloader | proxyclient: shell: don't crash on callables without __qualname__ | Yes |
| a7b14936 | GravityLinux/bootloader | proxyclient: hv: trace_dcp: survive 26.6 DCP firmware (0x85 TX ring writes, undecodable messages logged not raised) | Yes (run48). Still needs a real 26.6 compact-EPIC decoder (see ~/usb4-traces/tools/decode_compact.py) |
| bd4f99d7 | GravityLinux/bootloader | proxyclient: hv: M1N1_HV_MAX_MEM_GIB and M1N1_HV_WDT_CPU knobs | Yes |

The Linux Thunderbolt "pdf optional" fix is the user's own commit (deaa223ab on
the user's fork), not part of this list.

## Notes for the PRs

- 3276f370 is a workaround: the guest loses RO-zone write protection. A fuller
  fix would emulate the SPRR permission change, but locked SPRR may make that
  impossible.
- 7905d2f6 touches the generic `src/hv.c` secondary bring-up. Its effect on
  unlocked SoCs (M1–M3) isn't tested; there it should be a no-op if the keys
  already match.
- PR #8 (SPTM hv) noted that M4 Max doesn't work. The M4 Max delta is 3276f370,
  7905d2f6, 38c2fbd4 and 8f72f17a. The NVMe failure was the physmap overlap
  fixed by 38c2fbd4, not an NVMe emulation bug.
- 38c2fbd4 is a cap, not a full fix. A proper fix would place the physmap where
  real SPTM does on large-RAM machines. The 0xfffffe1000000000 boundary was
  inferred from where XNU's heap allocations landed; it is not confirmed from a
  definition.
- 8f72f17a only adds a knob. The real fix is to re-coalesce m1n1's split RAM
  page tables when pages return to write-back.

## For upstream m1n1 (AsahiLinux/m1n1) as well as GravityLinux/bootloader

These fixes and tools are not SPTM-specific. Each would need its own clean commit with an operator Signed-off-by, based on m1n1 main.

1. **hv_rendezvous time-based timeout** (ed57181f). The 1e6-poll timeout is about 1 ms on M4-class cores. With synchronous tracers (one rendezvous per proxy exit) it eventually hits "Failed to rendezvous" when a core is in deep idle. That is generic to any HV run that uses SYNC/HOOK tracers on fast SoCs.
2. **shell.py: callables without `__qualname__`** (2714bd39). A crash in run_shell's help builder kills the HV session at the first shell entry, a guest panic included.
3. **HV watchdog report over the USB console.** `hv_wdt_bark` prints breadcrumbs only to the physical UART, which nobody on a USB-tethered setup can see. Also print over iodev, with lock owners, as in the uncommitted debug diff. Plus `M1N1_HV_WDT_CPU` to enable it from run_guest (bd4f99d7). Clean up the SPTM-specific fields before sending upstream.
4. **`M1N1_HEAP_MB`** (8f72f17a). Large-RAM guests outgrow the fixed 128 MiB m1n1 heap through page-table splits. Better long-term fix: coalesce HV page tables.
5. **Host wall-clock HV log timestamps** (`M1N1_HV_HOSTTIME`, in dd7aa774). Helps line up tracer output with other host logs.
6. **trace_acio.py** (5eec8c08, ce5cd692) and **trace_nhi.py** (dd7aa774, f4c61356, 5b810a52). trace_nhi decodes USB4 control packets on NHI ring 0 through the ACIO DART. Squash these before upstreaming. Known issues:
   - invalidate the DART cache on ACIO power-up;
   - the DART must not be touched while the ACIO is power-gated (SError storm).
7. **trace_dcp.py fixes for newer DCP firmware** (a7b14936):
   - 0x85 used for AP->DCP ring writes;
   - undecodable messages logged instead of raised.

   Still missing: a real decoder for the 26.6 "compact" EPIC format. The layout is in Linux's drivers/gpu/drm/apple/afk.c, and `tools/decode_compact.py` is an offline version.
8. **trace_dcp.py runtime robustness in general.** Any exception in a SYNC tracer handler pauses the whole guest in the debug shell. Tracers meant for long captures should catch and log.

Lessons worth writing up for m1n1 docs:
- Under the HV, guest sleep (idle at the login window) panics (PIOGW ADDR_DECODE).
- Verbose boot output on screen stops at "Initializing serial KDP", which looks like a hang. The real progress is only on the vuart.
