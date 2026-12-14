# U-Boot as an LK payload: what works, what does not

On this board LK is ARM32 and the payload may be AArch64, so injection
succeeds mechanically: U-Boot runs, completes its init sequence, relocates to
`0xBF787000`, and can drive the panel through a hand-rolled framebuffer probe
(`ATOM_FB_ADDR=0x7AE10000`, `ATOM_FB_PITCH=4352`). On-screen text diagnostics
are readable.

What never worked is getting a **USB serial console** out of U-Boot, and the
reason is worth recording.

## Root cause 1 — U-Boot does not use the boot header DTB

`CONFIG_OF_SEPARATE=y`, so the flat device tree comes from
`fdt_find_separate()`, which reads the DTB **appended to `u-boot.bin`
itself**. Replacing the DTB in the Android boot header changes nothing.
Eleven build iterations were spent editing the wrong copy before this was
noticed; the diagnostic numbers never changed, which was the clue.

Fix: edit the DTS that produces U-Boot's own embedded DTB, and confirm by
parsing the tail of the produced `u-boot.bin`:

```
u-boot.bin = <code> + <embedded dtb>       # magic at 0x6dad0 in one build
```

## Root cause 2 — the embedded DTB lacked `clocks` on the USB node

The embedded `usb@11201000` node had `compatible`, `reg`, `reg-names`,
`phys`, `dr_mode`, `status` — but no `clocks`. U-Boot then fails at:

```
fdtdec_parse_phandle_with_args()  -> -ENOENT   (lib/fdtdec.c:808)
clk_get_bulk()                    -> propagates
mtu3_probe()                      -> fails
UDC never binds, ACM never enumerates
```

Adding `clocks = <&clk26m>, <&clk26m>` with `clock-names = "sys_ck",
"ref_ck"` gets past the parse step.

## Root cause 3 — the real PHY and clock blocks are vendor-private

Even with clocks parsed, the hardware is not what the generic bindings
describe:

- the USB PHY is `mediatek,mt6873-phy` (vendor), not `generic-tphy-v2`;
  mainline only ships `generic-tphy-v1/v2` and U-Boot's MediaTek PHY support
  does not match this IP;
- the IPPC clock-status bits (`STS1`, `STS2`) read **0** — they need the
  vendor `infracfg_ao` / `iocfg_lt` clock controllers, and **neither U-Boot
  nor mainline has an MT6873 clock driver for them**.

So a U-Boot-side ACM console is not reachable on this SoC. The gadget would
need the vendor clock and PHY stacks ported first.

## Root cause 4 — and it buys nothing anyway

Even if the console worked, inserting U-Boot *after* LK does not help the one
thing that matters here (see `DVFS-26MHZ-SECURE-WORLD.md`): LK already writes
the DVFS table into `0x11bc00` and never acts on it, and the core clock is
decided in the secure world. A payload placed after LK cannot reach it
either.

## Conclusion

- Keep U-Boot out of the boot chain for now; LK handoff is the working path.
- The overlay under `uboot/` is kept because it documents the experiments,
  not because it is a usable console.
- `uboot/overlay/board/mediatek/mt6873/blobs.S` is a stub that references
  kernel blobs which are not in the tree; it is intentionally not committed.
