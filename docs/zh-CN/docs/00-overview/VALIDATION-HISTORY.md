> 本文对应英文原文：[docs/00-overview/VALIDATION-HISTORY.md](../../../00-overview/VALIDATION-HISTORY.md)

# 验证历史

本文件汇总了来自私有开发仓库的硬件证据。原始日志和序列号有意不对外公开。

## UFS

v6.18.59 主线内核成功完成了以下操作：

1. 绑定了 MediaTek UFS 主机和 PHY；
2. 枚举了三个 UFS LUN；
3. 暴露了 60 个 GPT 分区名称，与 Android 的 by-name 映射一致；
4. 执行了多次 4 KiB 读取；
5. 以只读方式挂载了四个已知的 `super` ext4 extent，并读取了具有代表性的
   `build.prop` 文件，其哈希值与 Android 的副本一致；
6. 在一次受控 panic 之前卸载并分离了所有测试 loop。

这些结果不涵盖 UFS 写入、加密的 userdata、日志回放或 suspend/resume。

## USB 主机

xHCI 控制器和通用 MTK T-PHY 完成绑定。USB2 和 USB3 根集线器被创建，USB 时钟由各自的使用方启用。

这并不能证明外部设备枚举或主机模式传输。

## USB 设备

MTU3 在以下操作后进入已配置的高速外设模式：

- 从上游 binding 中选择 USB2/USB3 PHY 类型；
- 写入经过验证的 MT6873 U2 模拟值；
- 启用 MT6873 VUSB10 设置；
- 强制置位厂商源码所指示的 U2 session-select 信号。

Windows 枚举出一个 CDC ACM 设备，三个随机的 PING/ACK 对在两个方向上均完成。在线缆从 Android 经由 preloader/LK/Linux 持续连接的情况下，复现了相同结果。

这并不能证明 USB3 gadget、主机/设备角色切换、热插拔或 suspend/resume。

## PMIC、I2C5 和 MT6360

MT6359 稳压器链完成探测。I2C5 由 MT6873 的 clock 和 pinctrl 资源支撑。MT6360 暴露了其 regmap、稳压器、充电器和 TCPC，且实时的 I2C/TCPC 中断计数在增长。

原厂 vendor overlay 最初向主线总线注入了重复的、仅供 Android 使用的 I2C 客户端。正式的 DTS 现在将这些修补重定向到已禁用的占位节点；修正后的拓扑已在硬件上验证。

## 显示 Stage A

来自 Stage A 镜像的直接硬件证据：

```text
11e50000.dsi-phy -> mediatek-mipi-tx
14010000.dsi     -> mtk-dsi
DSI IRQ           registered
MMSYS gates       mm_dsi0 and mm_dsi_dsi0 acquired by the DSI device
DISP domain       on, containing 14010000.dsi
panel             disabled
```

由于未启用任何面板/DRM 模式，MIPI PLL 保持关闭。

## 显示 Stage B

面板设备绑定了 `panel-samsung-s6e8fc01`。其 probe 获取了 GPIO29、GPIO42 和 MT6359 VIBR 稳压器（未启用该电源轨），随后完成了 `mipi_dsi_attach()`。未记录到面板 probe 或 deferred-probe 失败。

这不涵盖面板 prepare/display-on、PLL 锁定、DSI 包传输或屏幕输出。

针对 `display/stage-b-panel` 的公开 `DT Check` 运行 `45933305710` 成功，生成了一个 59,750 字节的 DTB，其 SHA-256 为 `f0882fc50772625adfb21fd148a00b753f528a26f6bdf6d9790a304f96a73900`；它与经过硬件测试的 Stage A DTB 仅在面板 status 属性上有所不同。一个仅含恢复模式的镜像通过了 43 项本地组装检查，随后在硬件上得到验证。

## 显示 Stage C0

公开 `DT Check` 运行 `45943655920` 通过了绑定和单 DTB schema 检查。公开 `Build Mainline` 运行 `45944032565` 编译了 `mtk-smi.o`，并生成了 `Image.gz` 及目标 DTB，无编译器警告。

相对于 Stage B，该 DTB 仅更改了 SMI common 和 LARB0/LARB1 节点。IOMMU、OVL、RDMA 以及承载流量的显示使用方仍处于禁用状态。

随后的 Stage C1 硬件诊断直接观察到位于 `14002000` 的 SMI common 绑定到 `mtk-smi-common`，且两个受审查的 LARB 均绑定到 `mtk-smi-larb`，没有 deferred-probe 条目。

## 显示 Stage C1

公开 `DT Check` 运行 `45947473666` 通过了绑定和单 DTB schema 检查。公开 `Build Mainline` 运行 `45947477132` 编译了 `mtk_iommu.o`，并生成了 `Image.gz` 及目标 DTB，无编译器警告。

该 provider 使用位于 `0x1401d000` 的单个主 MT6873 显示 IOMMU、一个 IRQ、一个 bank 以及两个受审查的 SMI LARB。目前尚无设备使用其 `#iommu-cells`。

首次恢复运行暴露出 `mtk_iommu_probe` 中一处致命的空共享页表链表访问。单 provider 的数据错误地保留了原本用于两个共享页表的 IOMMU 的架构配置。移除该标志位修复了 probe。

重新构建的仅恢复模式镜像随后在硬件上运行。SMI common、LARB0、LARB1 和主 IOMMU 均绑定了各自的预期驱动；IOMMU 将两个 LARB 绑定为 component，且未出现 deferred-probe 条目。这些设备保持 runtime-suspended 状态，没有流量使用方。

这仅证明 provider probe 和 component 链接。DMA 映射、TLB 失效、故障恢复、SMI 流量、suspend/resume 和屏幕输出仍未验证。

## 显示 Stage C2a

仅含恢复模式的 V61 镜像启用了 OVL0、OVL0-2L 和 RDMA0，但未将 MMSYS 注册为 DRM component master。内核为 `v6.18.59`，控制台快照显示：

```text
14005000.ovl   -> mediatek-disp-ovl -> LARB0
14006000.ovl   -> mediatek-disp-ovl -> LARB1
14007000.rdma  -> mediatek-disp-rdma -> LARB0
```

三个消费者全部加入 IOMMU group 0，类型为 `DMA`。IRQ 311、312 和 313 已注册，出现次数始终为零。DISP 电源域处于开启状态；空闲的 provider 保持运行时挂起，其显示时钟被关闭。未观察到 OVL/RDMA 探测失败或延迟探测（deferred probe）条目。

no-scanout 门禁同样成立：`/sys/class/drm/card0` 与 `/dev/dri/card0` 均不存在。预期中的受控 panic 产生了 pstore 记录，之后原有的恢复内容以及受保护分区哈希被还原并完成校验。

这并不能证明 DMA 映射、TLB 失效处理、RDMA/OVL 流量、DRM modeset 或可见输出。

## 显示阶段 C2b V62

V62 将 MT6873 MMSYS 注册为 DRM 组件主控，并启用了直接的 `OVL0 -> RDMA0 -> DSI0` 路径。内核绑定了 OVL0、OVL0-2L、RDMA0、DSI、DSI PHY 与面板，并将三个内存消费者保持在 IOMMU group 0。它报告没有显示探测失败、延迟探测或内核故障。

但 DRM 绑定仍然失败：

```text
mediatek-drm mediatek-drm.7.auto: Failed to find disp-mutex node
```

随后没有出现 DRM card、DRM 节点、framebuffer 节点或可见的白色画面。源码审计发现，补丁 0023 用其自身的驱动注册了 MT6873 mutex，但没有把对应的 compatible 添加到 `mtk_drm_drv.c` 中的 `mtk_ddp_comp_dt_ids[]`。补丁 0038 补上了这一条 DRM 组件映射。

因此 V62 证明了 DRM 绑定之前这一时点的 provider、面板挂接与 IOMMU 拓扑。它不能证明 mutex 编程、modeset、DMA 映射、RDMA/OVL 流量、DSI PLL 锁定或面板输出。

## 显示阶段 C2b V63

V63 包含了补丁 0038 的 mutex 组件映射。DRM 随后绑定了 OVL0、RDMA0 和 DSI；DRM master、card 节点、framebuffer 节点以及已启用的 DSI connector 全部出现。诊断程序完成了白色 framebuffer 写入。

但看不到白色图像。DRM atomic commit 在等待 vblank 时超时三次。在稳定后的快照中，OVL0 IRQ 311 出现一次，而 RDMA0 IRQ 313 为零。显示时钟、1098 MHz MIPI TX PLL、DISP 电源域与 VIBR 稳压器均已启用。

厂商 MT6873 mutex 映射表将 OVL0、RDMA0 和 DSI0 分别分配到 MOD0 的 bit 0、2 和 12。现有的上游 MT6873 表遗漏了 DSI0。补丁 0039 补上该 bit。V63 证明了 DRM 注册、connector 设置、framebuffer 分配/写入以及时钟/provider 状态，但没有证明完成 scanout 或可见输出。

## 显示阶段 C2b V64

V64 包含了 DSI0 mutex 的 MOD0 bit 12。它以与 V63 相同的 DRM、framebuffer 与 connector 状态启动，白色 framebuffer 写入也完成了。

硬件结果没有变化：三次 vblank 等待超时，OVL0 IRQ 311 仍为一次，RDMA0 IRQ 313 仍为零。没有出现白色图像。因此 DSI0 mutex 位并不是阻塞性缺陷。

厂商 MT6873 DRM 源码还暴露出另外两处活动路径差异：RDMA FIFO 为 35840 字节，而非 MT8192 的 5120 字节；OVL start 会编程 `GCLAST_EN`、`OUTPUT_CLAMP` 与 force-relay 模式。补丁 0040/0041 将在 V65 中测试。

## 显示阶段 C2b V65

V65 包含了 DSI0 mutex 位、MT6873 RDMA FIFO 数据与 MT6873 OVL start 设置。它正常启动，并产生与 V63/V64 相同的 DRM/framebuffer/connector 状态。白色 framebuffer 写入完成，但 RDMA0 IRQ 仍为零，vblank 超时三次，且没有出现图像。

这三项改动各自并不足以解决问题。V66 是一个仅用于诊断的 initramfs，使用与 V65 完全一致的内核/DTB。它增加了 DSI/显示 IRQ 证据、DRM debugfs 状态、显示控制器寄存器转储，以及可选的只读 `/dev/mem` MMIO 值。

## 显示阶段 C2b V66

V66 使用与 V65 完全一致的内核与 DTB 在硬件上成功运行。诊断标记与三次快照全部完成，随后是预期中的受控 panic。直接日志证据显示 31 次 DSI 中断和零次 RDMA 中断。DRM framebuffer 与 CRTC 状态为活动，但白色 framebuffer 更新仍产生三次 vblank 超时且没有可见画面。

initramfs 无法读取显示寄存器，因为严格的 devmem 拒绝了 `/dev/mem`；所有上报的 MMIO 值都是 `unavailable`。对厂商 MT6873 `ddp_ovl.c` 的源码审计发现，上游的 start 路径仍然清除 `HF_FOVL_CK_ON` 的 bit 10 以及 `OVL_READ_WRK`/`OVL_BYPASS_SHADOW` 的 bit 20/22。补丁 0042 修正了该寄存器更新。补丁 0043 通过 `of_iomap()` 增加一个临时的、只读的内核侧寄存器快照，以便 V67 定位 OVL -> RDMA -> DSI 路径中哪一段停止推进。

## 显示阶段 C2b V67 构建与烧写

V67 通过了干净的 Linux v6.18.59 构建，CI run `46122277644`。新的诊断编译单元与更新后的 MT6873 OVL 路径在工作流的警告/错误门禁下编译通过。生成的 `Image.gz` SHA-256 为 `1e091bfccdc20f1e39d8114e761d5b1b1effe41d869580b6b7487cff04fbab92`；DTB 未改动。

仅恢复用的镜像通过了全部 59 项装配检查，其 SHA-256 为 `2bd407c97bb8c3a872fed2b12c51b49f2ac01d1e9f250a34240eefc2b828eb11`。烧写工具只写入了 recovery 分区，回读镜像得到相同哈希，随后与完整 recovery 分区哈希 `6d1a73bc6d682df53e9cd4bd94a00fe024bd306a658e7bc56744240c6e07696d` 匹配。未执行重启。下一步证据必须来自 V67 的硬件运行，而不是这次构建或回写的结果。

## 显示阶段 C2b V67 硬件结果

V67 执行成功并保留了完整的寄存器日志。MMSYS 路由和补丁-0042 的 OVL 使能位均存在：

```text
mmsys[0x0f04]=0x00000001
ovl0[0x000c]=0x00500401
ovl0[0x0038]=0x09600438
ovl0[0x0044]=0x100010e0
ovl0[0x0f40]=0xfe000000
```

流水线仍未完成。OVL `INTSTA=0x6025` 报告了异常 SOF、RDMA0 EOF 异常以及帧欠载。RDMA `INT_STATUS=0x2f` 报告了帧、EOF、FIFO 下溢和目标行事件，而 RDMA IRQ 313 保持为零，DSI IRQ 309 保持为 31。互斥锁通过 MOD0 位 0 和位 2 使能了该通路。

精确的 Redmi 10X Android 11 源码揭示了缺失的实时控制项：OVL RDMA 阈值/FIFO/GREQ/缓冲区、LARB0 WRR 端口 2 和 3、LARB 节流 `0x370256`，以及视频模式 RDMA 输出阈值。补丁 0044-0047 实现了这些值并扩展了下一次寄存器快照。V67 中不存在可见输出，IOMMU/SMI 读取完成仍未得到证实。

## 显示阶段 C2b V68 构建与烧写

V68 通过了 Linux v6.18.59 构建运行 `46127177683`。它编译了修改后的 OVL、RDMA 和 SMI 驱动，以及扩展的 MT6873 诊断单元。所得内核 SHA-256 为 `5b402b001e74c738ae3d123802ca9f7b3f999f228b423a60f75feee79a2c01dd`；DTB 保持不变。

仅恢复分区的镜像通过了全部 59 项组装检查，SHA-256 为 `bb2b8c42787ee42afb8897454a46c0ebdbc0a7e98754aceff056ebfeb74716e8`。仅烧写了恢复分区。回读与镜像一致，烧写后的完整分区哈希为 `627629d69b6d6c7c9e3910a568ed7aeafc6fb1fbe4f781c937473cb127491019`。未执行重启。在 V68 恢复分区运行完成之前，功能效果仍未验证。

## 显示阶段 C2b V68 硬件结果

V68 执行成功。所有预期的 OVL GMC/FIFO/GREQ/缓冲区写入和 RDMA 视频阈值写入都出现在内核侧快照中。DSI 保持活动，但 RDMA IRQ 313 保持为零，最初的三次 vblank 等待超时。

OVL 状态保持 `0x6025`，RDMA 状态 `0x77` 保留了 FIFO 下溢和 FIFO 空标志。LARB0 未按供应商源码的要求配置：节流读数为 `0x370246`，WRR 端口 2/3 为零，OSTD 端口读数为 `0x3f3f`。

补丁 0048 在 IOMMU 组件绑定期间配置 MT6873 LARB，在组件生命周期内持有它们的 runtime-PM 引用，并记录即时寄存器回读。下一次硬件运行必须验证 LARB 回读以及 OVL/RDMA 下溢是否消除。

## 显示阶段 C2b V69 构建与烧写

V69 通过了构建运行 `46131176338`，内核 SHA-256 为 `4fa93f9ad287da91b35417f42979b2635fa9656a8b875d51032b923e2597b2ed`。其恢复分区镜像通过了全部 59 项组装检查，SHA-256 为 `d9caef909f6ed9e61d7df499cb781ecfdca9e2d33bbe21103dae8b330434f6d5`。

候选前缀回读完全一致。最初的烧写命令使用了 1 MiB 写块，仅改动了最后一个填充块中镜像之后未使用的间隙；从 16 MiB 起的恢复分区字节与备份一致。烧写脚本现在使用 4 KiB 块。

## 显示阶段 C2b V69 硬件结果

V69 在恢复分区中启动，并在 IOMMU 组件绑定期间强制进行 LARB 配置。然而即时回读仍保持硬件默认值：

```text
larb0 thrt=0x370246 wrr2=0x0 wrr3=0x0 ostd2=0x3f3f
larb1 thrt=0x370246 wrr2=0x0 wrr3=0x0 ostd2=0x3f3f
```

延迟快照与 V68 一致：OVL 状态 `0x6025`，RDMA 状态 `0x77`，RDMA IRQ 313 为零，DSI IRQ 309 为 31。三次 vblank 等待超时。

时钟摘要显示 prepare/enable 计数非零，但四个 SMI 时钟的硬件状态均为 `?`。这与它们在上游和供应商 CCF 定义中作为虚拟时钟的情况一致，而供应商电源域回调直接清除 MMSYS 门控位。补丁 0049 将相同的时钟 ID 映射到真实的 MM0/MM1 门控。

## 显示阶段 C2b V70 构建与预检

V70 通过了 Build Mainline 运行 `46135235963`。内核 SHA-256 为 `27813ac1cebeb85cc89ac3bf59446ce57b6830df39974e6b94a9435412b6de3e`；DTB 哈希保持为 `f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665`。编译器警告/错误扫描无问题，且 `clk-mt6873-mm.o` 已构建。

16,054,272 字节的恢复分区镜像 SHA-256 为 `90918d3f8db33888fa3f58ddd016cf94ae2161fb3cbd1a945c2eeffec10c998c`，并通过了全部 59 项组装检查。只读烧写预检与当前 V69 恢复分区哈希 `3bcdb7329697cb200d3faae3aeeb8241b25c11cb15281338f4a0e4287c973468` 一致。

## 显示阶段 C2b V70 硬件结果

V70 仅烧写到恢复分区并手动启动。用户直接观察到了 Linux 启动文本、颜色正确的 Linux 企鹅，以及物理面板上的纯白色帧缓冲区。

内核日志证实 `mm_smi_common`、`mm_smi_infra`、`mm_smi_gals` 和 `mm_smi_iommu` 从虚拟门控的 `?` 状态变为 546 MHz 下硬件使能的 `Y`。LARB0 保持节流 `0x370256`、WRR 端口 2/3 为 `0x7`，以及供应商 OSTD 序列。寄存器回读将每个有效字节重复为一个 16 位字段，因此 OSTD 端口 2 读数为 `0x2828`，端口 3 读数为 `0x0a0a`。

未发生 vblank 超时。OVL 状态从 `0x6025` 变为 `0x007fc003`，清除了 FME 下溢、RDMA0 异常 EOF、RDMA0 SMI 下溢和异常 SOF。RDMA 状态从 `0x77` 变为 `0x67`，清除了 FIFO 下溢和异常 EOF，而 FIFO-empty 仍处于锁存状态。OVL IRQ 从 38 增加到 292。

RDMA IRQ 313 保持为零，因为 `mtk_crtc_enable_vblank()` 仅在组件零上启用 vblank。这里的该组件是 OVL0，其 IRQ 从 38 增加到 292；RDMA0 的帧结束中断从未被启用。这与上游实现一致。结果仅证明了基本的可见扫描输出；它没有证明连续动画、长时间运行稳定性、独立于引导程序的面板供电、挂起/恢复、Weston 或完整的 PQ 链路。

## 显示阶段 C2b V71 动态帧缓冲

V71 复用了完全相同的 V70 内核和 DTB。只改变了 initramfs。面板先显示一帧白屏，然后以大约两秒的间隔进行了六次白/灰更新。用户直接观察到了正确的顺序，没有冻结、损坏、颜色错误或意外重启。

日志记录下了全部六个 `dynamic_frame` 条目，随后是 `dynamic_test=frames_completed count=6`。延迟快照保留了已启用的 SMI 门控、LARB0 的 throttle/WRR/OSTD 值、OVL `0x7fc003` 和 RDMA `0x67`；没有出现 vblank 超时或显示故障。

这些写入改变了映射的 fbdev 内存，而活动的 CRTC 继续扫描。它们没有产生 DRM atomic 提交或 page-flip 事件。真正的 KMS 客户端是下一个必需的功能测试。

## 显示阶段 C2b V72 DRM 能力探测

V72 复用了 V70 内核和 DTB，并加入了经过审查的独立式 aarch64 `drmprobe`。该探测以读写方式打开了 `/dev/dri/card0`，针对 atomic 和 universal-plane 客户端能力都返回零。它分配并销毁了一个 64x64 XRGB8888 dumb buffer，pitch 为 256，大小为 16,384 字节。

设备报告有一个 CRTC、一个 connector、一个 encoder，没有现存的 DRM framebuffer 对象，最大模式尺寸为 4096x4096。支持 dumb-buffer 和 ADDFB2 modifiers；不支持异步 page flip。

该探测以零退出，随后的白帧写入保持稳定，没有显示警告或 vblank 超时。它没有映射缓冲区、创建 framebuffer、执行 modeset 或提交 page flip。因此真正的 KMS 呈现仍未得到验证。

## 显示阶段 C2b V73 原始 KMS page flip

V73 复用了 V70 内核和 DTB，并加入了独立式 raw-ioctl `drmflip`。它获取了 DRM master，读取处于 1080x2400/63 Hz 模式的 CRTC 59，并分配、映射和注册了两个全尺寸的 10,368,000 字节 XRGB8888 dumb buffer。

三次传统 page flip 完成：

```text
red fb 0x3e    -> FLIP_COMPLETE sequence 295
blue fb 0x3f   -> FLIP_COMPLETE sequence 407
original 0x3c  -> FLIP_COMPLETE sequence 520
```

用户直接观察到大约两秒的红色、两秒的蓝色、原始 framebuffer 的恢复以及最后一帧白屏。该工具恢复了原始 framebuffer，释放了 master 并以零退出。

OVL/RDMA/LARB/SMI 状态保持稳定，没有发生 vblank 超时或显示故障。这证明了真正的 KMS page-flip 呈现。它没有证明完整的合成器、长时间压力测试、独立的面板供电或完整的 PQ 链路。

## 显示阶段 C2b V74 page-flip 压力测试

V74 复用了 V70 内核/DTB，采用 600-flip 压力测试构建。从 60 到 600 的进度检查点全部完成，随后恢复了原始 framebuffer 并成功执行了 drop-master 操作。用户直接观察到了预期的缓慢红/蓝块变化和最后一帧白屏。

压力测试后，OVL 保持 `0x7fc003`，RDMA 为 `0x67`，LARB0 保留其 throttle/WRR/OSTD 配置，四个 SMI 门控全部保持启用，OVL IRQ 达到 1356。没有记录到 vblank 超时、OOM、WARN、BUG、Oops 或显示故障。

这证明了在短时间内大约 600 次连续完成的 flip。数分钟稳定性、内存压力、合成器运行、独立面板供电和完整 PQ 链路仍未得到验证。

## 证据准则

历史测试镜像有意以受控的 panic 结束，以便 pstore 保存日志。刻意触发的 panic 不是被测设备造成的崩溃。

编译通过的驱动程序和成功的探测仍与功能测试分开。当前门控见 `docs/STATUS.md`。
