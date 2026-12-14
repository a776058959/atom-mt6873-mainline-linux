# Project status

Baseline: Linux stable `v6.18.59`.

The default branch is a safe, all-disabled display topology. Hardware that was
validated during staged development is not automatically enabled here.

Device identity currently distinguishes the MT6873-family platform strings
from the MT6875 hardware variant. Android reports `ro.soc.model=MT6875`, and
the vendor GPU selector observed `segment_id=3`, which maps to its MT6875T
five-shader-group path.

## Completed with hardware evidence

### Boot and recovery flow

- Mainline v6.18.59 boots to an initramfs using a recovery-only image.
- Diagnostic logs can be collected through pstore/expdb.
- Original recovery is restored and hash-checked after tests; protected
  partitions remain unchanged.

### UART and clocks

- MT6873 topckgen, infracfg and apmixed clock providers bind.
- UART0/UART1 bind to `mt6577-uart`; the ttyS0 console registers.

### UFS

- `ufshcd-mtk` and `ufs_mtk_phy` probe successfully.
- Three Micron UFS LUNs enumerate.
- The mainline GPT view matches all 60 Android partition names.
- Repeated 4 KiB reads are stable.
- Four `super` ext4 extents can be mounted read-only, read and unmounted
  cleanly.

Not verified: writes, journal replay, encrypted userdata, suspend/resume,
error recovery and the residual UIC `PA_TXHSADAPTTYPE` behavior.

### USB host

- `xhci-mtk` probes and creates USB2 and USB3 root hubs.
- USB PLL and SSUSB gate clocks are acquired.

Not verified: external device enumeration, real host transfers, hotplug,
role switching or suspend/resume.

### USB device

- MTU3 peripheral-only high-speed mode works.
- Type-C/PHY session and analog tuning are applied.
- Windows enumerates the CDC ACM gadget.
- Bidirectional host/device data transfer succeeds.

Not verified: USB3 gadget, other gadget functions, hotplug, role switching or
suspend/resume.

### GPU prerequisites

Prepared, built, schema-checked and flashed to recovery for a read-only
provider probe:

- MT6873-family SPMI master clock and MT6315 VGPU regulator provider;
- MFGPLL/MFG mux and `mediatek,mt6873-mfgcfg` BG3D gate;
- default-off MFG0 through MFG6 power domains with VGPU and VSRAM supplies.
- `mediatek,mt6875-mali` binding and Panfrost data for one regulator and five
  GPU power domains;
- clock-provider root matching for either `mediatek,mt6875` or
  `mediatek,mt6873`;
- a complete MT6875T GPU DT node that remains `disabled` and drops the invalid
  inherited MT8192 OPP table.

The GPU/Panfrost consumer is intentionally still disabled. The device reports
an MT6875T five-shader-group GPU segment, and all MFG power domains remained
off during the provider test.

Build Mainline run `46288340611` and DT Check run `46288285093` succeeded.
The V90 recovery-only image passed 32 structural/topology checks and was
written only to `recovery`. V90 then booted: SPMI, MT6315, MFG clock and the
default-off MFG domains were present, while GPU remained absent. It exposed an
invalid SPMI assigned-parent and a missing BG3D clock caused by a zero-based
clock allocation mismatch. V91 fixes both; Build Mainline run `46352999734`
and DT Check run `46353002769` succeeded and its recovery image passed 32
checks. V91 was then flashed only to `recovery` and booted manually.

V91 hardware evidence confirms `spmi-mtk`, SPMI client `0-07`
(`mt6315-regulator`), `clk-mt6873-mfg` and `mfg_bg3d` without the previous
reparent error. VGPU and VSRAM read 750000 uV with no Linux regulator users;
MFG0 through MFG6 remained `off-0`; and the disabled GPU device was absent.
This validates the provider prerequisites, not GPU power sequencing, OPP,
firmware, Job Manager or rendering.

The original recovery image was restored after the V91 probe. The next prepared
source change enables the GPU node at the verified 358 MHz clock through the
BG3D gate, without OPP or voltage changes. This was subsequently run as the
V92 recovery-only Panfrost probe; it is not a completed GPU enablement by
itself.

The recovery-only V92 probe then booted. Panfrost bound to `13000000.gpu`,
identified `mali-g57`, reported `shader_present=0x50045`, enabled the BG3D
gate, registered its three IRQs and created `/dev/dri/card0` plus
`/dev/dri/renderD128`. After probe, runtime autosuspend left MFG0 through MFG6
off; `Vgpu` remained enabled with one user while `vsram_others` was disabled.
Runtime resume, Job Manager submission, OPP and rendering were unverified at
this stage; V96–V129 later verified all four.
The original recovery was restored after evidence collection.

A runtime-resume probe image was later written on the same kernel/DTB and run
on hardware.

That run succeeded: forced `power/control=on` produced runtime `active`, all
MFG domains on, VGPU with two users and VSRAM with one user; restoring `auto`
returned the domains to off and VSRAM to disabled. Job Manager submission,
OPP and rendering were later verified by V96–V129; system suspend/resume
remains unverified.

V94 reused the same kernel/DTB and ran Weston's headless GL path from the Arch
rootfs. Panfrost still probed normally, but Weston stopped before context
creation with `EGL surfaceless platform cannot be used`. The rootfs Mesa vendor
library exists while the libglvnd `egl_vendor.d` configuration is absent, so
`EGL_EXT_platform_base` was not exposed. `weston-simple-egl` never ran and
Panfrost IRQ counters stayed at zero.

V95 attempted to fix the userspace EGL selection by pointing
`__EGL_VENDOR_LIBRARY_FILENAMES` at `libEGL_mesa.so.0` and removing the global
surfaceless override. The V95 boot still failed with the same error: libglvnd
expects that variable to name a vendor JSON config file, not the shared library
itself.

V96 creates `/mnt/weston-runtime/50_mesa.json` pointing to the Mesa library and
sets the variable to that JSON file. It passed 38 structural checks and was
written only to `recovery` with matching readback hashes, then booted.

V96 reached OpenGL ES 3.1 with `GL renderer: Mali-G57 MC5 (Panfrost)`.
Weston's headless GL compositor and `weston-simple-egl` remained alive for the
20-second client interval. Panfrost job IRQs advanced from 107 to 4907 and
reached 5099 after the client stopped; the MMU IRQ advanced to 2. No Panfrost
fault, GPU reset, job timeout, MMU fault or OOM was logged.

During the active client snapshot, MFG0 through MFG6 were on, VGPU read 750000
uV with two users and VSRAM read 750000 uV with one user. After the client
stopped, the domains returned off, VSRAM was disabled and VGPU remained enabled
with one user. This proves GLES context creation, sustained GPU job completion
and the power-state transitions, not pixel correctness or KMS scanout.

### GPU OPP and MFG DVFS

V101 matched all eight MT6875T OPP entries against the live regulator:
358/562500, 440/587500, 523/600000, 605/612500, 688/625000,
772/668750, 855/700000 and 902/718750 (Hz/uV). Sixteen manual
ascending/descending transitions succeeded with VSRAM fixed at 750 mV.

V102/V103 showed that four or eight default 250x250 EGL clients do not raise
`simple_ondemand`. V104 used four fullscreen clients with vsync disabled; the
governor reached 902 MHz/718750 uV, but Panfrost timed out, reported
`DATA_INVALID_FAULT` and reset the GPU about 1.4 seconds later.

V105 pinned 902 MHz/718750 uV at boot. Four fullscreen clients then ran for
15 seconds without fault, timeout or reset, and job IRQs reached 70117.
Restoring 358 MHz/562500 uV also succeeded. This isolates the failure to the
runtime MFGPLL transition, not the 902 MHz OPP itself.

V106 added an MFG mux rate-change notifier that parks `mfg_pll_sel` on
`mfg_ref_sel` during PLL changes, but the board still reset. `mfg_ref_sel`
read back at 218400000 or 604999878 Hz, not 26 MHz, so the parking parent was
still a high-rate PLL.

V107 put `assigned-clocks` on the topckgen node itself. V108 moved the same
properties to the `mfgcfg` consumer node. Both builds passed DT checks, but
the board still reset and `mfg_ref_sel` did not become 26 MHz. `clk-conf.c`
skips assigned clocks whose provider is the node being probed.

V109 set the parent directly from the topckgen probe after registering the
provider. The new `clk_dbg` output showed
`mfg_ref_sel parent=univpll_d6 rate=357999878`: clk framework had reparented
it again to satisfy the 358 MHz rate request. The board still reset.

V110 adds patch 0064, which limits `mfg_ref_parents[]` to `clk26m` only, so
the rate request must use `mfgpll_ck` while the parking path stays at 26 MHz.
Build Mainline `46455252383` and DT Check `46455259853` succeeded. V110 then
booted and confirmed `mfg_ref_sel parent=clk26m rate=26000000`: the automatic
governor completed 16 transitions, reached 902000000 Hz/718750 uV, kept all
four fullscreen clients alive, advanced the Panfrost job IRQ to 85112, and
produced no timeout, fault or reset.

V111 reuses the V110 kernel and DTB with three load/idle rounds. Both recovery
attempts produced no controlled log; expdb recorded watchdog resets
(`wdt_status 0x5/0x6`), but the user notes that recovery entry may not have
succeeded, so the failure cannot be attributed to the script or `kill -9`.
V112 uses two rounds, waits five seconds after SIGTERM and drops the large
Weston/client log dumps. It completed both rounds at 902000000 Hz/718750 uV, returned to
358000000 Hz/562500 uV after each idle period, and advanced job IRQs to
107092 without a timeout, fault or reset.

V113 keeps the same kernel/DTB and gentle cycle, adding compact
VGPU/VSRAM/MFG0..6 snapshots after each load and idle phase. Image
`b62d00ba...` completed both rounds: load phases read 902000000 Hz/718750 uV,
VSRAM enabled at 750000 uV, MFG0..6 on; idle phases read 358000000 Hz/562500
uV, VSRAM disabled, MFG0..6 off. Job IRQs reached 113893 with no fault.
V114 repeats the flow with three gentle rounds; image `1e6385d6...` is
complete on hardware: every round reached 902000000 Hz/718750 uV with VSRAM
enabled at 750000 uV and MFG0..6 on, then returned to 358000000 Hz/562500 uV
with VSRAM disabled and MFG0..6 off. Job IRQs reached 165273 with no fault.
V115 runs one 60-second sustained 902 MHz load phase; image `ef1b64b6...`
completed it: 20 probes all read 902000000 Hz/718750 uV, all four clients
stayed alive, job IRQs reached 271768, VSRAM stayed enabled at 750000 uV
with MFG0..6 on, and the idle phase returned to 358000000 Hz/562500 uV with
VSRAM disabled and MFG0..6 off. No fault, timeout or reset occurred.

V116–V120 are the early DRM/llvmpipe path, later superseded by the Mesa
KMSRO work in V124 and the verified client paths in V127/V129. V116 switches
Weston from headless to the DRM backend targeting
`/dev/dri/card1` with the GL renderer, enables the backlight and logs the DRM
cards. The kernel registered card1 through mediatek-drm, but Weston through
seatd could not open it (`no drm device found`). V117 uses
`--launcher=direct`, but this Weston build still selected libseat and failed
to open card1. V118 probes card0/card1 permissions and direct `open()`
access, then tries `--drm-device=card1`; image `a9645ffe...` was later run.
It opened card1 and initialized EGL/GL, but selected llvmpipe
and then failed because no input devices were available. V119 adds
`--continue-without-input` to test the display/KMS path first; image
`7d6ce4bf...` brought up DSI-1 at 1080x2400@63.3 and enabled the output.
Four clients stayed alive, but `job_irq=0` and the GPU stayed at 358 MHz:
Weston used llvmpipe and the clients did not submit Panfrost jobs. V120
restores the per-client log dump to identify the client renderer; image
`9c14f600...` confirms the clients tried Zink and failed to use Panfrost.
`libweston-15` has no separate render-device option; the GL renderer uses the
display DRM fd. That early llvmpipe limitation was later resolved through
Mesa KMSRO and explicit DMA-BUF clients, not by adding a MediaTek render node.

V121 takes the Mesa KMSRO route and performs a read-only probe of the DRM
node ownership/permissions, Mesa DRI drivers, EGL vendor JSON and Mesa
environment variables to confirm whether a MediaTek KMS + Panfrost render
pairing is available. It confirmed card0/renderD128=panfrost and
card1=mediatek-drm, all 0600 root:root; the chroot probe could not run
because the Arch rootfs has no `/bin/sh`. V122 reads `/arch/usr/lib/dri`
and the EGL vendor JSON directly: `mediatek_dri.so`, `panfrost_dri.so`,
`libEGL_mesa.so.0` and `libgbm.so.1` are present, while
`/usr/share/glvnd/egl_vendor.d` is missing. V123 confirms both DRI drivers
contain `kmsro`. V124 forces `MESA_LOADER_DRIVER_OVERRIDE=mediatek` and
Weston reports `GL renderer: Mali-G57 MC5 (Panfrost)` with DSI-1
1080x2400@63.3 scanout, job IRQ 66110 and 902 MHz reached. Client
`weston-simple-egl` still logs `DRM_IOCTL_MODE_CREATE_DUMB failed`.

V125 forces `EGL_PLATFORM=wayland` for the clients; Weston remains on
Mali-G57 MC5 (Panfrost), DSI-1 scanout stays enabled, all four clients stay
alive and the load phase reads 902000000 Hz/718750 uV with job IRQ 61902.
The client DUMB error was unchanged at this point. V127 and V129 later
verified the shm and dmabuf client paths; the `simple-egl` DUMB path is a
separate Mesa/client limitation.

V126 confirms the Arch rootfs has no strace/lsof and the client logs begin
and end at `DRM_IOCTL_MODE_CREATE_DUMB failed`, which is Mesa renderonly
creating a scanout buffer on card1. V127 uses four `weston-simple-shm`
clients: all stay alive, Weston remains on Mali-G57 MC5 (Panfrost), DSI-1
stays at 1080x2400@63.3, job IRQ reaches 8961 and no DUMB errors occur. The
panel/KMSRO path is functional. V129 later verified the dmabuf client path;
the `simple-egl` renderonly/DUMB path remains a separate client limitation.
The user visually confirmed four animated colored
windows on the physical panel (two separate and two overlapping), which is
direct pixel-output evidence for Panfrost + KMSRO + DSI-1.

V128 uses four `weston-simple-dmabuf-egl` clients. Weston remains on
Mali-G57 MC5 (Panfrost) with DSI-1 scanout and job IRQ 113, but all clients
exit with `failed to get gbm_bo_handle`. The clients inherited the global
`MESA_LOADER_DRIVER_OVERRIDE=mediatek` used by Weston for KMSRO, so their
render-node GBM device did not load Panfrost. This is not a kernel
DMA/IOMMU fault. V129 overrides the variable to `panfrost` for the clients
only. On hardware all four clients stayed alive, each held `renderD128`
descriptors, Weston remained on Mali-G57 MC5 (Panfrost) with DSI-1
scanout, and job IRQ rose to 8543 with no GBM/DUMB error, GPU fault or
IOMMU fault. The user visually confirmed four black-background windows
with moving colored blocks (two separate and two overlapping). The full
Panfrost -> DMA-BUF -> Weston -> MediaTek KMSRO -> DSI-1 path is verified
for this client.

V130 is a diagnostic build with `CONFIG_DMA_API_DEBUG=y` and
`CONFIG_IOMMU_DEBUGFS=y`. It completed two rounds of four
`weston-simple-dmabuf-egl` clients (eight clients total, all alive) at
902 MHz/718750 uV; job IRQ reached 20506. UFS performed 32 4 KiB reads
before and after the clients with identical hashes, dma-buf returned to
0 objects/0 bytes, and no `DMA-API:` error, GPU fault or IOMMU fault was
reported. `/sys/kernel/debug/iommu` exists but mtk-iommu exposes no
driver-specific entries, so V131 will read the explicit DMA-API counters
and M4U/IOVA information separately.

V131 reuses the V130 kernel with a shorter one-round dmabuf/UFS stress. All
four clients stay alive at 902 MHz/718750 uV, job IRQ reaches 8449, and the
idle state returns to 358 MHz/562500 uV. The explicit DMA-API counters read
`error_count=0`, `all_errors=0` and `disabled=N`; `num_errors=1` is only
the “show at most one error” threshold, not an error count. UFS again
performed 32 4 KiB reads with identical hashes, dma-buf returned to
0 objects/0 bytes, and `/sys/kernel/debug/iommu` contains only `.` and
`..` because mtk-iommu exposes no driver-specific entries. The first
GPU/display + UFS DMA round is therefore closed; USB DMA and
suspend/resume remain.

V132 reuses the same diagnostic kernel for a minimal CDC ACM gadget
(`1d6b:0104`). Windows enumerated it as COM10 and all three
`ATOM-V132-PING`/`ATOM-V132-ACK` exchanges passed; the device UDC reached
`configured / high-speed` and `cdc_ack_count=3`. DMA-API stayed at
`error_count=0`, `all_errors=0`, `disabled=N`, dma-buf remained 0
objects/0 bytes, and no USB/GPU/IOMMU fault occurred. USB gadget DMA is
now covered; USB Host enumeration, M4U page-table inspection and
suspend/resume remain.

V138 brings up the USB host path. The host-mode DTB removes the
MT8192 `assigned-clocks` from the xHCI node, uses the current GIC's
4-cell `interrupts`, and feeds `usb-otg-vbus` into xHCI `vbus-supply`.
On hardware xHCI registered buses 1 and 2 with IRQ 313, OTG VBUS came
up at 5.05 V with one user, and a SanDisk Extreme Pro enumerated at
high speed as `/dev/sdd` (`removable=1`, 250085376 sectors). Reading
the first 4 KiB succeeded with SHA-256 `8dc1b4a7...` and DMA-API
`error_count=0`; no USB/GPU/IOMMU fault occurred. USB host enumeration
and U-disk read DMA are now covered. USB3 devices, hotplug, writes,
M4U page-table inspection and suspend/resume remain.

### PMIC, I2C5 and MT6360

- MT6359 regulator/MFD infrastructure probes.
- I2C5 and MT6360 MFD, charger and TCPC probe.
- Type-C port/partner registration and live I2C IRQ activity were observed.

Not verified: complete power-delivery negotiation, role reversal, VBUS
sourcing, charger current control and suspend/resume.

## Display staging

### Stage A: complete on hardware

Only these nodes are enabled in the Stage A DTB:

```text
mipi_tx0   okay
DSI host   okay
panel@0    disabled
```

Observed:

- `11e50000.dsi-phy` binds `mediatek-mipi-tx`.
- `14010000.dsi` binds `mtk-dsi`.
- DSI IRQ registration succeeds.
- MMSYS `mm_dsi0` and `mm_dsi_dsi0` are acquired.
- The DISP power domain is on and contains the DSI device.

This is not proof of PLL lock, DSI packet transfer or screen output.

### Stage B: complete on hardware

The panel probe stage changes only `panel@0` to `okay`. It is intended to
verify:

- driver binding for `panel-samsung-s6e8fc01`;
- acquisition of the `ldo_vibr` regulator;
- acquisition of GPIO 29 and GPIO 42;
- successful `mipi_dsi_attach()`.

Observed:

- `14010000.dsi.0` bound `panel-samsung-s6e8fc01`;
- the panel acquired the MT6359 VIBR regulator without enabling it;
- GPIO29 and GPIO42 were acquired and remained low;
- successful probe proves `mipi_dsi_attach()` returned zero;
- no panel probe or deferred-probe error was logged.

Probe does not run panel prepare/display-on. Screen output remains a later
stage.

### Stage C0: SMI provider probe complete on hardware

The inherited MT8192 SMI common and LARB0/LARB1 nodes are replaced with
MT6873-specific providers at the same addresses. MT6873 register defaults,
bus selection, LARB OSTD data and threshold/SW-flag settings come from the
vendor source.

IOMMU, OVL, RDMA and all display traffic remain disabled. Vendor LARB0 has an
additional WRR setup that upstream `mtk-smi` does not yet model; traffic must
not be enabled until that is resolved.

Public `DT Check` run `45943655920` and `Build Mainline` run `45944032565`
completed successfully. The latter compiled `mtk-smi.o` and generated:

```text
Image.gz sha256  2a814bb32bc78a4e7330fc2ab18399ba2ef163e22fcc9b7a507088f43a914e19
DTB sha256       b333db80ed5bf9a46a62c1a61658df3fb0e4df879c349ceb87e85782db94a7d9
```

The DTB still has 337 nodes; only the reviewed SMI common/LARB0/LARB1 nodes
changed relative to Stage B. Later Stage C1 hardware diagnostics directly
observed `14002000.smi` bound to `mtk-smi-common` and both reviewed LARBs bound
to `mtk-smi-larb`, with no deferred-probe entry.

### Stage C1: main IOMMU provider probe complete on hardware

The inherited MT8192 IOMMU node is replaced with `mediatek,mt6873-m4u` at the
vendor-confirmed main address. This stage intentionally uses one bank and one
IRQ, matching current MT6873 vendor kernels; the legacy bank1-3 nodes are not
reinterpreted as independent page-table engines.

Only LARB0 and LARB1 are connected to the provider. No device has an `iommus`
consumer, and OVL/RDMA remain disabled.

Public `DT Check` run `45947473666` and `Build Mainline` run `45947477132`
completed successfully. The latter compiled `mtk_iommu.o` and generated:

```text
Image.gz sha256  84c5d3f222a3aa0c02c6ce903799824d9689bdea84db7188a624016772ad7dd6
DTB sha256       59e62d69a097639567b9902aa506c53d27d1c6ae282309409a39702d1e300e2e
```

The DTB still has 337 nodes. Hardware IOMMU probe, DMA mapping, TLB behavior
and traffic behavior were initially not tested.

The initial recovery diagnostics had `CONFIG_PSTORE_CONSOLE=n`,
`CONFIG_PSTORE_PMSG=n` and `CONFIG_PSTORE_RAM=m`, so a successful run could
not preserve its log. The config fragment and build gate now force all three
to `y`; the next hardware run uses this rebuilt kernel.

The first pstore-enabled run then caught the IOMMU probe bug directly:
`mtk_iommu_probe+0x248` dereferenced a null shared page-table list because the
MT6873 data inherited `SHARE_PGTABLE` without `.hw_list`. The single main
IOMMU no longer enables that flag.

The rebuilt recovery-only image then completed the provider probe:

- `14002000.smi` bound `mtk-smi-common`;
- `14003000.larb` and `14004000.larb` bound `mtk-smi-larb`;
- `1401d000.m4u` bound `mtk-iommu`;
- both LARBs bound as IOMMU components;
- no SMI/IOMMU deferred-probe entry was captured.

The providers remained runtime-suspended because no device consumes
`#iommu-cells` yet. This does not prove DMA mapping, TLB operations, fault
recovery, SMI traffic or display output.

### Stage C2a: OVL/RDMA provider probe complete on hardware

Stage C2a enables only OVL0, OVL0-2L and RDMA0. The nodes use explicit MT6873
compatibles with narrow MT8192/MT8183 driver-data fallbacks, verified MT6873
clock IDs, DIS power domain 17 and the reviewed IOMMU port IDs.

Empty graph ports satisfy the upstream bindings without declaring a live
display route. Color, CCORR, AAL, gamma, postmask, dither, OVL2-2L, RDMA4 and
the DRM component master remain disabled.

Public final-branch `DT Check` run `45990749452` and `Build Mainline` run
`45986850835` completed successfully. The earlier DT run `45986324981`
produced the same Build Mainline input tree before a whitespace-only cleanup
of the binding patch file:

```text
Image.gz sha256  af8356e0209b3b367d4e19cce5a5bacbe0c11a29f6039d0a9e7d0e5270a00389
DTB sha256       81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

The recovery-only V61 image passed 57 static assembly checks and has SHA-256
`f7a2763726a30003499c2ceb713f8192a1ac8a012e89ee51483b358f04534a2f`.
It was then run once on the phone and restored afterward.

Direct hardware observations:

- OVL0 and OVL0-2L bound `mediatek-disp-ovl`;
- RDMA0 bound `mediatek-disp-rdma`;
- OVL0/RDMA0 linked to LARB0 and OVL0-2L linked to LARB1;
- all three consumers joined IOMMU group 0 with type `DMA`;
- the three display IRQs were registered and had zero occurrences;
- the DISP power domain was on; idle providers remained runtime-suspended;
- no DRM card was created, enforcing the no-scanout boundary.

The log and analyzer passed all V61 gates. The original recovery was restored
and every protected partition hash was revalidated.

DMA mapping, TLB invalidation, OVL/RDMA traffic, DRM component binding and
scanout were unverified at Stage C2a. Stage C2b and V127/V129 later verified
basic DRM binding and DSI scanout; DMA mapping, TLB behavior and error
recovery remain open.

### Stage C2b: V62 found a missing mutex component mapping

Stage C2b adds an MT6873 DRM component master with the vendor-confirmed direct
primary path `OVL0 -> RDMA0 -> DSI0`. It also adds the vendor-defined
`MMSYS_OVL_CON.CON_OVL0 = 1` route required for the direct OVL-to-RDMA
selection.

Public `DT Check` run `46019618614` and `Build Mainline` run `46019616018`
completed successfully on the final C2b branch:

```text
Image.gz sha256  40257fc290f2fdf86e865b50db7b2548c681bae1093ad3f59661cb538db85c82
DTB sha256       81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

The recovery-only V62 image passed 59 static checks and has SHA-256
`0eb1ddfebced6c4ab3dfec2ca6534e4e68d405814eb8c47b0ed20b6d751db41f`.
It writes a white frame through `/dev/fb0` under both a write timeout and an
independent 60-second watchdog.

V62 was written and tested on hardware. OVL0, OVL0-2L, RDMA0, DSI, DSI PHY and
the panel all bound, and all three memory consumers remained in IOMMU group 0.
The DRM master did not bind:

```text
mediatek-drm mediatek-drm.7.auto: Adding component match for /soc/ovl@14005000
mediatek-drm mediatek-drm.7.auto: Adding component match for /soc/rdma@14007000
mediatek-drm mediatek-drm.7.auto: Adding component match for /soc/dsi@14010000
mediatek-drm mediatek-drm.7.auto: Failed to find disp-mutex node
```

Consequently `drm_master_driver=unbound`, `drm_card_device=absent` and no white
frame was written. The directly observed failure matches a missing
`mediatek,mt6873-disp-mutex` entry in `mtk_ddp_comp_dt_ids[]`: patch 0023 made
the mutex driver match the node, but the DRM master could not classify that node
as `MTK_DISP_MUTEX`. Patch 0038 adds the missing mapping and the topology
checker now rejects its absence.

The original recovery was restored and revalidated as
`6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6`;
`boot`, `misc` and `dtbo` retained their original hashes.

### V63: DRM bind fixed, frame completion still failed

The mutex component mapping was isolated as patch 0038. Clean-tree validation
and build both passed:

```text
DT Check run        46027955491  success
Build Mainline run  46027960323  success
Image.gz sha256     5c1b30891b30d0d3f72900a136819bdce91029ccf29181f6594748e7f9febca1
DTB sha256          81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

The recovery-only V63 package passed all 59 checks:

```text
image size      16050176
image sha256    8fa1d18ba959cdc6c9592a0fcc9a2d878f2f77a7581c19087180ee457444f2d6
ramdisk sha256  6c91fbaa6030cb28b2a4c92804752e03a939638b737fe4696dcd1cbb96ce3e78
dt_table sha256 744eeb82e42e84273ea4c226b01eabc153e44efda172344385b3b545ea7e6f80
```

V63 was written and booted on hardware. Patch 0038 fixed DRM binding:

```text
mediatek-drm bound OVL0, RDMA0 and DSI
drm_master_driver=mediatek-drm
drm_card_device=present
fb_node_device=present
card0-DSI-1 status=connected enabled=enabled
framebuffer_test=white_frame_written
```

No white image appeared. The display pipeline did not complete frames:

```text
[CRTC:59:crtc-0] vblank wait timed out
interrupt=311: 1 GICv3 286 Level 14005000.ovl
interrupt=312: 0 GICv3 287 Level 14006000.ovl
interrupt=313: 0 GICv3 288 Level 14007000.rdma
```

OVL0/RDMA0/DSI clocks, the 1098 MHz MIPI TX PLL, the DISP power domain and the
VIBR regulator were enabled. Vendor `ddp_mutex.c` maps OVL0 to MOD0 bit 0,
RDMA0 to bit 2 and DSI0 to bit 12; the mainline MT6873 table had the first two
but omitted DSI0. Patch 0039 adds only that missing mutex input. V64 must verify
nonzero RDMA completion interrupts and the disappearance of vblank timeout;
visible output remains a separate hardware result.

### V64: DSI0 mutex bit build prepared

V64 includes patch 0039. Clean-tree validation and build both passed:

```text
DT Check run        46036375152  success
Build Mainline run  46036381292  success
Image.gz sha256     411e07241dc9ea0634ad40a8e230005d4e0467abaf73b53e25da635df329bfc1
DTB sha256          81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

The V64 recovery-only image passed all 59 assembly checks:

```text
image size      16050176
image sha256    6194f12b7fa5ea4e671a505067a663af4b0ea44fd84492bfc377165dfc6a7953
ramdisk sha256  1d36629bf44997352b6b98c1fb24e3636d640aab86dfb5e075861617b2c49d6e
dt_table sha256 744eeb82e42e84273ea4c226b01eabc153e44efda172344385b3b545ea7e6f80
```

The flasher dry-run passed and the restore dry-run reported
`already-restored`. V64 has not been written to the phone.

V64 was written and tested. It produced the same failure as V63: DRM/card/fb
and the connector were present, the white framebuffer write completed, but
vblank timed out three times and RDMA IRQ 313 remained zero. Patch 0039 alone
therefore did not address the blocking failure.

The Xiaomi MT6873 DRM driver uses a 35840-byte RDMA FIFO, while the formal DTS
inherited MT8192's 5120-byte value. Its MT6873 OVL start path also sets
`GCLAST_EN`, `OUTPUT_CLAMP`, and force-relay mode, none of which the current
mainline start path applies. Patches 0040 and 0041 add explicit MT6873 OVL and
RDMA data; the DTS now selects the 35840-byte FIFO. V65 must verify these
changes on hardware.

V65 then passed clean-tree build and recovery assembly:

```text
DT Check run        46042294627  success
Build Mainline run  46042299611  success
Image.gz sha256     6a0ae0af3a2910c4d661e568fbe4d4fd29390d079d5e86b8ae3020d1514c42dc
DTB sha256          f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256        20f1790c090965691330c3913327d3273b31c030c01b2fe24257e958b1920571
```

The image passed all 59 assembly checks and was written to recovery with a
full readback and protected-partition hash check. The device was not rebooted.

V65 hardware validation reproduced the V63/V64 failure exactly: DRM and
framebuffer state were valid, the white write completed, RDMA IRQ remained
zero and vblank timed out three times. DSI0 mutex bit 12, 35840-byte RDMA FIFO
and MT6873 OVL start settings are therefore not independently sufficient.

A diagnostic-only V66 image reused the exact V65 kernel/DTB and expanded the
initramfs to capture DSI interrupt state, DRM debugfs state and read-only MMIO
values. V66 passed all 59 assembly checks, was written to recovery, and ran on
hardware. Its marker, early/settled/post-framebuffer snapshots and controlled
`sysrq` panic were all present.

V66 directly proved that the DSI controller handled panel initialization:
IRQ 309 was `31`, while OVL IRQ 311 was `1`, OVL-2L IRQ 312 was `0`, RDMA IRQ
313 was `0`, and `vblank wait timed out` appeared three times. The DRM plane
and CRTC state showed the expected active 1080x2400 XR24 framebuffer, but no
frame completion or visible output occurred. All attempted `/dev/mem` reads
returned `raw=unavailable` because strict devmem rejected them.

Vendor MT6873 `ddp_ovl.c` was rechecked from source SHA `5339a9bd...`.
`ovl_start()` sets `HF_FOVL_CK_ON` bit 10, and `ovl_clock_on()` sets
`OVL_READ_WRK` bit 20 and `OVL_BYPASS_SHADOW` bit 22. Patch 0042 preserves
those bits when starting MT6873 OVL. Patch 0043 adds a one-shot, read-only
kernel-side delayed snapshot for MMSYS, OVL, RDMA, DSI and mutex registers so
V67 does not depend on `/dev/mem`.

V67 then passed a clean `v6.18.59` build:

```text
Build Mainline run  46122277644  success
Image.gz sha256     1e091bfccdc20f1e39d8114e761d5b1b1effe41d869580b6b7487cff04fbab92
DTB sha256          f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
```

The build log compiled `mtk_mt6873_diag.o` and contained no compiler
warning/error gate failure. The recovery-only image passed all 59 assembly
checks. It was written to the recovery partition and read back with matching
size and SHA-256:

```text
image sha256             2bd407c97bb8c3a872fed2b12c51b49f2ac01d1e9f250a34240eefc2b828eb11
recovery readback sha256 2bd407c97bb8c3a872fed2b12c51b49f2ac01d1e9f250a34240eefc2b828eb11
```

The phone remained in Android and was not rebooted. Hardware execution and
register interpretation are still pending.

V67 then ran successfully on hardware. The direct register evidence showed:

```text
mmsys[0x0f04]=0x00000001
ovl0[0x000c]=0x00500401
ovl0[0x0038]=0x09600438
ovl0[0x0044]=0x100010e0
ovl0[0x0f40]=0xfe000000
ovl0[0x0008]=0x00006025
rdma0[0x0004]=0x0000002f
mutex0[0x0030]=0x00000005
```

The MMSYS route, OVL enable bits, 1080x2400 layer geometry, pitch, address and
mutex module bits were programmed. OVL status still set `ABNORMAL_SOF`,
`RDMA0_EOF_ABNORMAL` and `FME_UND`; RDMA status set frame/EOF/underflow flags,
while RDMA IRQ 313 remained zero and DSI IRQ 309 remained at 31.

The target Xiaomi Android 11 source shows that upstream lacks several
MT6873 real-time read-path settings. V68 adds the vendor OVL GMC/FIFO/GREQ and
buffer values, LARB0 WRR values `0x7` for ports 2 and 3, LARB throttle
`0x370256`, zero video-mode RDMA output threshold, and additional SMI/IOMMU
register diagnostics.

V68 passed clean Linux `v6.18.59` build run `46127177683`:

```text
Image.gz sha256  5b402b001e74c738ae3d123802ca9f7b3f999f228b423a60f75feee79a2c01dd
DTB sha256       f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256     bb2b8c42787ee42afb8897454a46c0ebdbc0a7e98754aceff056ebfeb74716e8
```

The build compiled `mtk_disp_ovl.o`, `mtk_disp_rdma.o`, `mtk-smi.o` and
`mtk_mt6873_diag.o`. The recovery-only image passed all 59 assembly checks and
was written only to recovery. Readback matched the image hash; the V68 recovery
partition hash is
`627629d69b6d6c7c9e3910a568ed7aeafc6fb1fbe4f781c937473cb127491019`.
The phone remained in Android and was not rebooted.

V68 ran on hardware. Its OVL and RDMA tuning values were all present:

```text
ovl0[0x00c8]=0x03ff03ff
ovl0[0x00d0]=0x01800000
ovl0[0x01e0]=0x207f00ff
ovl0[0x01f8]=0xf1ff7777
ovl0[0x020c]=0x00008040
rdma0[0x0040]=0x88c00000
```

The failure remained: OVL status was still `0x6025`, RDMA status was `0x77`
with FIFO underflow/empty flags, RDMA IRQ 313 stayed zero and three vblank
waits timed out. LARB0 did not retain the intended configuration:

```text
larb0[0x0024]=0x00370246
larb0[0x0108]=0x00000000
larb0[0x010c]=0x00000000
larb0[0x0208]=0x00003f3f
```

The expected values are `0x370256`, WRR `0x7` for ports 2/3 and OSTD
`0x28` for port 2. Patch 0048 forces MT6873 LARB configuration during IOMMU
component bind, holds runtime PM until unbind, and logs immediate readback.

V69 passed clean Linux `v6.18.59` build run `46131176338`:

```text
Image.gz sha256  4fa93f9ad287da91b35417f42979b2635fa9656a8b875d51032b923e2597b2ed
DTB sha256       f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256     d9caef909f6ed9e61d7df499cb781ecfdca9e2d33bbe21103dae8b330434f6d5
```

The image passed all 59 assembly checks. A 1 MiB-block write changed only the
unused gap after the candidate inside the last padded block; the candidate
prefix read back exactly, and every recovery byte from offset 16 MiB onward
matched the backup. The V69 script now uses 4 KiB writes.

V69 then ran in recovery. Its bind-time diagnostic readback was still
`0x370246 / 0x0 / 0x0 / 0x3f3f`, proving that even the forced component-bind
configuration did not remain in LARB0. The deferred diagnostic snapshot was
unchanged: OVL status stayed `0x6025`, RDMA status stayed `0x77`, RDMA IRQ 313
remained zero and all observed vblank waits timed out.

The V69 initramfs clock dump identified the next concrete blocker. It read the
following live `clk_summary` entries:

```text
mm_smi_common  2 2 0 0 0 0 ... ?  14002000.smi
mm_smi_infra   2 2 0 0 0 0 ... ?  14002000.smi
mm_smi_gals    3 3 0 0 0 0 ... ?  14002000.smi
mm_smi_iommu   2 2 0 0 0 0 ... ?  1401d000.m4u
```

The nonzero prepare/enable counts prove that consumers requested the clocks;
the `?` hardware state is the direct evidence that the clock provider has no
gate backend. Patch 0020 had declared all four as `GATE_DUMMY`. Vendor CCF also
marks them dummy, but vendor power-domain code separately clears MMSYS CG0
bits 11/17/27 and CG1 bit 0. Patch 0049 now represents those four clocks as
real MMSYS gates in upstream `mtk_clk_register_gates()`.

V70 passed clean Linux `v6.18.59` Build Mainline run `46135235963`.
The compiler warning/error scan was clean and the build log shows
`drivers/clk/mediatek/clk-mt6873-mm.o` compiled:

```text
Image.gz sha256  27813ac1cebeb85cc89ac3bf59446ce57b6830df39974e6b94a9435412b6de3e
DTB sha256       f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256     90918d3f8db33888fa3f58ddd016cf94ae2161fb3cbd1a945c2eeffec10c998c
```

The recovery-only image is 16,054,272 bytes and passed all 59 assembly checks.
The non-writing flash preflight confirmed the expected current recovery hash
`3bcdb7329697cb200d3faae3aeeb8241b25c11cb15281338f4a0e4287c973468`.

V70 was then written only to recovery and manually booted successfully. The
four SMI clocks reported hardware-enabled `Y` at 546 MHz. LARB0 retained
throttle `0x370256`, WRR ports 2/3 `0x7`, and OSTD port 2 readback `0x2828`.
The physical panel displayed the Linux boot text, colored Linux penguin and a
pure-white framebuffer.

The previous vblank timeouts disappeared. OVL status changed from `0x6025` to
`0x007fc003`, clearing FME underflow, RDMA0 abnormal EOF, RDMA0 SMI underflow
and abnormal SOF. RDMA status changed from `0x77` to `0x67`, clearing FIFO
underflow and abnormal EOF while leaving FIFO-empty latched. RDMA IRQ 313
read zero because `mtk_crtc_enable_vblank()` enables only component zero,
which is OVL0 on this path. OVL0 IRQ advanced from 38 to 292 and no vblank wait
timed out, matching the upstream implementation.

This establishes basic visible output for the direct `OVL0 -> RDMA0 -> DSI0`
path. V76/V80/V127/V129 later verified animation, long-running flip stress
and userspace Weston/Panfrost output; standalone panel power-up and the full
PQ chain remain unverified.

V71 reused the exact V70 kernel/DTB and changed only the initramfs. It wrote an
initial white frame and then six timed white/gray updates. The user directly
observed the correct two-second cadence without freeze, corruption or wrong
color. All six writes and the delayed snapshot completed. LARB0, OVL
`0x007fc003`, RDMA `0x67` and all four enabled SMI gates remained stable, with
no vblank timeout or display fault.

The direct fbdev writes did not advance the OVL IRQ beyond the value produced
by the initial modeset, which distinguishes framebuffer-memory updates from
DRM page-flip events. The next display gate is a real DRM userspace client.

V72 added a reviewed freestanding aarch64 `drmprobe` to the same V70 kernel and
DTB. It opened `/dev/dri/card0` read-write, enabled atomic and universal-plane
client capabilities, allocated and destroyed a 64x64 XRGB8888 dumb buffer, and
enumerated one CRTC, one connector and one encoder. The display registers and
white-frame path remained stable with no warnings or vblank timeouts.

The probe did not yet map a framebuffer, submit a page flip or wait for a flip
completion event. Real DRM page-flip remains the next functional gate.

V73 added a reviewed freestanding `drmflip` tool using the same V70 kernel and
DTB. It acquired DRM master, read CRTC 59 at 1080x2400/63 Hz, allocated and
mapped two 10,368,000-byte dumb buffers, created framebuffers 62 and 63, and
submitted three legacy page flips. Red, blue and the original framebuffer all
received `DRM_EVENT_FLIP_COMPLETE` events at sequences 295, 407 and 520. The
user observed approximately two seconds of red, two seconds of blue, the
original console restored, and then the white frame.

The tool exited zero and dropped DRM master. OVL/RDMA/LARB/SMI state remained
stable with no vblank timeout or display fault. Real mainline KMS page-flip
presentation is now hardware-validated.

V74 ran the same kernel/DTB with a 600-flip stress build. Every progress
checkpoint from 60 through 600 completed, followed by restoration of the
original framebuffer and `DROP_MASTER=0`. The user directly observed red, blue,
the intended slow red/blue block changes, restoration of the original
framebuffer and the final white frame. OVL remained `0x7fc003`, RDMA remained
`0x67`, LARB and all SMI gates stayed enabled, OVL IRQ reached 1356, and no
vblank timeout, OOM, WARN or display fault occurred.

Sustained short-duration KMS page flipping is now hardware-validated. Remaining
work is longer-duration/memory-pressure stress, a real compositor and
bootloader-independent panel power.

Patch 0050 adds a standard backlight device backed by the panel's original
vendor-confirmed DCS `0x51` write, retaining the existing default brightness
1023 and exposing the 11-bit range through `max_brightness=2047`. It does not
enable an unverified MMSYS PWM path. Clean Linux `v6.18.59` build run
`46148455487` passed, compiled `panel-samsung-s6e8fc01.o` with zero compiler
warnings/errors, and produced:

```text
Image.gz sha256  b0401eaa7194e7cde27221bfd18dd9e1962b6597e96a1c5a45902d3f694b080e
DTB sha256       f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256     38acb2148371ec240f02e4cee16f8182f3c0e99f513867866011f0a100674a2c
```

The 16,064,512-byte recovery-only V75 image passed 62 static checks and was
written only to `recovery`; candidate readback matched its SHA-256. The phone
remained in Android before the user manually entered recovery.

V75 then passed hardware validation. The standard backlight was registered as
`14010000.dsi.0` with `max_brightness=2047`, and every requested level
`0, 64, 256, 512, 1024, 2047, 1023` read back exactly. The user observed normal
brightness behavior. DSI IRQ advanced from 33 to 47 while SMI gates, MIPI TX
PLL, VIBR regulator, OVL/RDMA and LARB state remained valid. No brightness
transfer failure, vblank timeout or display fault occurred. The phone returned
to Android after the controlled panic.

V76 reused the V75 kernel/DTB and ran a multi-minute KMS stress build:

```text
12,000 completed page flips
216 seconds measured stress interval
12 buffer-churn cycles
4 full-size dumb buffers per cycle
48 buffers created and released in total
DMA-BUF final state: 0 objects, 0 bytes
```

All 20 progress checkpoints and all 12 churn cycles completed. Memory remained
stable (`MemAvailable` 5,708,340 kB before and 5,688,740 kB after), OVL IRQ
reached 12,854, and the OVL/RDMA/LARB/SMI state remained unchanged. The user
observed no hang, corruption, abnormal color block or unsolicited reboot, and
the phone returned to Android.

The apparent `v60` text reported near the beginning was checked: the V76
initramfs and diagnostic markers contain no `V60` string. The decompressed
kernel contains three plain `v60` occurrences, all from the unrelated upstream
`5p49v60` regulator driver name. It was not a V60 test marker left in the image.

V77-V79 brought up Weston 15.0.1 from a read-only Arch Linux ARM rootfs on
`sdc58`. V78 proved the libseat `builtin` backend was unavailable. V79 added
Arch `seatd 0.9.3`; libseat then granted session control, Weston opened
`/dev/dri/card0` with atomic modesetting and enabled `DSI-1`. Weston stayed
alive until the harness stopped it.

The first runs did not display an animated client because the test harness
waited on the wrong Wayland socket path. V80 moved the check to
`/run/user/0/wayland-0`, explicitly selected `wayland-0`, and launched
`weston-simple-shm`. Hardware logs showed the client alive and OVL IRQ
increasing from 7 to 3,552; the user observed the animated 256x256 client on
the Weston background.

V81 launched the fullscreen client and animation client together. Both lived,
but the fullscreen toplevel covered the normal client and OVL IRQ did not
advance between the 30-second and 60-second snapshots. V82 therefore tested
them sequentially: approximately 15 seconds of fullscreen output followed by
approximately 60 seconds of animation.

V82 directly logged both phases and `weston_simple_shm_alive=yes`. OVL IRQ
advanced from 535 in the fullscreen phase to 2,275 at animation 30 seconds and
4,023 at animation 60 seconds. DSI remained connected and enabled, with no
IOMMU fault, underflow, vblank timeout or driver warning. The user observed
the fullscreen pattern and then the changing color animation window.

The mainline display stack is now hardware-validated through a real Wayland
compositor. Weston used Pixman software rendering. Physical input, GPU
acceleration, a persistent desktop root filesystem and suspend/resume remain
unverified.

I2C0 touch investigation confirmed that the active device is a FocalTech
FT3518 at address `0x38`, while the Goodix node is disabled. Patch 0051 adds
the vendor-backed `imp_iic_wrap_n` clock provider, formal DTS recreates I2C0
with verified register/interrupt/clock/pin resources, and V83 adds a
read-only FT3518 register probe. DT Check run `46211650005` and Build
Mainline run `46210768565` passed. V83 was written only to `recovery`, with
matching candidate-prefix readback, while the phone remained in Android.

V83 later booted and proved the I2C controller path: `/dev/i2c-0` registered
as `i2c-mt65xx`, GPIO204/205 were owned by the controller, and the FT3518
register transactions completed with `-ENXIO`, meaning an address NACK rather
than a timeout. V84 adds the MT6360 LDO2 VTP regulator and a userspace GPIO20
reset pulse before probing the controller again. V84 DT Check run
`46214710167` and Build Mainline run `46215262666` passed, and the final
recovery-only image passed 79 structural checks. The image was written only to
`recovery`, with matching readback while the phone remained in Android.

V84 later booted. GPIO20 line request, low output, release high, and the whole
FT3518 reset sequence succeeded through `/dev/gpiochip0`, but all FT3518 reads
still returned `-ENXIO`, and no `vtp` regulator was logged. Linux v6.18.59's
MT6360 regulator driver looks up the singular child name `regulator`, matching
the real MT8195/MT8395 board DTS files; V84 used `regulators`. V85 corrects
that node name and adds explicit MT6360 binding/regulator enumeration to the
diagnostic. DT Check run `46217761456` and Build Mainline run `46217761381`
both succeeded, including strict warning/error gates, and produced the same
DTB hash. The V85 recovery image passed 79 structural checks and was written
only to `recovery`; both candidate-prefix and full partition readback matched
the expected values.

V85 later booted and registered MT6360 LDO2 as `vtp` at 3.3 V with state
`enabled`; GPIO20 output-low and reset-release-high ioctls also returned zero.
FT3518 still NACKed at address `0x38`. V86 therefore matches the vendor 400
kHz I2C0 speed, adds gpio-cdev chip/line identity and output readback, requests
the vendor reset pull-up bias with a fallback, and extends the post-reset
chip-ID readiness window beyond two seconds. DT Check run `46228104185` and
Build Mainline run `46228104367` both succeeded and produced the same DTB. The
V86 image passed 79 structural checks and was written only to `recovery`;
candidate-prefix and full-partition readback matched the expected values.

V86 then booted and confirmed the SoC PIO mapping and reset path:
`gpiochip0` is `pinctrl_paris` with 228 lines, GPIO20 pull-up/output request
succeeded, and the output readback was 1. FT3518 still NACKed after ten
400 kHz attempts. V87 adds the vendor-style GPIO21 input pull-up, exact
`irq_stat` logging in the MediaTek I2C driver, I2C5 clock baseline and relevant
IO-rail state logging. DT Check run `46232105871` and Build Mainline run
`46232105682` succeeded; the recovery-only image passed 79 checks and was
flashed. Touch is now a deferred item while the next core subsystems are
brought up.

V88 verified that the `cust` Arch rootfs mounts read-only on hardware. The
tmpfs mount hid its pre-created overlay directories, so V88 did not launch
systemd. V89 fixes the mount order and tightens the PID namespace and
multi-user checks. It reuses the kernel and DTB from Build Mainline run
`46234673880`; the repacked recovery image passed 79 structural checks and
was written only to `recovery` with matching prefix readback. A manual V89
boot verified the read-only root and volatile overlay; systemd reached
`basic.target` in the child PID namespace. A read-only audit confirmed the
rootfs lacks `/bin/sh`, `systemctl` and other utilities. Testing a complete
distribution is deferred; `multi-user.target` remains unverified.

## Pending

- treat `weston-simple-egl` buffer creation through the KMSRO path as a
  separate Mesa/client limitation; the V129 dmabuf client path is verified,
  so proceed with IOMMU/DMA and suspend/resume;

- standalone panel/backlight power-up without relying on LK pre-initialization;
- full distribution and display-manager/session startup, deferred until
  kernel hardware support progresses and a complete rootfs is available;
- display input devices, seat assignment and interactive clients (touch is
  deferred until core rootfs, GPU/IOMMU, panel power and suspend/resume work);
- complete vendor PQ component chain and routing;
- MT6873 SMI traffic validation, LARB0 WRR handling and legacy IOMMU bank
  fault-reporting;
- IOMMU DMA mapping, TLB fault/recovery and suspend/resume;
- camera, audio, video codec and other multimedia blocks;
- full pinmux/eINT lifecycle validation;
- suspend/resume and error recovery across storage, USB, PMIC and display.
