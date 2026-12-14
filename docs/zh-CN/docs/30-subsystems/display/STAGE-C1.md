> 本文对应英文原文：[docs/30-subsystems/display/STAGE-C1.md](../../../../30-subsystems/display/STAGE-C1.md)

# 显示阶段 C1：主 IOMMU provider

## 范围

阶段 C1 只启用位于 `0x1401d000` 的主 MT6873 显示 IOMMU：

```text
compatible   mediatek,mt6873-m4u
interrupt    GIC SPI 277
clock        mm_smi_iommu
power domain DIS
larbs        larb0, larb1
translation  one bank / shared page table
```

OVL、RDMA、MMSYS 路由、面板上电以及所有 `iommus` 消费者仍保持禁用。

## 为什么从单个 bank 开始

原始厂商 4.14 DTS 暴露了一个主 M4U，其后是 `bank1_m4u0`、`bank2_m4u0`、`bank3_m4u0` 以及一个安全 M4U。旧的厂商驱动程序使用主基址进行转换，并保留额外的 bank 基址主要用于额外的 IRQ 注册、中断掩码和 protect-PA 编程。其多 bank 实现并未为这些 bank 节点中的每一个分配独立的页表。

当前的 MT6873 厂商内核提供了更清晰的证据：

- 厂商 5.10/5.15/6.1 的 MT6873 IOMMU 数据使用单个主显示 IOMMU，并带有 `SHARE_PGTABLE`；
- 它们的 MT6873 DTS 有一个 `iommu@1401d000` 节点、一个 IRQ 和一个 `bclk`；
- LARB 重映射与上游中已表示的 MT8192/MT6893 映射相匹配；
- 显示 IOVA 区域从 0 开始，大小为 4 GiB。

Linux v6.18.59 也将此 provider 建模为一个内存区域和一个 IRQ。因此，增加四个独立的上游 bank 将是对旧故障报告节点的不受支持的重新解释。

## 检查的来源

- 小米 `android_kernel_xiaomi_mt6875`，提交
  `5339a9bd98f0a3b350855a0c23f12f6ba20eb266`：
  `arch/arm64/boot/dts/mediatek/mt6873.dts`、
  `drivers/iommu/mtk_iommu_v2.c` 以及
  `drivers/misc/mediatek/include/mt-plat/mt6873/include/mach/mt_iommu_plat.h`。
- `NothingOSS/android_kernel_5.15_nothing_mt6886`：
  `drivers/iommu/mtk_iommu.c` blob
  `346398ff953e61f05d486bf949a913ef181c55b3` 以及
  `arch/arm64/boot/dts/mediatek/mt6873.dtsi` blob
  `3e14a12ebc8ea9f17207f93f48e20f07ac8458d6`。
- Linux `v6.18.59`：
  `drivers/iommu/mtk_iommu.c` 和
  `Documentation/devicetree/bindings/iommu/mediatek,iommu.yaml`。

## 驱动数据

补丁 0035 定义了独立的 `mediatek,mt6873-m4u` 匹配数据，而不是静默地将该 compatible 别名化为 MT8192。该数据使用第二代 MT8192 硬件操作以及以下经厂商确认的属性：

- 块时钟（`HAS_BCLK`）；
- 两位 sub-common LARB ID 映射；
- 输出顺序写入和写节流控制；
- 34 位 IOVA 模式，不带多 IOMMU 页表共享；
- 一个启用的 bank；
- MT8192/MT6893 LARB 重映射以及 display/video/camera IOVA 区域。

## 未涵盖

- 来自旧 bank1-3 的转换故障报告；
- 独立的 VPU/APU IOMMU；
- 真实流量下的 SMI LARB bank 选择编程；
- DMA 映射、TLB 失效、故障恢复或挂起/恢复；
- 任何 OVL/RDMA 传输或显示输出。

成功的探测和编译与那些功能测试是分开的。硬件验证需要一个单独授权的仅恢复镜像。

## 公共 CI 结果

`DT Check` 运行 `45947473666` 成功完成：

- 全部 35 个补丁应用到干净的 Linux `v6.18.59` 树上；
- 聚焦的拓扑检查器通过；
- `dt_binding_check` 通过；
- 单 DTB 的 `dtbs_check` 通过；
- 两份日志均不含警告、错误或 schema 消息；
- `__symbols__` 保留在生成的 DTB 中。

`Build Mainline` 运行 `45947477132` 也成功完成：

- `CONFIG_MTK_IOMMU=y` 在 `olddefconfig` 后保留下来；
- `drivers/iommu/mtk_iommu.o` 被编译；
- `vmlinux`、`Image.gz` 和 atom DTB 成功链接并打包；
- `build-mainline.log` 不含编译器警告或错误。

生成的输出：

```text
Image.gz size    15298656
Image.gz sha256  84c5d3f222a3aa0c02c6ce903799824d9689bdea84db7188a624016772ad7dd6

DTB size         59682
DTB sha256       59e62d69a097639567b9902aa506c53d27d1c6ae282309409a39702d1e300e2e
```

DTB 仍有 337 个节点。相对于 C0，其唯一的语义板级变化是 `/soc/m4u@1401d000` 属性。由于 IOMMU 节点现在引用两个 LARB，DTC 重新编号了整棵树中的 phandle；那些仅涉及 phandle 的变化不会改变所引用的节点。

这证明了编译、DTB 组装和 schema 一致性。

## 恢复诊断修正

首批 C0/C1 恢复测试到达了较长的黑屏内核阶段，但没有产生新的 pstore 控制台记录。一项嵌入式配置比较发现 `olddefconfig` 更改了仅用于诊断的选项：

```text
Stage B kernel:
  CONFIG_PSTORE_CONSOLE=y
  CONFIG_PSTORE_PMSG=y
  CONFIG_PSTORE_RAM=y

first C0/C1 kernels:
  CONFIG_PSTORE_CONSOLE=n
  CONFIG_PSTORE_PMSG=n
  CONFIG_PSTORE_RAM=m
```

配置片段现在将这三项全部固定为 `y`，并且构建工作流在这些选项回退时会拒绝该内核。一个使用相同 V60 initramfs 的阶段 B 内核在 1.036 秒到达 init，获取了两份快照，取消了其看门狗，并完成了受控 panic。这证明了 V60 用户空间诊断本身。修正后启用 pstore 的内核构建是运行 `45977659389`。

首个启用 pstore 的 C1 运行在 init 之前暴露了真正的 IOMMU 故障：

```text
Unable to handle kernel NULL pointer dereference at virtual address 0x0008
Workqueue: events_unbound deferred_probe_work_func
pc: mtk_iommu_probe+0x248/0x550
Kernel panic - not syncing: Oops: Fatal exception
```

初始数据复制了 MT6893 的 `SHARE_PGTABLE` 标志，但未提供多 IOMMU 的 `.hw_list`；探测到达 `list_add_tail(&data->list, data->plat_data->hw_list)` 时该链表为空。阶段 C1 只注册主显示 IOMMU，因此 `SHARE_PGTABLE` 不适用，已被移除。检查器现在会拒绝该标志，直到一个独立的多 IOMMU 拓扑提供有效的共享链表。

## 硬件结果

在修正后使用持久日志重新构建，V60 仅恢复镜像完成了 provider 探测关卡：

```text
kernel sha256  10c53fb017f3861e5ed8d4779dc51ffe08cd6241dc1c99a6eb0f5350fa4208da
DTB sha256     59e62d69a097639567b9902aa506c53d27d1c6ae282309409a39702d1e300e2e
image sha256   a89e7bbc71516fe1137526df1ce244cea9bf3835983312b6ede08048dfb31b50
log sha256     314e57be1600c5b550b18f7cac8abf5d2698c7111795953f7e2c8da0c998c290
```

直接观察到：

- init 在 1.045 秒启动，标记为 `ATOM-DIAG-V60`；
- `14002000.smi` 绑定了 `mtk-smi-common`；
- `14003000.larb` 和 `14004000.larb` 绑定了 `mtk-smi-larb`；
- `1401d000.m4u` 绑定了 `mtk-iommu`；
- IOMMU 记录了两个 LARB 设备成功的组件绑定；
- 没有出现 SMI/IOMMU 延迟探测条目；
- 两份诊断快照均完成，并捕获到受控 panic。

SMI common、两个 LARB 和主 IOMMU 保持运行时挂起，这与 provider 探测且无显示流量一致。`iommu_groups=none` 是预期的，因为当前没有任何设备具有 `iommus` 属性。

这证明了 DT 传递、provider 匹配、驱动绑定和 IOMMU 组件链接。它并未证明 DMA 映射、TLB 失效、故障恢复、流量下的 SMI bank 选择、挂起/恢复、OVL/RDMA 操作或像素。
