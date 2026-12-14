> 本文对应英文原文：[docs/40-references/vendor-dts/xiaomi-redmi10x-058d3f7/SOURCE-NOTES.md](../../../../../40-references/vendor-dts/xiaomi-redmi10x-058d3f7/SOURCE-NOTES.md)

# Redmi 10X Android 11 源码子集

仓库：

```text
https://github.com/Can186/Redmi10X-android11-kernel
commit 058d3f7f74c5b0fb9a5442f7f42b8cc6a16fed98
```

该仓库将目标标识为 Redmi 10X / MT6873。仅从该来源复制了验证显示 SMI、IOMMU 与寄存器编程所需的文件；未导入构建树或 ROM 产物。

相关 MT6873 事实：

- `drivers/misc/mediatek/smi/mt6873/smi_conf.h` 将 LARB0 WRR 端口 2 与端口 3 编程为 `0x7`，将 LARB throttle 寄存器 `0x24` 编程为 `0x370256`，并将软件标志编程为 `0x1`。
- 同一文件将 LARB0 OSTD 端口 0-5 编程为 `0x2, 0x2, 0x28, 0xa, 0xc, 0x28`。
- SMI 通用设置使用 `SMI_BUS_SEL=0x1414` 以及补丁 0033 已体现的六个初始值。
- `arch/arm64/boot/dts/mediatek/mt6873.dts` 将 OVL0 与 RDMA0 置于 LARB0，将 OVL0-2L 置于 LARB1。
- OVL0 的 M4U ID 为 `M4U_PORT_L0_OVL_RDMA0` 与 `M4U_PORT_L0_OVL_RDMA0_HDR`；RDMA0 使用 `M4U_PORT_L0_DISP_RDMA0`。

文件哈希记录在 `SHA256SUMS.txt` 中。
