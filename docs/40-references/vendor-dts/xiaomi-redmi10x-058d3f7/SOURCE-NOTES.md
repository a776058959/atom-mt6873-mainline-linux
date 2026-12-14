# Redmi 10X Android 11 source subset

Repository:

```text
https://github.com/Can186/Redmi10X-android11-kernel
commit 058d3f7f74c5b0fb9a5442f7f42b8cc6a16fed98
```

The repository identifies the target as Redmi 10X / MT6873. Only the files
needed to verify the display SMI, IOMMU and register programming were copied
from this source; no build tree or ROM artifact was imported.

Relevant MT6873 facts:

- `drivers/misc/mediatek/smi/mt6873/smi_conf.h` programs LARB0 WRR port 2 and
  port 3 to `0x7`, LARB throttle register `0x24` to `0x370256`, and the software
  flag to `0x1`.
- The same file programs LARB0 OSTD ports 0-5 to
  `0x2, 0x2, 0x28, 0xa, 0xc, 0x28`.
- SMI common setup uses `SMI_BUS_SEL=0x1414` and the six init values already
  represented by patch 0033.
- `arch/arm64/boot/dts/mediatek/mt6873.dts` places OVL0 and RDMA0 on LARB0 and
  OVL0-2L on LARB1.
- OVL0 M4U IDs are `M4U_PORT_L0_OVL_RDMA0` and
  `M4U_PORT_L0_OVL_RDMA0_HDR`; RDMA0 uses `M4U_PORT_L0_DISP_RDMA0`.

The file hashes are recorded in `SHA256SUMS.txt`.
