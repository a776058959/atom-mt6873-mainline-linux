# Recovery-only packaging toolchain

Everything here builds and flashes a **recovery-partition-only** test image.
It never writes `boot`, `lk` or `lk2`; see `docs/00-overview/` for why that
matters on this device.

## Chain

```
Image.gz + mt6873-atom-usb.dtb + initramfs.cpio.gz
        │
        ├─ tools/inject_dt.py          # merge vendor dtbo fragments into a base dtb
        ├─ tools/assemble_formal_dts_recovery.py
        │     # wrap the FDT into an MTK dt_table (magic 0xd7b7ab1e),
        │     # build an Android boot header v2 image, verify slot layout
        └─ p2/pack_boot.py             # alternative packer (p2 layout)
                │
                └─ p2/flash.sh         # adb push -> dd -> read back -> compare
```

## Android boot header v2 parameters used on atom (MT6873)

| field | value |
|---|---|
| page size | 2048 |
| header version | 2 |
| kernel_addr | `0x40080000` |
| ramdisk_addr | `0x47c80000` |
| tags_addr | `0x4bc80000` |
| dtb slot | MTK `dt_table`, magic `0xD7B7AB1E` |

`assemble_formal_dts_recovery.py` re-derives all of these from the base image
and refuses to write when the dt_table entries or the slot sizes disagree with
the source tree, so a mismatch fails at build time instead of on the device.

## Flashing rules (learned the hard way)

- Write **only** to `recovery` (+ `misc` to arm the BCB). `boot` must stay stock:
  a self-built `boot` bricks the device into a bootloop with no adb/fastboot.
- Always `sha256sum` the pushed file, `dd`, then read the partition back and
  compare. A truncated write looks identical to a kernel hang on the panel.
- Never reboot from the shell during a test; the tester presses the keys.

## Files

- `p2/` — the older two-stage layout packer and its initramfs/init
- `tools/` — dt_table assembler, dtb injector, DTS linters, vendor base binaries
