# atom mainline project status

This is the dated 2026-11-26 pause checkpoint. The stable high-level master
record is:

```text
D:\820Linux\mainline\PROJECT-STATUS.md
```

On 2026-11-27 a sanitized public repository was created at
`https://github.com/a776058959/atom-mainline-linux`. Public CI generated and
validated the Stage B DTB, so this dated file is historical context rather
than the current operating state.

## Pause state

The project is paused at `2026-11-26 01:08 +08:00` by user request until the
GitHub Actions quota is restored. On 2026-11-27 the user confirmed that this
private repository has a 2,000 Actions-minutes-per-month limit and the current
month's quota is exhausted.

Do not infer the reset instant from the calendar date alone. Recheck GitHub
Billing/Usage before resuming; Actions minutes and artifact storage are
separate limits.

Do not perform the following automatically while paused:

- dispatch or rerun a GitHub Actions workflow;
- compile the full kernel;
- commit or push the Stage B branch;
- generate an image that requires an unverified Stage B DTB;
- flash, reboot or modify the device.

## Device state

The connected device was last observed in stock Android:

```text
serial    <device-serial>
model     M2004J7AC
platform  mt6873
```

The Stage A recovery test is complete and the original recovery has been
restored and hash-verified:

```text
recovery  6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6
boot      c846d235aaf542516173637b400a0b3404095bae7653f5ab59c96e7c65c18868
misc      9c2c7c8e810d97d5fa4206b867cfc8c30118eb3f01c63ca76a2a593267a74aae
dtbo      02b659f09eb2744bcdd5a859238ff908b4cbaf1639259c9170f4c54159929a26
```

Recheck the live state before any future device operation.

## Stage A result

Stage A passed on hardware:

- `11e50000.dsi-phy` bound to `mediatek-mipi-tx`;
- `14010000.dsi` bound to `mtk-dsi`;
- DSI IRQ registered as Linux IRQ 308, GICv3 297;
- `mm_dsi0` and `mm_dsi_dsi0` were acquired by the DSI device;
- the DISP power domain was on and contained `14010000.dsi`;
- no MIPI/DSI probe failure or deferred-probe entry appeared;
- the panel remained disabled.

Evidence:

```text
D:\820Linux\dumps\display-host-probe-v58-20261126\20261126-003857\ANALYSIS.md
D:\820Linux\dumps\display-host-probe-v58-20261126\20261126-003857\console-ramoops-2
```

The Stage A test image SHA-256 was:

```text
73a1b41db7256e6041dcacfe12e4ddabebbfdc34e2fb0281b1d115c7c8eeacf3
```

## Stage B local state

Source worktree:

```text
D:\820Linux\worktrees\display-stage-b-panel
branch: display/stage-b-panel
base commit: 039a1a8
```

The worktree intentionally has uncommitted changes:

```text
M mainline/mt6873-atom-usb.dts
M tools/check_mt6873_usb_dts.py
?? mainline/DISPLAY-STAGE-B-PREP-2026-11-26.md
```

The actual logical source change is only the S6E8FC01 panel child changing
from `disabled` to `okay`, plus comment and checker updates. PHY, DSI host,
clock, regulator, GPIO and power-domain data are unchanged.

The modified DTS passes the local evidence checker. A negative test confirms
that a panel-disabled DTS is rejected.

Detailed Stage B preparation:

```text
D:\820Linux\worktrees\display-stage-b-panel\mainline\DISPLAY-STAGE-B-PREP-2026-11-26.md
```

## Reusable inputs

Kernel image:

```text
D:\820Linux\local-build\ci-45650750270\Image.gz
size      15310268
sha256    a44de1d9b4b336ef868a3119cc524d23005f43660a244e28317ac20f7ae6b4e8
```

Stage A control DTB:

```text
D:\820Linux\local-build\dtscheck-45640847007-stage-a\mt6873-atom-usb.dtb
size      59754
sha256    63ea52efe3d513ae4de1968350104e5b7a75ddae30e01ddd57320c0511787d9e
```

Stage B initramfs:

```text
D:\820Linux\local-build\v6.18.59-20261126-display-panel-v59\diagnostic-initramfs-v59-panel.cpio.gz
size      674467
sha256    9eae9f013c6d84949d8568a06c95cc82052b6b4c54548ed12a4edc49e011f57a
```

Stage B local tools:

```text
D:\820Linux\local-build\v6.18.59-20261126-display-panel-v59\assemble_stage_b_v59.py
D:\820Linux\local-build\v6.18.59-20261126-display-panel-v59\analyze_stage_b_v59.py
D:\820Linux\local-build\v6.18.59-20261126-display-panel-v59\SHA256SUMS.txt
```

## Resume checklist

1. Re-read `AGENTS.md` and recheck all worktree states without resetting or
   cleaning user changes.
2. Verify the local asset hashes against `SHA256SUMS.txt` and the pinned
   kernel/control DTB hashes above.
3. Review and, only after user approval, commit and push
   `display/stage-b-panel`.
4. Run GitHub workflow `DT Inject (fast)` on that branch with
   `inject_stage=none`. This is the focused DTB build/schema/overlay job; it
   does not compile a new kernel image.
5. Download the Stage B DTB and all check logs. Confirm the logs have no
   warning/error/schema message and retain the expected `__symbols__`.
6. Run `assemble_stage_b_v59.py` with the checked DTB and its SHA-256. The
   assembler must prove that panel status is the only delta from the pinned
   Stage A DTB.
7. Review the assembled image hashes and request separate explicit permission
   before writing only `recovery`.
8. After the hardware run, collect logs with the existing pstore/expdb
   collector, run `analyze_stage_b_v59.py`, restore the original recovery and
   verify `boot`, `misc` and `dtbo` remain unchanged.

## Not yet verified

- Stage B DTB compilation, binding/schema checks and vendor-dtbo overlay;
- S6E8FC01 panel driver binding on hardware;
- panel regulator and GPIO 29/42 acquisition at runtime;
- `mipi_dsi_attach()` reaching the MTK host on hardware;
- PLL lock, DSI transfer, panel initialization and screen output;
- full DRM/OVL/RDMA/SMI/IOMMU path and suspend/resume.
