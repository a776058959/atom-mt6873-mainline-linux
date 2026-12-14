> 本文对应英文原文：[docs/30-subsystems/display/STAGE-C0.md](../../../../30-subsystems/display/STAGE-C0.md)

# 显示阶段 C0：SMI 提供程序探测

## 范围

阶段 C0 仅启用 MT6873 的 SMI common 和 display LARB 提供程序：

```text
/soc/smi@14002000    okay
/soc/larb@14003000   okay
/soc/larb@14004000   okay
```

IOMMU、OVL、RDMA、MMSYS 路由、面板上电时序以及所有承载流量的显示消费者保持禁用。

## 来源证据

供应商 MT6873 DTS 描述了以下资源：

```text
smi common   0x14002000
larb0        0x14003000
larb1        0x14004000
power domain SCP_SYS_DIS
```

供应商 SMI common 表包含六次寄存器写入外加 `BUS_SEL`：

```text
SMI_L1LEN     0x0000000b
SMI_BUS_SEL   0x00001414
SMI_M4U_TH    0x0e100e10
SMI_FIFO_TH1  0x090a090a
SMI_FIFO_TH2  0x0506090a
SMI_DCM       0x000004f1
SMI_DUMMY     0x00000001
```

`0x1414` 为 LARB 1、2、5 和 6 选择 MMU1。供应商 LARB0/LARB1 OSTD 表以及 `THRT_UPDATE`/`SW_FLAG` 写入在补丁 0033 中显式体现。

供应商 LARB0 路径还为端口 2 和 3 编程 WRR 值。当前上游 `mtk-smi` 接口没有通用的 WRR 字段，因此阶段 C0 刻意不绑定 IOMMU 组件 master，也不启用任何可能依赖该缺失编程的显示流量。

## 预期探测证据

- `mtk-smi-common` 绑定位于 `14002000` 的节点。
- `mtk-smi-larb` 在 `14003000` 绑定 LARB0，在 `14004000` 绑定 LARB1。
- 每个 LARB 解析 `mediatek,smi = <&smi_common>`。
- DIS 电源域保持可用，且未请求任何继承的 MT8192 域索引。
- 由于 IOMMU、OVL 或 RDMA 提供程序/消费者保持禁用，它们不会进入延迟探测状态。

提供程序探测并不能证明时钟输出、流量下对 SMI 寄存器的访问、IOMMU 转换、像素数据或显示输出。

## 验证门槛

两个绑定补丁都必须能应用于 Linux `v6.18.59`，`CONFIG_MTK_SMI` 必须内建，正式 DTB 必须通过 `dt_binding_check` 和 `dtbs_check`，并且在组装任何 recovery 镜像之前，聚焦的拓扑检查器必须通过。硬件启动和探测验证需要单独的测试阶段以及明确的刷写授权。

## 公开 CI 结果

`DT Check` 运行 `45943655920` 已成功完成：

- 全部 33 个补丁应用于干净的 Linux `v6.18.59` 树；
- 源码级拓扑检查器通过；
- `dt_binding_check` 通过；
- 聚焦的单 DTB `dtbs_check` 通过；
- 两份日志均不含警告、错误或 schema 消息；
- 生成的 DTB 保留了 `__symbols__`。

`Build Mainline` 运行 `45944032565` 也已成功完成：

- `CONFIG_MTK_SMI=y` 在 `olddefconfig` 后保留；
- `drivers/memory/mtk-smi.o` 已编译；
- `vmlinux`、`Image.gz` 和 atom DTB 链接与打包成功；
- `build-mainline.log` 不含编译器警告或错误。

生成产物：

```text
Image.gz size    15298410
Image.gz sha256  2a814bb32bc78a4e7330fc2ab18399ba2ef163e22fcc9b7a507088f43a914e19

DTB size         59738
DTB sha256       b333db80ed5bf9a46a62c1a61658df3fb0e4df879c349ceb87e85782db94a7d9
```

与经过硬件测试的阶段 B DTB 相比，两棵树都包含 337 个节点，未添加或删除任何节点。仅以下节点发生变化：

```text
/soc/smi@14002000   clocks, compatible, power-domains, status
/soc/larb@14003000  compatible, power-domains, status
/soc/larb@14004000  compatible, power-domains, status
```

这证明了源码应用、内核编译、DTB 生成和 schema 一致性。它并未证明任何 SMI 提供程序在手机上完成探测。
