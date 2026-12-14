# Baseline and scope of this repository

## What this repository is

Mainline Linux bring-up for the Xiaomi Redmi 10X 5G — codename **atom**,
model `M2004J7AC`, SoC marketed as MediaTek Dimensity 820, platform code
**MT6873**, software SoC id **MT6875** (GPU segment MT6875T).

This is hardware porting, not an Android kernel port. Android is used only as
a read-only behaviour reference and as a flashing/logging host.

## Frozen baseline

| item | value |
|---|---|
| kernel | Linux stable **v6.18.59** |
| branch | `ci/iommu-dma-v130` (historical) |
| device tree | `mainline/mt6873-atom-usb.dts` (+ `mt6873-atom-usb.dtb`) |
| patches | `mainline/patches/00xx-*.patch` — 97 files, applied in name order |
| boot chain | preloader → LK → *(payload in the recovery slot)* |
| flashing | recovery + misc only; `boot`, `lk`, `lk2` stay stock |

This repository is the **6.18 record**. It is kept as a reference: the patch
series, the device tree, the CI and the field notes all describe a state that
was validated on hardware. It will not be rebased further.

## Verified working (on hardware)

- display: Panfrost → DMA-BUF → Weston → MediaTek KMSRO → DSI-1, 1080×2400
- 20/20 s2idle cycles; 3/3 real panel `unprepare`/`prepare`, `power_retained=0`
- touch: FT3518 over I²C, evdev MT-B, follows the finger
- buttons: `mt6779-keypad` (input0) + `mtk-pmic-keys` (input1)
- battery: IIO, 4.44 V / 0.29 A / 37.3 °C
- USB: CDC-ACM gadget (`VID_1D6B&PID_0104`) and xHCI host with a U-disk
- UFS: read-only block access
- IOMMU/DMA stress: 0 faults

## Known hard limits — do not re-litigate

1. **CPU cores stay at 26 MHz.** The core clock is decided in the secure
   world; eight AP-side approaches all failed.
   See `docs/20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md`.
2. **U-Boot cannot provide a USB console on this SoC**, and inserting it
   after LK does not help CPU frequency either.
   See `docs/20-pitfalls/UBOOT-AS-LK-PAYLOAD.md`.
3. **WiFi is blocked by DEVAPC** at the AP side; not a driver problem.

## Next baseline

The next port target is a newer kernel line. Two facts to carry over when
that work starts:

- the 97 patches must be **re-applied against the new upstream base**, never
  copied as whole files (see `docs/00-overview/PROJECT-RULES.md`);
- `mainline/patches/` in the new repository starts empty and grows only with
  patches that were actually validated on hardware.

The device-tree work is the part that transfers best: `mt6873-atom-usb.dts`
plus `docs/40-references/` (vendor DTS, vendor defconfig, mt8192 baseline)
are the inputs a new base needs.
