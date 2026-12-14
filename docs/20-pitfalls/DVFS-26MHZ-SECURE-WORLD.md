# Why the CPUs stay at 26 MHz on this SoC

**Short version:** on MT6873/MT6875 the CPU core clock is owned by the
secure world. The AP can activate the DVFSRC block and publish a request, but
nothing in the AP's address space executes it. Eight different AP-side
approaches were tried on hardware; all eight failed. This document records
each one so nobody repeats them.

## The measurement trap

`BogoMIPS` reads **26.00** on this board — and it also reads **26.00** on
stock Android running at 2600 MHz. It is a boot-time one-shot computed from
the 13 MHz reference clock, not a frequency measurement.

The only usable metric is work done:

| | 300k-iteration integer loop |
|---|---|
| stock Android (2600 MHz) | **1311–1318 ms** |
| mainline Linux on this board | **3075–4620 ms** |

So the gap is real, roughly 2.3–3.5×, but it must be measured by throughput.

## The eight attempts

| # | Approach | Result |
|---|---|---|
| 1 | `cpufreq-dt` / `clk_set_rate` | `register_driver` hangs during probe |
| 2 | static write to `CKDIV1` mux | registers read back correct, throughput unchanged |
| 3 | direct `ARMPLL_CON1` DDS write | readback correct (499750 / 650000 / 755500), throughput unchanged |
| 4 | FHCTL "FH hopping" six-step | **hardware success** — MON converges, `ret=0`, PLL really moves 1075→200 MHz — throughput still unchanged |
| 5 | DVFSRC `SW_REQ3` (VCORE_OPP path) | `TARGET_LEVEL` comes back with the requested level **bit-reversed**, then times out |
| 6 | DVFSRC force path (`TARGET_FORCE`) | arm works (`BASIC_CONTROL` bit15 set, reads `0x6698854b`), but `CURRENT_LEVEL` never leaves `0x00000001` |
| 7 | mark the `mediatek,scp` shim `okay` so LK loads SCP | byte-for-byte identical behaviour to #6 |
| 8 | mainline `mtk-dvfsrc.c` driver | probe calls `arm_smccc_smc(MTK_SIP_DVFSRC_INIT/START)`; this board's ATF answers **-2**, probe fails with `-EINVAL` |

## What the registers actually say

DVFSRC base `0x10012000`:

```
BASIC_CONTROL    0x000     SW_REQ1..8     0x004..0x020
SW_REQ3          0x00c     VCORE_REQUEST  0x06c
CURRENT_FORCE    0xd6c     TARGET_FORCE   0xd70
CURRENT_LEVEL    0xd44     TARGET_LEVEL   0xd48
```

- `CURRENT_LEVEL` is a **21-entry bitmap**; the lowest set bit is the level
  (`__builtin_ffs(x) - 1`). Stock Android at full speed reads `0x00080000`,
  i.e. level 18.
- `SW_REQ3` carries a **VCORE voltage step** (`bit[6:4]`), and the vendor
  driver inverts the index: `level = VCORE_OPP_NUM - data - 1`. It only spans
  four voltage steps, so it cannot express a 21-level DVFS request.
- The force path is the only self-consistent one: set
  `BASIC_CONTROL` bit15, then write `1 << level` into `TARGET_FORCE`.
- The block comes out of reset at `BASIC_CONTROL = 0x08`. The vendor driver
  first programs a **91-entry register table**, and only then writes the
  final `0x6698054b`. Without the table the block never reports a level.
  After the table, `CURRENT_LEVEL` does start reporting `level=0` — which is
  what makes this so tempting to continue with.

## Where it actually stops

The vendor driver does two things the AP side cannot reproduce by writing
registers:

```c
mtk_spmfw_init(1, 0);                                   /* bring up SPM firmware   */
qos_ipi_to_sspm_command(QOS_IPI_DVFSRC_ENABLE);          /* tell SSPM we are enabled */
```

Both require a live SPM/SSPM firmware consumer inside the secure world. The
mainline kernel has no MT6873 SPM firmware loader (no `CONFIG_MTK_SCP`, no
remoteproc instance for this SoC). On this board, booting through recovery
never brings that consumer up, so the DVFSRC mailbox is written and never
read.

That also explains attempt #4: the PLL itself is reachable and can be moved,
but the *CPU core clock mux* that selects it is switched by the secure world,
so moving the PLL does not move the core.

## Practical consequence

- `CONFIG_MTK_DVFSRC` cannot be enabled: the SMC gate fails at probe.
- Do not add an `mt_cpufreq` node. On this board it made the bootloader drive
  the CPU rails itself and the panel never came up (IOMMU fault storm, then
  `sending dcs data 11 failed: -62`).
- Treat 26 MHz as an architectural property, not a regression to chase.

If someone wants to continue, the only untried direction is changing the
bootloader itself so the recovery path runs the vendor DVFS bring-up
sequence — i.e. work inside the secure-world boot chain, with re-signing.
That is a different project from mainline porting.
