# MT6875T GPU prerequisite build

## Purpose

Validate the power, clock and regulator topology needed by the MT6875T Mali
GPU without enabling Panfrost or powering the GPU.

The device reports `ro.soc.model=MT6875`. Its vendor GPU selector returns
`segment_id=3`, which selects the MT6875T five-shader-group path. Shared
platform code uses the MT6873-family name.

## Kernel changes

- add the MT6873-family SPMI master clock chain;
- register `mediatek,mt6315-regulator` VGPU on SPMI USID 7;
- add MT6359 `vsram_others`;
- add MFGPLL, `mfg_pll_sel`, `mt6873-mfgcfg` and the BG3D gate;
- expose default-off MFG0 through MFG6 power domains;
- add `mediatek,mt6875-mali` Panfrost data with one regulator and five domains;
- keep the GPU node disabled.

## Validation

```text
validated code commit 1d27f7d
Build Mainline run  46288340611  success
DT Check run        46288285093  success

Image.gz SHA-256    84b3064b406e7bcd9e214a3393a1dfdd51c8c86713127e8c2da5071118757806
DTB SHA-256         e86f3e30d74a39fa7ac03d68f92501e035ba2a447ba3036a005f2089f2f16826
initramfs SHA-256   9776f20c3522ffc6c6dff2d94f4ba7af2e8135c9f014e0b1eed0361071f30562
V90 image SHA-256   a06ebcf9cf283cc6006ab8d9ba76308a8b1d6606e3b661ab7bc4d483c40810b4
```

The full kernel build compiled the MT6315 regulator, SPMI PMIF, MFG clock
provider and Panfrost objects. DT Check and Build Mainline produced the same
DTB. The V90 image passed 32 structural and topology checks.

## Flash state

Only `recovery` was written. Candidate-prefix readback matched the V90 image.

```text
recovery before  06259ce84327d010ec418d8cbf9de6e7c1a5ec1fc6430dc630fcf2b11dad02db
recovery after   17c32f94a2caa90064ebfa791da713dcbf1236913c37e785e7334407b3a36ac5
```

The phone was not rebooted by the flash script.

## V90 hardware result

V90 booted and preserved pstore evidence:

- `10027000.spmi` bound to `spmi-mtk`;
- SPMI client `0-07` bound to `mt6315-regulator`;
- `13fbf000.clock-controller` bound to `clk-mt6873-mfg`;
- VGPU and VSRAM read back as 750000 uV;
- MFG0 through MFG6 all reported `off-0`;
- `13000000.gpu` was absent, proving the disabled GPU node did not probe.

Two provider bugs were observed:

- `spmi_mst_sel` could not be reparented to the TOPCKGEN `f26m_sel` wrapper
  (`-EINVAL`); SPMI only used the bootloader-preselected `clk26m`;
- `mfg_bg3d` was absent because the single-gate descriptor allocated one slot
  while the binding ID was the vendor value 1.

V91 changes the assigned parent to the root `clk26m` clock and uses upstream
provider ID 0 for the BG3D gate while retaining hardware gate shift 0. It also
records regulator `num_users` and the actual `spmi-mtk` driver name. The fix
is committed as `9ace8f5`. Build Mainline run `46352999734` and DT Check run
`46353002769` both succeeded:

```text
Image.gz SHA-256    3f8b7150244409f83fe3402531d1c9508686611c19570e843cb46d2e5bd356fc
DTB SHA-256         22492a61cc5227a99422dccb9e7c5ecae286ab3ef443cba24bfe8ee57f3c42da
initramfs SHA-256   b192061c089ea479ff05755d9dfe8a5171f84896b384951cb42bcfd814d9fcca
V91 image SHA-256   ab43a0be021d3c2554e26705acd8fb33c6ef8d1255baec79059a710a42c7919c
```

The V91 image passed 32 structural/topology checks.

## V91 hardware result

V91 was written only to `recovery` and booted manually. Prefix readback matched
the image, and the full recovery-partition hash became
`b10dc6fd1ccac49a32c0a1f9f235138320383c4793b62a9776d93d0ef41caa24`.

The pstore console record shows:

- `10027000.spmi` bound to `spmi-mtk`;
- SPMI client `0-07` bound to `mt6315-regulator`;
- `13fbf000.clock-controller` bound to `clk-mt6873-mfg`;
- no `failed to reparent spmi_mst_sel` message;
- `spmi_mst_sel` at 26000000 Hz, consumed by `10027000.spmi`;
- `mfg_bg3d` present at 357999878 Hz with zero prepare/enable users;
- VGPU and VSRAM read as 750000 uV with `num_users=0`;
- MFG0 through MFG6 all remained `off-0`;
- `13000000.gpu` remained absent;
- `probe_complete=yes`, followed by the expected controlled panic.

The captured console log SHA-256 is
`c2176928dd1d5f02982f3ed1bfea0174f7f17e6ab2cc233c91cf0d0edf3f4740`.
After the probe, the unchanged `boot`, `misc` and `dtbo` hashes matched their
established values. The original recovery was then restored and verified as
`6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6`.

This validates the provider prerequisites only. The enabled regulator state is
inherited from boot with no Linux consumers; it does not validate a GPU power
sequence.

## Next probe preparation

The next source change enables the GPU node and uses the `mfgcfg` BG3D gate as
its clock while retaining the bootloader-established 358 MHz rate and 750000 uV
VGPU. DVFS and OPP are intentionally excluded until the vendor MFGPLL
post-divider and MT6875T voltage table are modelled.

The source-side DTS and checker change is locally checked. It has not yet been
compiled from source because this Windows host has no complete Kbuild
toolchain. A recovery-only diagnostic candidate was therefore derived from the
verified V91 kernel by changing only the GPU node's `status` and `clocks`
properties. It was written only to `recovery` with matching prefix readback and
the expected full-partition hash. Panfrost probe results are recorded below.

## V92 Panfrost probe result

V92 booted from `recovery`. Panfrost bound to `13000000.gpu` and reported:

```text
clock rate = 357999878
mali-g57 id 0x9093 major 0x0 minor 0x0 status 0x0
shader_present=0x50045 l2_present=0x1
[drm] Initialized panfrost 1.4.0 for 13000000.gpu on minor 0
```

The BG3D gate was enabled by `13000000.gpu`; the three Panfrost IRQs were
registered; `/dev/dri/card0` and `/dev/dri/renderD128` were created. The
MediaTek display device moved to `card1`.

At the 15-second snapshot Panfrost had already runtime-autosuspended:
MFG0 through MFG6 were `off-0`, `Vgpu` was 750000 uV with `num_users=1`, and
`vsram_others` was disabled with no users. This shows the idle state, not the
power-up sequence.

The probe proves driver binding, GPU identification, MMU/Job Manager
initialization and DRM node creation. It does not prove runtime resume, a GPU
job, interrupt completion, OPP/DVFS or rendering.

The original recovery image was restored and verified after collecting the V92
pstore/expdb evidence.

A follow-up recovery probe reuses the V92 kernel and DTB to force the GPU from
runtime autosuspend into `power/control=on`, capture MFG/regulator/clock state,
restore `auto`, and capture the suspended state again. It has been assembled and
dry-run checked and written only to `recovery`.

The follow-up probe then booted. Forcing `power/control=on` changed runtime
status from `suspended` to `active`; MFG0 through MFG6 became `on`, VGPU read
750000 uV with two users, and VSRAM read 750000 uV with one user. Restoring
`auto` returned the domains to off and VSRAM to disabled. No power-domain,
regulator, clock or runtime-PM error was reported.

This validates runtime resume and the active power topology, but not a GPU job,
Job Manager interrupt completion, OPP/DVFS, system suspend/resume or rendering.

A further recovery image reuses the same kernel/DTB and mounts the test Arch
rootfs read-only. The V94 boot still probed Panfrost normally, but Weston
stopped before creating a GL context:

```text
Error: EGL surfaceless platform cannot be used.
fatal: failed to create compositor backend
```

The rootfs has Mesa's `libEGL_mesa.so.0`, but no
`/usr/share/glvnd/egl_vendor.d` configuration. The libglvnd dispatcher
therefore did not expose `EGL_EXT_platform_base`, which Weston 15 requires for
the surfaceless renderer. `weston-simple-egl` never ran and Panfrost IRQ
counters stayed at zero.

V95 kept the kernel and DTB unchanged and attempted to point libglvnd directly
at the existing Mesa vendor library with
`__EGL_VENDOR_LIBRARY_FILENAMES=/usr/lib/libEGL_mesa.so.0`; it also removes the
global `EGL_PLATFORM=surfaceless` override. The V95 image passed 38 structural
checks and was written only to `recovery`, with matching prefix and full-partition
readback hashes. The V95 boot still failed at the same EGL error. libglvnd
expects a vendor JSON **config path** in
`__EGL_VENDOR_LIBRARY_FILENAMES`, not a shared-library path, so V95's `.so`
value was rejected.

V96 creates a valid `50_mesa.json` pointing at
`/usr/lib/libEGL_mesa.so.0` and sets
`__EGL_VENDOR_LIBRARY_FILENAMES=/mnt/weston-runtime/50_mesa.json`. It passed 38
structural checks and was written only to `recovery` with matching readback
hashes, then booted.

V96 reached the Mesa Panfrost renderer:

```text
Using rendering device: /dev/dri/renderD128
EGL version: 1.5
GL version: OpenGL ES 3.1 Mesa 26.2.5-arch1.1
GL renderer: Mali-G57 MC5 (Panfrost)
Using GL renderer
```

Weston's headless GL compositor and `weston-simple-egl` stayed alive for the
20-second client interval. Panfrost job IRQs advanced from 107 to 4907 and
reached 5099 after the client stopped; the MMU IRQ advanced to 2. No Panfrost
fault, GPU reset, job timeout, MMU fault or OOM was logged.

During the active client snapshot, MFG0 through MFG6 were on, VGPU read 750000
uV with two users and VSRAM read 750000 uV with one user. After the client
stopped, MFG0 through MFG6 returned off, VSRAM was disabled and VGPU remained
enabled with one user. This proves GLES context creation, sustained GPU job
submission and interrupt completion, not pixel correctness or KMS scanout.

## V101-V110 OPP and MFG clock bring-up

V101 added all eight MT6875T OPP entries and verified each voltage against the
live regulator: 358/562500, 440/587500, 523/600000, 605/612500,
688/625000, 772/668750, 855/700000 and 902/718750 (Hz/uV). Sixteen manual
transitions succeeded with VSRAM fixed at 750000 uV.

V102/V103 showed that the default EGL client size does not raise
`simple_ondemand`. V104 used four fullscreen clients with vsync disabled and
the governor did reach 902 MHz/718750 uV, but Panfrost timed out with
`DATA_INVALID_FAULT` and reset the GPU about 1.4 seconds later.

V105 pinned 902 MHz/718750 uV from boot. Four fullscreen clients ran for
15 seconds without fault, timeout or reset; job IRQs reached 70117 and
restoring 358 MHz/562500 uV succeeded. The 902 MHz OPP is therefore stable,
and the remaining failure is in the runtime MFGPLL transition.

V106 added the MFG mux rate-change notifier, which parks `mfg_pll_sel` on
`mfg_ref_sel` while MFGPLL changes rate. The board still reset, and
`mfg_ref_sel` read 218400000 or 604999878 Hz instead of 26 MHz.

V107/V108 tried to pin `mfg_ref_sel` through DTS `assigned-clocks`, first on
topckgen and then on `mfgcfg`. DT checks passed, but the board still reset and
the clock stayed on a high-rate parent. `clk-conf.c` skips assigned clocks
whose provider is the node being probed.

V109 set the parent directly from the topckgen probe. The added `clk_dbg`
output exposed the real behaviour:

```text
clk_dbg=mfg_ref_sel parent=univpll_d6 rate=357999878
clk_dbg=mfg_pll_sel parent=mfg_ref_sel rate=357999878
```

clk framework reparented `mfg_ref_sel` to `univpll_d6` to satisfy the 358 MHz
rate request, so parking never landed on the crystal. The board still reset.

V110 adds patch 0064, which limits `mfg_ref_parents[]` to `clk26m` only. The
rate request must then use `mfgpll_ck`, while the parking parent remains at
26 MHz. Build Mainline `46455252383` and DT Check `46455259853` succeeded.
V110 booted and confirmed the fix:

```text
clk_dbg=mfg_ref_sel parent=clk26m rate=26000000
clk_dbg=mfg_pll_sel parent=mfgpll_ck rate=357999878
```

The automatic governor performed 16 transitions, including both 358->902 and
902->358. Five load probes stayed at 902000000 Hz with VGPU at 718750 uV,
all four fullscreen clients remained alive, job IRQs reached 85112, and no
Panfrost timeout, `DATA_INVALID_FAULT`, GPU reset or AP watchdog occurred.

V111 reuses the V110 kernel and DTB with a three-round load/idle initramfs.
Neither recovery attempt produced a controlled log; expdb recorded watchdog
resets (`wdt_status 0x5/0x6`), but the user notes that recovery entry may not
have succeeded, so the failure cannot be attributed to the three-round script
or immediate `kill -9`. V112 still changes to two rounds, waits five seconds
after SIGTERM, and drops the large Weston/client log dumps. It completed both
rounds at 902000000 Hz/718750 uV and returned to 358000000 Hz/562500 uV after
each idle period. Job IRQs reached 107092 with no timeout, fault or reset.

V113 keeps the same kernel/DTB and the gentle cycle, adding compact
VGPU/VSRAM/MFG0..6 snapshots after each load and idle phase. Image
`b62d00ba...` completed both rounds: load phases read 902000000 Hz/718750 uV,
VSRAM `enabled` at 750000 uV, and MFG0..6 `on`; idle phases read
358000000 Hz/562500 uV, VSRAM `disabled`, and MFG0..6 `off`. Job IRQs reached
113893 with no fault. V114 repeats the same flow with three gentle rounds to
compare directly with the V111 attempt. All three rounds completed:
902000000 Hz/718750 uV with VSRAM enabled at 750000 uV and MFG0..6 on, then
358000000 Hz/562500 uV with VSRAM disabled and MFG0..6 off. Job IRQs reached
165273 with no fault. V115 runs one 60-second sustained 902 MHz load phase;
image `ef1b64b6...` completed it: 20 probes from 35.3 s to 108.8 s all read
902000000 Hz/718750 uV, all four clients stayed alive, job IRQs reached
271768, VSRAM stayed enabled at 750000 uV with MFG0..6 on, and the idle phase
returned to 358000000 Hz/562500 uV with VSRAM disabled and MFG0..6 off. No
fault, timeout or reset occurred.

V116–V120 are the early DRM/llvmpipe path, later superseded by the Mesa
KMSRO work in V124 and the verified client paths in V127/V129. V116 switches
Weston from the headless backend to the DRM backend targeting
`/dev/dri/card1` with the GL renderer, enables the backlight and logs the DRM
cards. The kernel registered card1 through mediatek-drm, but Weston through
seatd could not open it (`no drm device found`), so the failure is in the
seat device list rather than missing hardware. V117 uses
`--launcher=direct`, but this Weston build still selected libseat and failed
to open card1. V118 first probes card0/card1 permissions and direct `open()`
access, then tries `--drm-device=card1`; image `a9645ffe...` was later run.
It opened card1 and initialized EGL/GL, but selected llvmpipe
(at that point the MediaTek card had no render node) and then failed because no input
devices were available. V119 adds `--continue-without-input` to test the
display/KMS path first. It brought up the DSI-1 connector (1080x2400@63.3)
and enabled the output. Four `weston-simple-egl` clients stayed alive, but
`job_irq=0` and the GPU stayed at 358 MHz: Weston used llvmpipe and the
clients did not submit Panfrost jobs. V120 restores the per-client log dump
and confirms the clients tried Zink, failed, and did not use Panfrost.
`libweston-15` has no separate render-device option; the GL renderer uses the
display DRM fd. That early llvmpipe limitation was later resolved through
Mesa KMSRO and explicit DMA-BUF clients, not by adding a MediaTek render node.

V121 takes the Mesa KMSRO route and performs a read-only probe of the DRM
node ownership/permissions, Mesa DRI drivers, EGL vendor JSON and Mesa
environment variables to confirm whether a MediaTek KMS + Panfrost render
pairing is available. It confirmed card0/renderD128 belong to panfrost and
card1 to mediatek-drm, all 0600 root:root. The chroot Mesa probe could not
run because the Arch rootfs has no `/bin/sh`. V122 reads
`/arch/usr/lib/dri` and the EGL vendor JSON directly: `mediatek_dri.so`,
`panfrost_dri.so`, `libEGL_mesa.so.0` and `libgbm.so.1` are present, while
`/usr/share/glvnd/egl_vendor.d` is missing. V123 confirms both DRI drivers
contain the `kmsro` string; the rootfs has no eglinfo/kmscube. V124 forces
`MESA_LOADER_DRIVER_OVERRIDE=mediatek`, and Weston reports
`GL renderer: Mali-G57 MC5 (Panfrost)` with DSI-1 1080x2400@63.3 scanout,
job IRQ 66110 and 902 MHz reached. Client `weston-simple-egl` still logged
`DRM_IOCTL_MODE_CREATE_DUMB failed`; that remains a separate client
limitation and does not block the verified dmabuf path.

V125 forces `EGL_PLATFORM=wayland` for the clients. Weston remains on
Mali-G57 MC5 (Panfrost), DSI-1 scanout stays enabled, all four clients stay
alive and the load phase reads 902000000 Hz/718750 uV with job IRQ 61902.
The client DUMB buffer error was unchanged at this point. V127 and V129
later verified the shm and dmabuf client paths; the remaining `simple-egl`
DUMB path is a separate Mesa/client limitation, not a display blocker.

V126 confirms the Arch rootfs has no strace/lsof and the client logs begin
and end at `DRM_IOCTL_MODE_CREATE_DUMB failed`. This is Mesa renderonly
creating a scanout buffer on card1, not a Panfrost or kernel fault. V127
replaces the EGL clients with four `weston-simple-shm` clients: all stay
alive, Weston remains on Mali-G57 MC5 (Panfrost), DSI-1 stays at
1080x2400@63.3, job IRQ reaches 8961, and no DUMB errors occur. The
panel/KMSRO path is therefore functional. V129 later verified the dmabuf
client path. The `simple-egl` renderonly/DUMB path remains a separate
client limitation. The user visually confirmed four animated
colored windows on the physical panel (two separate and two overlapping),
providing direct pixel-output evidence for the Panfrost + KMSRO + DSI-1
path.

V128 replaces the clients with four `weston-simple-dmabuf-egl` instances.
Weston still reports Mali-G57 MC5 (Panfrost), DSI-1 scanout and job IRQ
113, but every client exits with `failed to get gbm_bo_handle`. The global
`MESA_LOADER_DRIVER_OVERRIDE=mediatek`, needed by Weston for KMSRO, was
inherited by the clients and made their render-node GBM device fall back
to the zink/kmsro path. This is a client Mesa/GBM selection issue, not a
kernel DMA/IOMMU or Panfrost fault. V129 overrides the variable to
`panfrost` only for the clients. On hardware all four clients stayed
alive, each held `renderD128` file descriptors, Weston remained on
Mali-G57 MC5 (Panfrost) with DSI-1 scanout, and job IRQ rose to 8543 with
no GBM/DUMB error, GPU fault or IOMMU fault. The user visually confirmed
four black-background windows with moving colored blocks (two separate and
two overlapping). The full Panfrost -> DMA-BUF -> Weston -> MediaTek
KMSRO -> DSI-1 path is now verified for this client.

## Not yet verified

- `weston-simple-egl` client buffer creation through the KMSRO path (separate
  from the verified dmabuf client);
- multi-buffer/multi-format DMA-BUF stress, fences and error recovery;
- explicit VSRAM coupling and regulator power sequencing;
- independent framebuffer capture or visual correctness;
- system suspend/resume and error recovery.
