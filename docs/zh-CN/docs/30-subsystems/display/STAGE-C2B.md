> 本文对应英文原文：[docs/30-subsystems/display/STAGE-C2B.md](../../../../30-subsystems/display/STAGE-C2B.md)

# 显示阶段 C2b：直接 DRM 管线

## 范围

阶段 C2b 将 MT6873 MMSYS 注册为 DRM 组件主设备，并使用供应商确认的直接主路径：

```text
OVL0 -> RDMA0 -> DSI0
```

OVL0-2L 仍作为经过探测测试的组件保持启用，但有意不纳入这条首条 CRTC 路径。直接路径仅使用四个 OVL0 层。

## 来源证据

小米 MT6873 源码在提交 `5339a9bd98f0a3b350855a0c23f12f6ba20eb266` 处将 `DDP_SCENARIO_PRIMARY_DISP` 定义为：

```text
OVL0 -> RDMA0 -> PWM0 -> DSI0
```

其 PQ 阶段（包括 COLOR、CCORR、AAL、GAMMA、POSTMASK 和 DITHER）在这条路径中位于 `#if 0` 代码块内。主线 MediaTek DRM 未将供应商 PWM 模块建模为 DDP 组件，因此 C2b 只移除这一非 DDP 步骤。

现有的 MT6873 MMSYS 路由数据已经描述了：

```text
OVL0  -> RDMA0
RDMA0 -> DSI0
```

供应商 OVL 连接代码还要求 `MMSYS_OVL_CON` 字段 `CON_OVL0 = 1` 才能实现 OVL0 到 RDMA0 的直接连接。补丁 0037 使用供应商定义的 `0xf04` 寄存器和相同的两位字段添加了该路由。

## 驱动数据

补丁 0037 添加：

```c
static const unsigned int mt6873_mtk_ddp_main[] = {
	DDP_COMPONENT_OVL0,
	DDP_COMPONENT_RDMA0,
	DDP_COMPONENT_DSI0,
};
```

并将其在 DRM 组件主设备查找表中注册给 `mediatek,mt6873-mmsys`。现有的 MT6873 MMSYS 绑定和时钟提供器匹配保持不变。

## 为何单独设立此阶段

C2a 证明了提供器探测和 IOMMU 消费者附着，但当时还没有任何设备分配显示缓冲区或启用像素时钟。C2b 是首个能够执行以下操作的阶段：

- 将所有组件绑定到同一个 DRM 设备；
- 通过 OVL0/IOMMU 分配并映射帧缓冲；
- 启用 OVL0、RDMA0 和 DSI 时钟；
- 配置 MMSYS 路由和显示互斥锁；
- 运行面板 prepare/display-on 和 DSI 视频输出。

这使其成为一个力度强得多的硬件测试，也是风险更高的失败边界。

## 预期证据

如果路径正确，recovery 诊断应捕获：

- `mediatek-drm` 组件主设备绑定；
- `/dev/dri/card0` 和 `/sys/class/drm/card0`；
- 非零的 OVL0、RDMA0 和 DSI 时钟使能计数；
- 已启用的 DISP 电源域，含 OVL0/RDMA0/DSI 消费者；
- 无显示驱动 Oops、BUG、WARNING 或延迟探测；
- 若帧缓冲设置执行了 mode set，则有 DSI 和 RDMA 中断活动；
- 面板 prepare 和 MT6359 VIBR 稳压器启用；
- 当 `/dev/fb0` 存在时，脚本化写入全白帧缓冲；
- 可见输出，或稍后明确识别出的阻碍点。

受控 panic 仍是日志收集机制。不能仅凭 DRM 设备注册就假定有屏幕输出。

## 初始验证关卡

- 补丁 0037 可应用于干净的 Linux `v6.18.59`；
- 源码级拓扑检查器通过；
- 现有的 OVL、RDMA、DSI 和面板绑定仍然通过；
- `dt_binding_check` 和聚焦的 `dtbs_check` 通过；
- 内核和 DTB 构建无编译器警告；
- 在任何刷写之前，重新验证仅 recovery 分区镜像和分区备份。

硬件测试需要新的明确刷写授权。

## 公开 CI 结果

`DT Check` 运行 `46019618614` 和 `Build Mainline` 运行 `46019616018` 均在提交 `e85a7ab` 上成功完成。

- 全部 37 个补丁均成功应用于干净的 Linux `v6.18.59` 树；
- 源码级拓扑检查器通过；
- `dt_binding_check` 和聚焦的 `dtbs_check` 通过，无警告/错误；
- `Image.gz` 和 atom DTB 构建无编译器警告/错误；
- DTB 保持不变，因为 C2b 只改动内核驱动数据。

生成的输出：

```text
Image.gz size    15309885
Image.gz sha256  40257fc290f2fdf86e865b50db7b2548c681bae1093ad3f59661cb538db85c82

DTB size         59946
DTB sha256       81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

V62 仅 recovery 分区诊断由这些确切输出组装而成，并通过了 59 项静态检查：

```text
ramdisk sha256  2190b831bdf1095c15903d6f3c94e4f683fb8e4c50af887505fc7a7a0de3669b
image sha256    0eb1ddfebced6c4ab3dfec2ca6534e4e68d405814eb8c47b0ed20b6d751db41f
image size      16050176
```

V62 ramdisk 会等待早期和稳定的 DRM 状态，仅在 `/dev/fb0` 存在时写入一次全白帧缓冲，快照连接器/时钟状态，并在写入过程保留 60 秒看门狗和 15 秒帧缓冲写入超时。

## V62 硬件结果

V62 被写入 recovery 分区并启动。直接观察到的状态为：

- OVL0、OVL0-2L、RDMA0、DSI、DSI PHY 和面板驱动均已绑定；
- SMI、LARB 和 IOMMU 提供器保持绑定；
- OVL0、OVL0-2L 和 RDMA0 保持在 IOMMU 组 0 中，类型为 `DMA`；
- 无显示驱动 Oops、BUG、warning、探测失败或延迟探测；
- DRM 主设备未绑定，未出现 DRM card 或帧缓冲设备。

决定性的日志行如下：

```text
mediatek-drm mediatek-drm.7.auto: Adding component match for /soc/ovl@14005000
mediatek-drm mediatek-drm.7.auto: Adding component match for /soc/rdma@14007000
mediatek-drm mediatek-drm.7.auto: Adding component match for /soc/dsi@14010000
mediatek-drm mediatek-drm.7.auto: Failed to find disp-mutex node
```

`mtk_drm_probe()` 通过 `mtk_ddp_comp_dt_ids[]` 对兄弟节点进行分类。补丁 0023 向 mutex 驱动和绑定中添加了 MT6873 mutex 兼容项，但 DRM 本地表中没有对应的 `MTK_DISP_MUTEX` 条目。因此 mutex 节点无法成为 `private->mutex_node`，probe 返回 `-ENODEV`。补丁 0038 仅添加该映射。

没有白帧可以用 DRM 绑定失败来解释，这并非关于面板时序、DSI PLL 锁定或 RDMA 流量的证据。收集日志后，原始 recovery 已恢复并经过哈希校验。

证据：

```text
D:\820Linux\dumps\drm-pipeline-v62-20261127\20261127-233135\
console-ramoops-2 sha256 eab0343daf7af3d804f896c45e1ac9f7bc7c67570e892430e924d4340c961539
```

## V63 构建

补丁 0038 在干净的 Linux `v6.18.59` 源码树上得到了验证：

```text
DT Check run        46027955491  success
Build Mainline run  46027960323  success
Image.gz sha256     5c1b30891b30d0d3f72900a136819bdce91029ccf29181f6594748e7f9febca1
DTB sha256          81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

V63 仅 recovery 镜像复用了已验证的首帧诊断，仅更改了版本标记和内核：

```text
image size      16050176
image sha256    8fa1d18ba959cdc6c9592a0fcc9a2d878f2f77a7581c19087180ee457444f2d6
ramdisk sha256  6c91fbaa6030cb28b2a4c92804752e03a939638b737fe4696dcd1cbb96ce3e78
dt_table sha256 744eeb82e42e84273ea4c226b01eabc153e44efda172344385b3b545ea7e6f80
```

全部 59 项组装检查通过，刷机预演（dry-run）通过，recovery 恢复预演报告 `already-restored`。

## V63 硬件结果

V63 已写入并启动。补丁 0038 修复了之前的 DRM master 失败：DRM 绑定了 OVL0、RDMA0 和 DSI，`/dev/dri/card0` 和 `/dev/fb0` 出现，DSI 连接器已连接并启用，诊断程序写入了它的白色帧缓冲。

屏幕仍然黑屏。三次原子提交超时：

```text
[CRTC:59:crtc-0] vblank wait timed out
```

在稳定快照中，OVL0 IRQ 311 触发过一次，而 RDMA0 IRQ 313 从未触发。OVL0、RDMA0、DSI、MIPI TX PLL、DISP 电源域和 VIBR 稳压器均已启用。这将故障定位在 DRM 绑定之后、扫描输出完成之前。

## V64 mutex 修复

厂商的 `ddp_mutex.c` 将主路径模块映射为：

```text
DISP_MODULE_OVL0   -> MUTEX MOD0 bit 0
DISP_MODULE_RDMA0  -> MUTEX MOD0 bit 2
DISP_MODULE_DSI0   -> MUTEX MOD0 bit 12
```

补丁 0023 添加了前两个 MT6873 位，但遗漏了 DSI0。补丁 0039 添加了厂商确认的 DSI0 位，并且拓扑检查器现在要求该位。

预期 V64 的证据是非零的 RDMA 帧结束中断计数，且没有 `vblank wait timed out` 警告。可见的白帧仍然是一个独立的功能结果。

## V64 构建

补丁 0039 通过了干净源码树验证和编译：

```text
DT Check run        46036375152  success
Build Mainline run  46036381292  success
Image.gz sha256     411e07241dc9ea0634ad40a8e230005d4e0467abaf73b53e25da635df329bfc1
DTB sha256          81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

V64 仅 recovery 镜像通过了全部 59 项组装检查：

```text
image size      16050176
image sha256    6194f12b7fa5ea4e671a505067a663af4b0ea44fd84492bfc377165dfc6a7953
ramdisk sha256  1d36629bf44997352b6b98c1fb24e3636d640aab86dfb5e075861617b2c49d6e
dt_table sha256 744eeb82e42e84273ea4c226b01eabc153e44efda172344385b3b545ea7e6f80
```

刷机和恢复预演针对已连接的 `M2004J7AC / mt6873` 设备通过。没有分区被修改。

## V64 硬件结果

V64 已写入并测试。补丁 0039 未改变故障：DRM/card/fb 和 DSI 连接器均存在，白色帧缓冲写入成功，但 vblank 超时三次，且 RDMA IRQ 313 保持为零。收集日志后，原始 recovery 已恢复并经过哈希校验。

## V65 OVL 和 RDMA 数据

小米 MT6873 DRM 驱动在有效路径上提供了两处具体差异：

- MT6873 RDMA FIFO 为 3 KiB + 32 KiB = 35840 字节，而非 MT8192 的 5120 字节；
- MT6873 OVL 启动时会设置 `GCLAST_EN`、`OUTPUT_CLAMP` 和强制中继（force-relay）模式。

补丁 0040 添加了显式的 MT6873 OVL/OVL-2L 驱动数据和启动设置。补丁 0041 添加了带有正确 FIFO 大小的显式 MT6873 RDMA 驱动数据。板级 DTS 用 35840 覆盖 `mediatek,rdma-fifo-size`。

预期 V65 的证据同样是非零的 RDMA 帧结束中断且没有 vblank 超时。可见输出仍然相互独立。

## V65 构建和刷机

V65 通过了 CI 和组装：

```text
DT Check run        46042294627  success
Build Mainline run  46042299611  success
Image.gz sha256     6a0ae0af3a2910c4d661e568fbe4d4fd29390d079d5e86b8ae3020d1514c42dc
DTB sha256          f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image size          16052224
image sha256        20f1790c090965691330c3913327d3273b31c030c01b2fe24257e958b1920571
```

全部 59 项组装检查和刷机预演通过。镜像已写入 recovery 并逐字节回读。`boot`、`misc` 和 `dtbo` 保留了原始哈希。设备未重启。

## V65 硬件结果

V65 复现了同样的故障。RDMA IRQ 仍为零，vblank 超时三次，且没有出现白帧。DSI0 mutex 的 bit 12、35840 字节的 RDMA FIFO 以及 MT6873 OVL 启动设置都未能独立解除输出阻塞。

## V66 寄存器诊断

V66 保持与 V65 完全相同的内核与 DTB，只改动 initramfs。它采集：

- DSI 与显示中断状态；
- DRM debugfs 摘要与 atomic 状态；
- MMSYS 路由寄存器；
- OVL0、RDMA0、DSI 与 mutex0 寄存器；
- 可用时读取只读的 `/dev/mem` MMIO 值。

V66 通过了全部 59 项汇编检查与刷写 dry-run。随后硬件诊断成功运行，带有完整的 `ATOM-DIAG-V66` 标记、三份诊断快照以及预期的受控 `sysrq` panic。日志直接显示：

```text
interrupt=309: 31 GICv3 297 Level 14010000.dsi
interrupt=311: 1  GICv3 286 Level 14005000.ovl
interrupt=312: 0  GICv3 287 Level 14006000.ovl
interrupt=313: 0  GICv3 288 Level 14007000.rdma
```

因此 DSI 传送了面板初始化命令流，而 RDMA 从未报告帧完成。DRM 状态中包含一个位于 plane 0 上的活动 1080x2400 XR24 framebuffer 和一个 enabled/active 的 CRTC，但出现了三条 `vblank wait timed out` 警告，且没有白色输出出现。严格 devmem 拦截了所有 `/dev/mem` 读取，因此 V66 无法取得控制器寄存器值。

来自 MT6873 源码快照的厂商 `ddp_ovl.c` 显示有两处额外写入被主线路径清掉了：`ovl_clock_on()` 设置 OVL 的 `EN` bit 20 和 22，而 `ovl_start()` 设置 bit 10。补丁 0042 把 MT6873 的启动写入改为 read-modify-write 并保留这些厂商确认的位。补丁 0043 增加一个十秒后执行的一次性内核侧快照，通过 `of_iomap()` 直接读取 MMSYS、OVL0、RDMA0、DSI0 与 mutex0 的 MMIO，不依赖 `/dev/mem`。在位改动或该快照任一项可被视为已验证之前，V67 必须先完成编译并运行。

## V67 构建与刷写

V67 通过了 clean-tree 构建 run `46122277644`。编译器构建了 `mtk_mt6873_diag.o`，工作流的警告/错误门禁也通过。内核哈希为
`1e091bfccdc20f1e39d8114e761d5b1b1effe41d869580b6b7487cff04fbab92`；
DTB 保持不变，仍为
`f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665`。

V67 的仅 recovery 分区镜像通过了全部 59 项汇编检查，SHA-256 为 `2bd407c97bb8c3a872fed2b12c51b49f2ac01d1e9f250a34240eefc2b828eb11`。只写入了 recovery 分区。一次有界回读与镜像逐字节一致，写入后完整 recovery 分区哈希为 `6d1a73bc6d682df53e9cd4bd94a00fe024bd306a658e7bc56744240c6e07696d`。设备仍停留在 Android，未重启。随后通过硬件运行 V67 对 OVL 位与内核寄存器快照进行了验证。

## V67 硬件结果

V67 证明 MMSYS 的 OVL 到 RDMA 路由、OVL 使能位、图层几何、pitch、framebuffer IOVA 与 mutex 模块都到达了硬件。`ovl0[0x0c]` 为 `0x00500401`，说明此前缺失的 bit 10、20 和 22 已被保留。

数据通路在产出完整输出之前仍然失败。OVL 中断状态 `0x6025` 置起了 `ABNORMAL_SOF`、`RDMA0_EOF_ABNORMAL` 和 `FME_UND`。RDMA 状态 `0x2f` 置起了帧、异常 EOF、FIFO 下溢与 target-line 标志。RDMA IRQ 313 仍为零，DSI IRQ 309 在视频模式设置之后仍为 31。

与精确对应的 Redmi 10X Android 11 内核做源码比对，识别出未移植的实时设置：

- OVL RDMA GMC 阈值、384 项 FIFO、issue 阈值、GREQ 计数、buffer 阈值以及 DCM 寄存器；
- LARB0 WRR 端口 2/3 的值为 `0x7`；
- LARB throttle 值 `0x370256`；
- 视频模式 RDMA 的零 output-valid FIFO 阈值。

补丁 0044-0047 加入这些设置，并把内核寄存器转储扩展到覆盖 OVL 读取路径、SMI common、LARB0 与 IOMMU。V68 在不改动 DSI 时序或面板上电时序的前提下测试这组合并改动。

## V68 构建与刷写

V68 通过了 Build Mainline run `46127177683`。编译产物包括 `mtk_disp_ovl.o`、`mtk_disp_rdma.o`、`mtk-smi.o` 与 `mtk_mt6873_diag.o`，未出现编译器警告/错误门禁失败。

```text
Image.gz sha256  5b402b001e74c738ae3d123802ca9f7b3f999f228b423a60f75feee79a2c01dd
DTB sha256       f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256     bb2b8c42787ee42afb8897454a46c0ebdbc0a7e98754aceff056ebfeb74716e8
```

该镜像通过了全部 59 项汇编检查。只写入了 recovery 分区；回读与 `bb2b8c...16e8` 一致，完整分区哈希为 `627629d69b6d6c7c9e3910a568ed7aeafc6fb1fbe4f781c937473cb127491019`。设备仍停留在 Android。新的实时设置与下溢行为尚未在 V68 硬件运行中观察到。

## V68 硬件结果

V68 的 OVL 实时控制精确到达硬件，包括 `GMC=0x03ff03ff`、FIFO 大小 `0x01800000`、issue 阈值 `0x207f00ff`、GREQ `0xf1ff7777`、urgent GREQ `0x7777`，以及 RDMA 视频阈值 `0x88c00000`。

输出仍然损坏。OVL 状态保持在 `0x6025`；RDMA 状态变为 `0x77`，仍保留 FIFO 下溢和 FIFO 空标志。RDMA IRQ 313 仍为零，三次 vblank 等待超时。

LARB0 诊断暴露了下一个阻碍：throttle 为 `0x370246` 而非 `0x370256`，两个 WRR 端口寄存器均为零，OSTD 端口读数为 `0x3f3f` 而非厂商值。LARB MMU 使能位已经置位，表明完整的 MT6873 配置并未保持生效。

补丁 0048 在组件绑定期间强制应用 MT6873 LARB 配置，持有 runtime-PM 引用直到解绑，并记录即时寄存器回读。V69 测试此状态，不改变 V68 的 OVL/RDMA 值。

## V69 构建与烧录

V69 通过了 Build Mainline 运行 `46131176338`，内核 SHA-256 为 `4fa93f9ad287da91b35417f42979b2635fa9656a8b875d51032b923e2597b2ed`。recovery 镜像通过了全部 59 项装配检查，SHA-256 为 `d9caef909f6ed9e61d7df499cb781ecfdca9e2d33bbe21103dae8b330434f6d5`。

候选前缀回读完全一致。原始的 1 MiB 块 `dd` 只改变了最后一个填充块中候选之后的未使用间隙；偏移 16 MiB 处及之后的所有 recovery 字节仍与备份一致。烧录脚本被修正为使用 4 KiB 写入。设备没有重启。LARB 绑定回读和下溢行为仍待观察。

## V69 硬件结果

V69 启动并产生了新的绑定时回读，但强制配置仍未生效：

```text
ATOM-DIAG-V69 larb0 thrt=0x370246 wrr2=0x0 wrr3=0x0 ostd2=0x3f3f
ATOM-DIAG-V69 larb1 thrt=0x370246 wrr2=0x0 wrr3=0x0 ostd2=0x3f3f
```

之后的快照保持不变：OVL 状态为 `0x6025`，RDMA 状态为 `0x77`，RDMA IRQ 313 为零，三次 vblank 等待超时。DSI IRQ 309 仍有 31 个事件，因此故障仍然位于 DSI 命令流量之后。

时钟转储提供了下一个直接证据。`mm_smi_common`、`mm_smi_infra`、`mm_smi_gals` 和 `mm_smi_iommu` 的 prepare/enable 计数均非零，但它们的硬件状态为 `?`，因为补丁 0020 将它们注册为 `GATE_DUMMY`。厂商时钟驱动有相同的 dummy 条目，而厂商电源域回调显式清除 CG0 的位 11/17/27 和 CG1 的位 0。

补丁 0049 只将这四个时钟描述符改为对应的 `GATE_MM0`/`GATE_MM1` 条目。没有改变任何寄存器值、时钟 ID、DTS 属性或显示调优值。V70 必须首先对所有四个门显示 `Y`，然后在组件绑定时显示预期的 LARB 值。

## V70 构建与预检

V70 通过了 Build Mainline 运行 `46135235963`。内核变更为 SHA-256 `27813ac1cebeb85cc89ac3bf59446ce57b6830df39974e6b94a9435412b6de3e`；DTB 保持为 `f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665`。构建日志没有编译器警告/错误行，并显式编译了 `drivers/clk/mediatek/clk-mt6873-mm.o`。

recovery 镜像为 16,054,272 字节，SHA-256 为 `90918d3f8db33888fa3f58ddd016cf94ae2161fb3cbd1a945c2eeffec10c998c`，并通过了全部 59 项装配检查。非写入式烧录预检发现预期的当前 recovery 哈希 `3bcdb7329697cb200d3faae3aeeb8241b25c11cb15281338f4a0e4287c973468`。然后 V70 仅写入 recovery 分区并手动启动。

## V70 硬件结果

四个 SMI 时钟均报告在 546 MHz 下硬件使能：

```text
mm_smi_common  Y
mm_smi_infra   Y
mm_smi_gals    Y
mm_smi_iommu   Y
```

LARB0 在延迟快照中保留了厂商值：

```text
0x0024 = 0x00370256
0x0108 = 0x00000007
0x010c = 0x00000007
0x0200 = 0x00000202
0x0204 = 0x00000202
0x0208 = 0x00002828
0x020c = 0x00000a0a
0x0210 = 0x00000c0c
0x0214 = 0x00002828
```

厂商每个端口写入一个字节（`02, 02, 28, 0a, 0c, 28`）；硬件回读将每个有效字段扩展为重复的 16 位形式。

物理面板显示了 Linux 启动文本、颜色正确的 Linux 企鹅和纯白的帧缓冲。日志独立记录了一个已使能的 1080x2400 DSI 连接器、无 vblank 超时、OVL IRQ 从 38 进展到 292，以及一次完成的白帧缓冲写入。

OVL 状态从故障时的 `0x6025` 变为 `0x007fc003`；FME 下溢、RDMA0 异常 EOF、RDMA0 SMI 下溢和异常 SOF 均已清除。RDMA 状态从 `0x77` 变为 `0x67`；FIFO 下溢和异常 EOF 已清除，而 FIFO 空仍被锁存。

RDMA IRQ 313 读数为零，因为 `mtk_crtc_enable_vblank()` 仅在组件零上使能 vblank。在此路径中该组件是 OVL0，其 IRQ 从 38 进展到 292；RDMA0 的帧结束中断从未使能。这是当前上游的行为，而非扫描输出故障。这次运行证明了基本的可见扫描输出，而非动画、长时间运行稳定性、独立面板上电或完整的 PQ 链路。

## V71 动态帧缓冲

V71 复用了 V70 的内核和 DTB，只改变了 initramfs。它先写入一个初始白色帧缓冲，随后进行了六次定时的白/灰更新：

```text
dynamic_frame=1 pattern=gray
dynamic_frame=2 pattern=white
dynamic_frame=3 pattern=gray
dynamic_frame=4 pattern=white
dynamic_frame=5 pattern=gray
dynamic_frame=6 pattern=white
dynamic_test=frames_completed count=6
```

物理面板表现出预期的大约两秒节奏，没有冻结、损坏、错误颜色或重启。延迟快照保留了 LARB0 配置、OVL `0x7fc003`、RDMA `0x67` 和全部四个 SMI 门控；它报告没有 vblank 超时或显示故障。

直接写 `/dev/fb0` 没有增加 KMS page-flip 事件，因此 OVL IRQ 没有越过初始 modeset 继续推进。这证明的是显示内存的重复刷新，而不是原子提交（atomic commit）行为。下一个测试应当运行真实的 DRM 用户态探测，随后运行 modetest 或 Weston。

## V72 DRM 能力探测

V72 复用了 V70 内核和 DTB，并加入了经过评审的静态 aarch64 `drmprobe`。其完整输出为：

```text
open /dev/dri/card0 = OK (O_RDWR)
SET_CLIENT_CAP(ATOMIC=3,1) -> 0
SET_CLIENT_CAP(UNIVERSAL_PLANES=2,1) -> 0
DUMB_BUFFER=1
ASYNC_PAGE_FLIP=0
CURSOR=512x512
ADDFB2_MODIFIERS=1
CREATE_DUMB 64x64x32 -> 0 handle=1 pitch=256 size=16384
DESTROY_DUMB -> 0
GETRESOURCES crtcs=1 connectors=1 encoders=1 fbs=0
max WxH=4096x4096
```

该探测以零状态退出，随后的白帧写入完成，没有显示警告或 vblank 超时。这确立了 KMS 客户端和 dumb-buffer 的前置条件。它没有执行帧缓冲映射、`ADDFB2`、modeset、page flip 或完成事件处理。

## V73 原始 DRM page flip

V73 复用了完全相同的 V70 内核和 DTB，并加入了一个 freestanding `drmflip` 客户端。直接日志证明：

```text
SET_MASTER=0
GETCRTC crtc=0x3b current-fb=0x3c mode=1080x2400@63
CREATE_DUMB red/blue=0, 10,368,000 bytes, pitch 4320
MAP_DUMB red/blue=0
ADDFB2 red/blue=0, fb IDs 0x3e/0x3f
PAGE_FLIP 0x3e -> FLIP_COMPLETE user 0x1111 sequence 295
PAGE_FLIP 0x3f -> FLIP_COMPLETE user 0x2222 sequence 407
PAGE_FLIP 0x3c -> FLIP_COMPLETE user 0x3333 sequence 520
restored original framebuffer
DROP_MASTER=0
exit status=0
```

物理面板显示纯红约两秒、纯蓝约两秒，然后是原始控制台和最终白帧。LARB0、OVL `0x7fc003`、RDMA `0x67` 和 SMI 门控保持稳定，没有 vblank 超时或显示故障。

这关闭了原始主线 KMS page-flip 关口。剩余工作是完整的用户态合成器、更长时间的压测、独立的面板电源以及完整的 PQ 链路。

## V74 page-flip 压测

V74 复用了 V70 内核/DTB，并运行 `drmflip-stress`，额外进行 600 次 flip。该工具每完成第 60 次 flip 就通过 `stress progress=600` 记录一次，随后恢复原始帧缓冲并 drop master，退出状态为零。物理面板显示出预期的缓慢红/蓝块变化。

运行之后：

```text
OVL status       0x007fc003
RDMA status      0x00000067
LARB0 throttle   0x00370256
LARB0 WRR2/3     0x7 / 0x7
LARB0 OSTD2      0x00002828
OVL IRQ          1356
```

没有发生 vblank 超时、OOM、WARN、BUG、Oops 或显示故障。这证明的是持续的短时 page flip，而不是多小时稳定性，也不是多独立缓冲下的内存压力。

## V75 标准面板背光

补丁 0050 将面板经厂商确认的 DCS `0x51` 亮度命令注册为标准背光设备。V75 启动生成的镜像并注册了：

```text
backlight device  14010000.dsi.0
max_brightness    2047
```

每一个请求的亮度级别（`0`、`64`、`256`、`512`、`1024`、`2047` 以及恢复的 `1023`）都精确回读，用户观察到正常的亮度变化。DSI IRQ 从 33 推进到 47，没有亮度传输失败、vblank 超时或显示故障。

## V76 持续 KMS 压测

V76 复用了 V75 内核和 DTB，并完成：

```text
12,000 page flips
216 seconds of measured stress
12 full-size buffer churn cycles
48 dumb buffers created and released
DMA-BUF final state: 0 objects, 0 bytes
```

全部 20 个进度检查点均完成。内存保持稳定（`MemAvailable` 从 5,708,340 kB 到 5,688,740 kB），OVL IRQ 达到 12,854，OVL/RDMA/LARB/SMI 状态保持有效。用户没有观察到挂起、损坏、异常色块或非预期重启。

## V77-V79 Weston 权限路径

V77 和 V78 将分区 `sdc58` 上的 Arch Linux ARM rootfs 作为只读 `chroot` 使用，并从 tmpfs 绑定挂载了一个裁剪过的 Weston 15.0.1 包。V78 证明 Weston 加载了其 DRM 后端，但在显示设置之前失败：

```text
Trying libseat launcher...
[libseat/libseat.c:52] No backend matched name 'builtin'
fatal: failed to create compositor backend
```

V79 加入了 Arch `seatd 0.9.3` 并使用 `LIBSEAT_BACKEND=seatd`。硬件日志随后显示：

```text
Seat opened with backend 'seatd'
libseat: session control granted
using /dev/dri/card0
DRM: supports atomic modesetting
Output 'DSI-1' enabled with head(s) DSI-1
```

Weston 一直存活，直到测试装置将其停止。屏幕没有显示动画，因为装置等待的是 `/mnt/weston-runtime/wayland-0`，而 `XDG_RUNTIME_DIR=/run/user/0` 把实际的 socket 放在 `/run/user/0/wayland-0`。因此日志记录为 `weston_simple_shm=not_started`。


## V80 动画 Weston 客户端

V80 只修复了测试装置：

- Weston 使用显式的 `--socket=wayland-0`；
- 装置等待 `/run/user/0/wayland-0`；
- `weston-simple-shm` 使用匹配的 `WAYLAND_DISPLAY` 和 `XDG_RUNTIME_DIR` 运行；
- 客户端存活性和退出状态被记录到日志。

硬件日志显示一秒后 socket 已存在、`weston_simple_shm_alive=yes`，并且 OVL 中断在运行期间从 7 增加到 3,552。用户在蓝灰色 Weston 背景上观察到了 256x256 的动画 SHM 客户端。

## V81 全屏叠放结果

V81 先启动 `weston-fullscreen -f`，然后启动 `weston-simple-shm`。两个客户端都保持存活，用户看到了全屏测试图案，但在 30 秒和 60 秒快照之间 OVL 中断停留在 535。全屏顶层窗口始终位于普通动画客户端之上，因此小客户端没有贡献持续更新。这是测试的层叠问题，而不是显示驱动故障。

## V82 顺序执行全屏与动画

V82 按顺序运行客户端：

1. `weston-fullscreen -f` 约 15 秒；
2. 终止全屏客户端；
3. 运行 `weston-simple-shm` 约 60 秒。

V82 日志记录了：

```text
weston_fullscreen_alive=yes
phase=fullscreen-15s
weston_fullscreen_phase=complete
weston_simple_shm_alive=yes
phase=animation-30s
phase=animation-60s
```

OVL IRQ 从全屏阶段的 535 推进到动画 30 秒时的 2,275 和动画 60 秒时的 4,023。DSI 保持 `connected enabled=enabled dpms=On`。没有发生 IOMMU 故障、显示下溢（underflow）、vblank 超时或驱动警告。用户直接观察到了全屏图案，随后是蓝灰色背景上变化的彩色动画窗口。

V82 完成了从 DRM/KMS 经真实 Wayland 合成器到 SHM 客户端的主线显示链路。它使用的是 Weston 的 Pixman 软件渲染器；物理输入、GPU 加速、常驻桌面 root 文件系统以及挂起/恢复仍是独立的里程碑。
