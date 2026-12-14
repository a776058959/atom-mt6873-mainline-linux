> 本文对应英文原文：[docs/00-overview/STATUS.md](../../../00-overview/STATUS.md)

# 项目状态

基线：Linux stable `v6.18.59`。

默认分支是一个安全的、全部禁用的显示拓扑。在分阶段开发期间验证过的硬件不会在此自动启用。

设备身份目前区分 MT6873 系列的平台字符串与 MT6875 硬件变体。Android 报告 `ro.soc.model=MT6875`，供应商 GPU 选择器观察到 `segment_id=3`，它映射到其 MT6875T 五着色器组路径。

## 已通过硬件证据验证

### 启动与 recovery 流程

- Mainline v6.18.59 使用仅 recovery 分区镜像启动到 initramfs。
- 诊断日志可通过 pstore/expdb 收集。
- 测试后恢复原始 recovery 并进行哈希校验；受保护分区保持不变。

### UART 与时钟

- MT6873 的 topckgen、infracfg 和 apmixed 时钟提供程序完成绑定。
- UART0/UART1 绑定到 `mt6577-uart`；ttyS0 控制台注册成功。

### UFS

- `ufshcd-mtk` 和 `ufs_mtk_phy` 探测成功。
- 三个 Micron UFS LUN 完成枚举。
- 主线 GPT 视图与全部 60 个 Android 分区名称匹配。
- 反复的 4 KiB 读取稳定。
- 四个 `super` ext4 区段可以只读挂载、读取并干净卸载。

未验证：写入、日志重放、加密的 userdata、suspend/resume、错误恢复以及残留的 UIC `PA_TXHSADAPTTYPE` 行为。

### USB 主机

- `xhci-mtk` 探测并创建 USB2 和 USB3 根集线器。
- USB PLL 和 SSUSB 门控时钟已获取。

未验证：外部设备枚举、实际主机传输、热插拔、角色切换或 suspend/resume。

### USB 设备

- MTU3 仅外设高速模式可用。
- Type-C/PHY 会话与模拟调校已应用。
- Windows 枚举 CDC ACM gadget。
- 主机/设备双向数据传输成功。

未验证：USB3 gadget、其他 gadget 功能、热插拔、角色切换或 suspend/resume。

### GPU 前置条件

为只读提供程序探测而准备、构建、通过 schema 校验并刷入 recovery：

- MT6873 系列 SPMI 主时钟与 MT6315 VGPU 稳压器提供程序；
- MFGPLL/MFG 多路复用器与 `mediatek,mt6873-mfgcfg` BG3D 门控；
- 默认关闭的 MFG0 至 MFG6 电源域，带 VGPU 和 VSRAM 电源。
- `mediatek,mt6875-mali` 绑定以及针对一个稳压器和五个 GPU 电源域的 Panfrost 数据；
- 匹配 `mediatek,mt6875` 或 `mediatek,mt6873` 的时钟提供程序根节点；
- 一个完整的 MT6875T GPU 设备树（DT）节点，保持 `disabled` 状态，并去掉了无效的继承 MT8192 OPP 表。

GPU/Panfrost 消费者节点被有意保持禁用。设备报告 MT6875T 五着色器组 GPU 分段，在提供程序测试期间所有 MFG 电源域保持关闭。

Build Mainline 运行 `46288340611` 和 DT Check 运行 `46288285093` 成功。V90 仅 recovery 分区镜像通过了 32 项结构/拓扑检查，并且只写入 `recovery`。随后 V90 启动：SPMI、MT6315、MFG 时钟和默认关闭的 MFG 电源域均存在，而 GPU 仍然缺失。它暴露出一个无效的 SPMI assigned-parent 以及由从零开始的时钟分配不匹配导致的缺失 BG3D 时钟。V91 修复了这两处；Build Mainline 运行 `46352999734` 和 DT Check 运行 `46353002769` 成功，其 recovery 镜像通过了 32 项检查。随后 V91 只刷入 `recovery` 并手动启动。

V91 的硬件证据确认了 `spmi-mtk`、SPMI 客户端 `0-07`（`mt6315-regulator`）、`clk-mt6873-mfg` 和 `mfg_bg3d`，且没有此前的重父（reparent）错误。VGPU 和 VSRAM 读数为 750000 uV，没有 Linux 稳压器用户；MFG0 至 MFG6 保持 `off-0`；被禁用的 GPU 设备缺失。这验证的是提供程序的前置条件，而非 GPU 上电时序、OPP、固件、Job Manager 或渲染。

V91 探测后恢复了原始 recovery 镜像。下一项准备好的源码改动是在已验证的 358 MHz 时钟下通过 BG3D 门控启用 GPU 节点，不做 OPP 或电压改动。它随后作为 V92 仅 recovery 分区的 Panfrost 探测运行；其本身并不代表 GPU 启用已完成。

随后仅 recovery 分区的 V92 探测启动。Panfrost 绑定到 `13000000.gpu`，识别出 `mali-g57`，报告 `shader_present=0x50045`，启用了 BG3D 门控，注册了三个 IRQ，并创建了 `/dev/dri/card0` 和 `/dev/dri/renderD128`。探测之后，运行时自动挂起使 MFG0 至 MFG6 保持关闭；`Vgpu` 保持使能且有一个用户，而 `vsram_others` 处于禁用状态。在此阶段，运行时恢复、Job Manager 提交、OPP 和渲染尚未验证；V96–V129 后来验证了这四项。证据收集后恢复了原始 recovery。

之后在相同的 kernel/DTB 上写入了一个运行时恢复探测镜像并在硬件上运行。

该次运行成功：强制 `power/control=on` 产生了运行时 `active` 状态，所有 MFG 电源域开启，VGPU 有两个用户、VSRAM 有一个用户；恢复 `auto` 后电源域回到关闭状态、VSRAM 回到禁用状态。Job Manager 提交、OPP 和渲染后来由 V96–V129 验证；系统 suspend/resume 仍未验证。

V94 复用相同的 kernel/DTB，从 Arch rootfs 运行 Weston 的 headless GL 路径。Panfrost 仍然正常探测，但 Weston 在创建上下文之前停止，报 `EGL surfaceless platform cannot be used`。rootfs 中存在 Mesa 供应商库，但缺少 libglvnd 的 `egl_vendor.d` 配置，因此未暴露 `EGL_EXT_platform_base`。`weston-simple-egl` 从未运行，Panfrost IRQ 计数保持为零。

V95 尝试通过将 `__EGL_VENDOR_LIBRARY_FILENAMES` 指向 `libEGL_mesa.so.0` 并移除全局 surfaceless 覆盖来修复用户空间的 EGL 选择。V95 的启动仍然因同样的错误失败：libglvnd 期望该变量指定一个 vendor JSON 配置文件，而不是共享库本身。

V96 创建了指向 Mesa 库的 `/mnt/weston-runtime/50_mesa.json`，并将该变量设置为这个 JSON 文件。它通过了 38 项结构检查，并且仅写入 `recovery`，回读哈希匹配，随后启动。

V96 达到了 OpenGL ES 3.1，`GL renderer: Mali-G57 MC5 (Panfrost)`。Weston 的 headless GL 合成器和 `weston-simple-egl` 在 20 秒的客户端时间段内保持存活。Panfrost 作业 IRQ 从 107 增长到 4907，并在客户端停止后达到 5099；MMU IRQ 增长到 2。没有记录到 Panfrost 故障、GPU 复位、作业超时、MMU 故障或 OOM。

在客户端活跃的快照期间，MFG0 到 MFG6 全部开启，VGPU 读数为 750000 uV、两个用户，VSRAM 读数为 750000 uV、一个用户。客户端停止后，这些电源域恢复关闭，VSRAM 被禁用，VGPU 保持启用、一个用户。这证明了 GLES 上下文创建、持续的 GPU 作业完成以及电源状态转换，而非像素正确性或 KMS 扫描输出。

### GPU OPP 与 MFG DVFS

V101 将全部八个 MT6875T OPP 条目与实时稳压器匹配：358/562500、440/587500、523/600000、605/612500、688/625000、772/668750、855/700000 和 902/718750（Hz/uV）。在 VSRAM 固定为 750 mV 的情况下，16 次手动升/降转换成功。

V102/V103 表明，四个或八个默认的 250x250 EGL 客户端不会触发 `simple_ondemand`。V104 使用四个禁用 vsync 的全屏客户端；调频器达到了 902 MHz/718750 uV，但 Panfrost 超时，报告 `DATA_INVALID_FAULT`，并在约 1.4 秒后复位了 GPU。

V105 在启动时将 902 MHz/718750 uV 固定。随后四个全屏客户端运行了 15 秒，没有故障、超时或复位，作业 IRQ 达到 70117。恢复到 358 MHz/562500 uV 也成功了。这将故障隔离到运行时的 MFGPLL 转换，而非 902 MHz OPP 本身。

V106 添加了一个 MFG 复用器速率变化通知器，在 PLL 变化期间将 `mfg_pll_sel` 停靠到 `mfg_ref_sel` 上，但开发板仍然复位。`mfg_ref_sel` 回读为 218400000 或 604999878 Hz，而非 26 MHz，因此停靠的父时钟仍然是一个高速率 PLL。

V107 将 `assigned-clocks` 放到 topckgen 节点本身。V108 将这些属性移到 `mfgcfg` 消费者节点。两个构建都通过了设备树检查，但开发板仍然复位，`mfg_ref_sel` 也没有变成 26 MHz。`clk-conf.c` 会跳过那些提供者正是被探测节点的已分配时钟。

V109 在注册提供者之后，直接从 topckgen 的 probe 设置父时钟。新的 `clk_dbg` 输出显示 `mfg_ref_sel parent=univpll_d6 rate=357999878`：clk 框架为了兑现 358 MHz 的速率请求，再次重新设置了它的父时钟。开发板仍然复位。

V110 添加了补丁 0064，它将 `mfg_ref_parents[]` 限制为仅 `clk26m`，因此速率请求必须使用 `mfgpll_ck`，而停靠路径保持在 26 MHz。构建 Mainline `46455252383` 和 DT Check `46455259853` 成功。随后 V110 启动并确认 `mfg_ref_sel parent=clk26m rate=26000000`：自动调频器完成了 16 次转换，达到 902000000 Hz/718750 uV，四个全屏客户端全部保持存活，Panfrost 作业 IRQ 增长到 85112，并且没有产生超时、故障或复位。

V111 复用 V110 的内核和 DTB，进行三轮负载/空闲循环。两次 recovery 尝试都没有产生受控日志；expdb 记录到看门狗复位（`wdt_status 0x5/0x6`），但用户指出 recovery 入口可能没有成功进入，因此该失败不能归因于脚本或 `kill -9`。V112 使用两轮，在 SIGTERM 后等待五秒，并去掉了体积庞大的 Weston/客户端日志转储。它完成了两轮，均达到 902000000 Hz/718750 uV，每个空闲期后回落到 358000000 Hz/562500 uV，并将作业 IRQ 推进到 107092，没有超时、故障或复位。

V113 保持相同的内核/DTB 和温和循环，在每个负载和空闲阶段后添加精简的 VGPU/VSRAM/MFG0..6 快照。镜像 `b62d00ba...` 完成了两轮：负载阶段读数为 902000000 Hz/718750 uV，VSRAM 在 750000 uV 启用，MFG0..6 开启；空闲阶段读数为 358000000 Hz/562500 uV，VSRAM 禁用，MFG0..6 关闭。作业 IRQ 达到 113893，没有故障。V114 用三轮温和循环重复该流程；镜像 `1e6385d6...` 在硬件上完整通过：每一轮都达到 902000000 Hz/718750 uV，VSRAM 在 750000 uV 启用且 MFG0..6 开启，随后回落到 358000000 Hz/562500 uV，VSRAM 禁用且 MFG0..6 关闭。作业 IRQ 达到 165273，没有故障。V115 运行一个 60 秒的持续 902 MHz 负载阶段；镜像 `ef1b64b6...` 完成了它：20 次探测读数全部为 902000000 Hz/718750 uV，四个客户端全部保持存活，作业 IRQ 达到 271768，VSRAM 在 750000 uV 保持启用且 MFG0..6 开启，空闲阶段回落到 358000000 Hz/562500 uV，VSRAM 禁用且 MFG0..6 关闭。没有发生故障、超时或复位。

V116–V120 是早期的 DRM/llvmpipe 路径，后来被 V124 中的 Mesa KMSRO 工作和 V127/V129 中已验证的客户端路径所取代。V116 把 Weston 从 headless 切换为面向 `/dev/dri/card1`、使用 GL 渲染器的 DRM 后端，开启背光并记录 DRM 卡的信息。内核通过 mediatek-drm 注册了 card1，但经由 seatd 的 Weston 打不开它（`no drm device found`）。V117 使用 `--launcher=direct`，但这个 Weston 构建仍然选择了 libseat，没能打开 card1。V118 探测 card0/card1 的权限和直接 `open()` 访问，然后尝试 `--drm-device=card1`；镜像 `a9645ffe...` 后来被运行。它打开了 card1 并初始化了 EGL/GL，但选中了 llvmpipe，随后因没有可用的输入设备而失败。V119 加入 `--continue-without-input`，先测试显示/KMS 路径；镜像 `7d6ce4bf...` 点亮了 1080x2400@63.3 的 DSI-1，并使能了输出。四个客户端保持存活，但 `job_irq=0`，GPU 停在 358 MHz：Weston 用的是 llvmpipe，客户端没有提交 Panfrost 任务。V120 恢复按客户端转储日志，以确定客户端使用的渲染器；镜像 `9c14f600...` 确认客户端尝试了 Zink，但没能用上 Panfrost。`libweston-15` 没有单独的渲染设备选项；GL 渲染器使用的是显示 DRM fd。那个早期的 llvmpipe 限制后来是通过 Mesa KMSRO 和显式 DMA-BUF 客户端解决的，而不是靠新增 MediaTek 渲染节点。

V121 走 Mesa KMSRO 路线，对 DRM 节点的属主/权限、Mesa DRI 驱动、EGL vendor JSON 和 Mesa 环境变量做只读探测，以确认 MediaTek KMS + Panfrost 渲染配对是否可用。它确认了 card0/renderD128=panfrost、card1=mediatek-drm，权限均为 0600 root:root；chroot 探测无法运行，因为 Arch rootfs 里没有 `/bin/sh`。V122 直接读取 `/arch/usr/lib/dri` 和 EGL vendor JSON：`mediatek_dri.so`、`panfrost_dri.so`、`libEGL_mesa.so.0` 和 `libgbm.so.1` 存在，而 `/usr/share/glvnd/egl_vendor.d` 缺失。V123 确认两个 DRI 驱动都包含 `kmsro`。V124 强制 `MESA_LOADER_DRIVER_OVERRIDE=mediatek`，Weston 报告 `GL renderer: Mali-G57 MC5 (Panfrost)`，DSI-1 1080x2400@63.3 scanout，job IRQ 66110，频率达到 902 MHz。客户端 `weston-simple-egl` 仍然记录 `DRM_IOCTL_MODE_CREATE_DUMB failed`。

V125 对客户端强制 `EGL_PLATFORM=wayland`；Weston 仍为 Mali-G57 MC5 (Panfrost)，DSI-1 scanout 保持使能，四个客户端全部存活，负载阶段读到 902000000 Hz/718750 uV，job IRQ 61902。此时客户端的 DUMB 错误没有变化。V127 和 V129 后来验证了 shm 与 dmabuf 客户端路径；`simple-egl` 的 DUMB 路径是另一个 Mesa/客户端层面的限制。

V126 确认 Arch rootfs 没有 strace/lsof，客户端日志从 `DRM_IOCTL_MODE_CREATE_DUMB failed` 开始也到此结束，这是 Mesa renderonly 在 card1 上创建 scanout 缓冲。V127 使用四个 `weston-simple-shm` 客户端：全部存活，Weston 仍为 Mali-G57 MC5 (Panfrost)，DSI-1 保持 1080x2400@63.3，job IRQ 达到 8961，没有出现 DUMB 错误。面板/KMSRO 路径可正常工作。V129 后来验证了 dmabuf 客户端路径；`simple-egl` 的 renderonly/DUMB 路径仍是另一个客户端层面的限制。用户在物理面板上目视确认了四个动态彩色窗口（两个分开、两个重叠），这是 Panfrost + KMSRO + DSI-1 直接输出像素的证据。

V128 使用四个 `weston-simple-dmabuf-egl` 客户端。Weston 仍为 Mali-G57 MC5 (Panfrost)，DSI-1 scanout，job IRQ 113，但所有客户端都以 `failed to get gbm_bo_handle` 退出。客户端继承了 Weston 为 KMSRO 使用的全局 `MESA_LOADER_DRIVER_OVERRIDE=mediatek`，因此它们渲染节点的 GBM 设备没有加载 Panfrost。这不是内核 DMA/IOMMU 故障。V129 只对客户端把该变量覆盖为 `panfrost`。在硬件上四个客户端全部存活，各自持有 `renderD128` 描述符，Weston 仍为 Mali-G57 MC5 (Panfrost) 且 DSI-1 scanout，job IRQ 升到 8543，没有 GBM/DUMB 错误、GPU 故障或 IOMMU 故障。用户目视确认了四个黑底窗口，里面有移动的彩色方块（两个分开、两个重叠）。对这个客户端而言，完整的 Panfrost -> DMA-BUF -> Weston -> MediaTek KMSRO -> DSI-1 路径已验证。

V130 是带 `CONFIG_DMA_API_DEBUG=y` 和 `CONFIG_IOMMU_DEBUGFS=y` 的诊断构建。它完成了两轮、每轮四个 `weston-simple-dmabuf-egl` 客户端（共八个客户端，全部存活），频率 902 MHz/718750 uV；job IRQ 达到 20506。UFS 在客户端运行前后各做了 32 次 4 KiB 读，哈希一致，dma-buf 回到 0 objects/0 bytes，没有报告 `DMA-API:` 错误、GPU 故障或 IOMMU 故障。`/sys/kernel/debug/iommu` 存在，但 mtk-iommu 没有暴露驱动专属条目，因此 V131 将分别读取显式的 DMA-API 计数器和 M4U/IOVA 信息。

V131 复用 V130 内核，做一轮更短的 dmabuf/UFS 压力测试。四个客户端在 902 MHz/718750 uV 下全部存活，job IRQ 达到 8449，空闲状态回到 358 MHz/562500 uV。显式 DMA-API 计数器读到 `error_count=0`、`all_errors=0` 和 `disabled=N`；`num_errors=1` 只是“最多显示一个错误”的阈值，不是错误计数。UFS 再次做了 32 次 4 KiB 读，哈希一致，dma-buf 回到 0 objects/0 bytes，而 `/sys/kernel/debug/iommu` 只有 `.` 和 `..`，因为 mtk-iommu 没有暴露驱动专属条目。因此第一轮 GPU/显示 + UFS DMA 已经收尾；USB DMA 与挂起/恢复仍待处理。

V132 复用同一份诊断内核，用于一个最小的 CDC ACM gadget
（`1d6b:0104`）。Windows 将其枚举为 COM10，三次
`ATOM-V132-PING`/`ATOM-V132-ACK` 交换全部通过；设备的 UDC 达到
`configured / high-speed` 与 `cdc_ack_count=3`。DMA-API 保持
`error_count=0`、`all_errors=0`、`disabled=N`，dma-buf 仍为 0
个对象/0 字节，且未发生任何 USB/GPU/IOMMU 故障。USB gadget DMA
现已覆盖；USB Host 枚举、M4U 页表检查与挂起/恢复仍未完成。

V138 点亮 USB host 路径。host 模式的 DTB 从 xHCI 节点移除
MT8192 的 `assigned-clocks`，改用当前 GIC 的 4 单元 `interrupts`，
并将 `usb-otg-vbus` 送入 xHCI 的 `vbus-supply`。
在硬件上 xHCI 注册了总线 1 与总线 2，IRQ 313；OTG VBUS 在有一个
使用者时达到 5.05 V，一块 SanDisk Extreme Pro 以高速枚举为
`/dev/sdd`（`removable=1`，250085376 个扇区）。读取前 4 KiB
成功，SHA-256 为 `8dc1b4a7...`，DMA-API `error_count=0`；未发生
USB/GPU/IOMMU 故障。USB host 枚举与 U 盘读取 DMA 现已覆盖。
USB3 设备、热插拔、写入、M4U 页表检查与挂起/恢复仍未完成。

### PMIC、I2C5 与 MT6360

- MT6359 的 regulator/MFD 基础设施完成探测。
- I2C5 与 MT6360 的 MFD、充电器与 TCPC 完成探测。
- 观察到 Type-C 端口/对端（partner）注册与实时 I2C IRQ 活动。

未验证：完整的供电协商、角色反转、VBUS 供电、充电电流控制与
挂起/恢复。

## 显示分阶段推进

### 阶段 A：硬件上已完成

阶段 A 的 DTB 中只启用以下节点：

```text
mipi_tx0   okay
DSI host   okay
panel@0    disabled
```

观察到：

- `11e50000.dsi-phy` 绑定 `mediatek-mipi-tx`。
- `14010000.dsi` 绑定 `mtk-dsi`。
- DSI IRQ 注册成功。
- 获取到 MMSYS 的 `mm_dsi0` 与 `mm_dsi_dsi0`。
- DISP 电源域已开启并包含 DSI 设备。

这不能证明 PLL 锁定、DSI 数据包传输或屏幕输出。

### 阶段 B：硬件上已完成

面板探测阶段只把 `panel@0` 改为 `okay`。其目的是验证：

- `panel-samsung-s6e8fc01` 的驱动绑定；
- `ldo_vibr` regulator 的获取；
- GPIO 29 与 GPIO 42 的获取；
- `mipi_dsi_attach()` 成功。

观察到：

- `14010000.dsi.0` 绑定了 `panel-samsung-s6e8fc01`；
- 面板获取了 MT6359 VIBR regulator 但未启用它；
- GPIO29 与 GPIO42 已获取并保持低电平；
- 探测成功证明 `mipi_dsi_attach()` 返回零；
- 未记录到面板探测错误或延迟探测（deferred-probe）错误。

探测不执行面板 prepare/display-on。屏幕输出仍属后续阶段。

### 阶段 C0：SMI provider 探测在硬件上完成

继承的 MT8192 SMI common 与 LARB0/LARB1 节点被替换为同一地址上的
MT6873 专用 provider。MT6873 的寄存器默认值、总线选择、LARB OSTD
数据以及阈值/SW 标志设置来自厂商源码。

IOMMU、OVL、RDMA 以及所有显示流量仍处于禁用状态。厂商 LARB0 还有
一项上游 `mtk-smi` 尚未建模的额外 WRR 设置；在该问题解决之前不得
启用流量。

公开的 `DT Check` run `45943655920` 与 `Build Mainline` run
`45944032565` 均成功完成。后者编译了 `mtk-smi.o` 并生成：

```text
Image.gz sha256  2a814bb32bc78a4e7330fc2ab18399ba2ef163e22fcc9b7a507088f43a914e19
DTB sha256       b333db80ed5bf9a46a62c1a61658df3fb0e4df879c349ceb87e85782db94a7d9
```

DTB 仍为 337 个节点；相对阶段 B 只改动了已复核的 SMI
common/LARB0/LARB1 节点。后续阶段 C1 的硬件诊断直接观察到
`14002000.smi` 绑定到 `mtk-smi-common`，两个已复核的 LARB 均绑定到
`mtk-smi-larb`，且没有延迟探测条目。

### 阶段 C1：主 IOMMU provider 探测在硬件上完成

继承的 MT8192 IOMMU 节点被替换为厂商确认的主地址上的
`mediatek,mt6873-m4u`。本阶段有意只使用一个 bank 与一个 IRQ，以匹配
当前 MT6873 厂商内核；旧有的 bank1-3 节点不被重新解释为独立的页表
引擎。

只有 LARB0 与 LARB1 连接到该 provider。没有任何设备作为 `iommus`
消费者，OVL/RDMA 仍处于禁用状态。

公开的 `DT Check` run `45947473666` 与 `Build Mainline` run
`45947477132` 均成功完成。后者编译了 `mtk_iommu.o` 并生成：

```text
Image.gz sha256  84c5d3f222a3aa0c02c6ce903799824d9689bdea84db7188a624016772ad7dd6
DTB sha256       59e62d69a097639567b9902aa506c53d27d1c6ae282309409a39702d1e300e2e
```

DTB 仍为 337 个节点。硬件 IOMMU 探测、DMA 映射、TLB 行为与流量行为
最初未做测试。

最初的 recovery 诊断配置为 `CONFIG_PSTORE_CONSOLE=n`、
`CONFIG_PSTORE_PMSG=n` 与 `CONFIG_PSTORE_RAM=m`，因此一次成功的运行
无法保留其日志。配置片段与构建门禁现在强制这三项为 `y`；下一次
硬件运行使用这个重新构建的内核。

首次启用 pstore 的运行随即直接捕获了 IOMMU 探测缺陷：
`mtk_iommu_probe+0x248` 解引用了空的共享页表链表，因为 MT6873 数据
继承了 `SHARE_PGTABLE` 却没有 `.hw_list`。单一主 IOMMU 不再启用该
标志。

重新构建的仅 recovery 分区镜像随后完成了 provider 探测：

- `14002000.smi` 绑定到 `mtk-smi-common`；
- `14003000.larb` 与 `14004000.larb` 绑定到 `mtk-smi-larb`；
- `1401d000.m4u` 绑定到 `mtk-iommu`；
- 两个 LARB 都作为 IOMMU 组件完成绑定；
- 未捕获到任何 SMI/IOMMU 的延迟探测（deferred-probe）条目。

由于尚无设备消费 `#iommu-cells`，这些 provider 仍处于运行时挂起状态。这并不能证明 DMA 映射、TLB 操作、故障恢复、SMI 流量或显示输出可用。

### 阶段 C2a：OVL/RDMA provider 探测在硬件上完成

阶段 C2a 仅启用 OVL0、OVL0-2L 和 RDMA0。这些节点使用显式的 MT6873 compatible，并带有范围很窄的 MT8192/MT8183 驱动数据回退、经核实的 MT6873 时钟 ID、DIS 电源域 17 以及已评审的 IOMMU 端口 ID。

空的 graph 端口满足了上游绑定，但没有声明任何实际生效的显示链路。Color、CCORR、AAL、gamma、postmask、dither、OVL2-2L、RDMA4 以及 DRM 组件 master 仍保持禁用。

公开的 final 分支 `DT Check` 运行 `45990749452` 与 `Build Mainline` 运行 `45986850835` 均成功完成。更早的 DT 运行 `45986324981` 在对绑定补丁文件做仅涉及空白的清理之前，产生了相同的 Build Mainline 输入树：

```text
Image.gz sha256  af8356e0209b3b367d4e19cce5a5bacbe0c11a29f6039d0a9e7d0e5270a00389
DTB sha256       81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

仅 recovery 分区的 V61 镜像通过了 57 项静态汇编检查，SHA-256 为 `f7a2763726a30003499c2ceb713f8192a1ac8a012e89ee51483b358f04534a2f`。随后它在手机上运行了一次，之后被恢复原状。

硬件上的直接观察结果：

- OVL0 与 OVL0-2L 绑定到 `mediatek-disp-ovl`；
- RDMA0 绑定到 `mediatek-disp-rdma`；
- OVL0/RDMA0 关联到 LARB0，OVL0-2L 关联到 LARB1；
- 三个消费者全部加入 IOMMU group 0，类型为 `DMA`；
- 三个显示 IRQ 均已注册，触发次数为零；
- DISP 电源域已开启；空闲的 provider 仍处于运行时挂起状态；
- 未创建任何 DRM card，因此守住了不做 scanout 的边界。

日志与分析器通过了 V61 的全部校验项。原始 recovery 已被恢复，所有受保护分区的哈希也重新校验通过。

在阶段 C2a 时，DMA 映射、TLB 失效、OVL/RDMA 流量、DRM 组件绑定与 scanout 均未验证。阶段 C2b 与 V127/V129 之后验证了基本的 DRM 绑定与 DSI scanout；DMA 映射、TLB 行为与错误恢复仍未确定。

### 阶段 C2b：V62 发现 mutex 组件映射缺失

阶段 C2b 新增了一个 MT6873 的 DRM 组件 master，采用供应商确认的直接主通路 `OVL0 -> RDMA0 -> DSI0`。同时新增了直接 OVL 到 RDMA 选择所需的、供应商定义的 `MMSYS_OVL_CON.CON_OVL0 = 1` 路由。

在最终的 C2b 分支上，公开的 `DT Check` 运行 `46019618614` 与 `Build Mainline` 运行 `46019616018` 均成功完成：

```text
Image.gz sha256  40257fc290f2fdf86e865b50db7b2548c681bae1093ad3f59661cb538db85c82
DTB sha256       81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

仅 recovery 分区的 V62 镜像通过了 59 项静态检查，SHA-256 为 `0eb1ddfebced6c4ab3dfec2ca6534e4e68d405814eb8c47b0ed20b6d751db41f`。它在写入超时与独立的 60 秒看门狗双重约束下，通过 `/dev/fb0` 写入一帧白色画面。

V62 已写入硬件并完成测试。OVL0、OVL0-2L、RDMA0、DSI、DSI PHY 与面板均完成绑定，三个内存消费者仍留在 IOMMU group 0 中。DRM master 未绑定：

```text
mediatek-drm mediatek-drm.7.auto: Adding component match for /soc/ovl@14005000
mediatek-drm mediatek-drm.7.auto: Adding component match for /soc/rdma@14007000
mediatek-drm mediatek-drm.7.auto: Adding component match for /soc/dsi@14010000
mediatek-drm mediatek-drm.7.auto: Failed to find disp-mutex node
```

因此 `drm_master_driver=unbound`、`drm_card_device=absent`，且未写入任何白色帧。直接观察到的失败与 `mtk_ddp_comp_dt_ids[]` 中缺少 `mediatek,mt6873-disp-mutex` 条目相符：补丁 0023 让 mutex 驱动匹配到该节点，但 DRM master 无法把该节点归类为 `MTK_DISP_MUTEX`。补丁 0038 补上了缺失的映射，拓扑检查器现在会拒绝该映射缺失的情况。

原始 recovery 已恢复并重新校验为
`6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6`；
`boot`、`misc` 与 `dtbo` 保持了原有哈希。

### V63：DRM 绑定已修复，帧提交仍然失败

mutex 组件映射被单独拆分为补丁 0038。干净工作树的校验与构建均通过：

```text
DT Check run        46027955491  success
Build Mainline run  46027960323  success
Image.gz sha256     5c1b30891b30d0d3f72900a136819bdce91029ccf29181f6594748e7f9febca1
DTB sha256          81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

仅 recovery 分区的 V63 包通过了全部 59 项检查：

```text
image size      16050176
image sha256    8fa1d18ba959cdc6c9592a0fcc9a2d878f2f77a7581c19087180ee457444f2d6
ramdisk sha256  6c91fbaa6030cb28b2a4c92804752e03a939638b737fe4696dcd1cbb96ce3e78
dt_table sha256 744eeb82e42e84273ea4c226b01eabc153e44efda172344385b3b545ea7e6f80
```

V63 已写入并在硬件上启动。补丁 0038 修复了 DRM 绑定：

```text
mediatek-drm bound OVL0, RDMA0 and DSI
drm_master_driver=mediatek-drm
drm_card_device=present
fb_node_device=present
card0-DSI-1 status=connected enabled=enabled
framebuffer_test=white_frame_written
```

没有出现白色图像。显示流水线未能完成帧：

```text
[CRTC:59:crtc-0] vblank wait timed out
interrupt=311: 1 GICv3 286 Level 14005000.ovl
interrupt=312: 0 GICv3 287 Level 14006000.ovl
interrupt=313: 0 GICv3 288 Level 14007000.rdma
```

OVL0/RDMA0/DSI 时钟、1098 MHz MIPI TX PLL、DISP 电源域和 VIBR 稳压器均已启用。供应商的 `ddp_mutex.c` 将 OVL0 映射到 MOD0 第 0 位、RDMA0 映射到第 2 位、DSI0 映射到第 12 位；主线 MT6873 表格有前两项但遗漏了 DSI0。补丁 0039 仅添加这一缺失的互斥锁输入。V64 必须验证非零的 RDMA 完成中断以及 vblank 超时的消失；可见输出仍是一个独立的硬件结果。

### V64：DSI0 互斥位构建已准备

V64 包含补丁 0039。干净树验证与构建均通过：

```text
DT Check run        46036375152  success
Build Mainline run  46036381292  success
Image.gz sha256     411e07241dc9ea0634ad40a8e230005d4e0467abaf73b53e25da635df329bfc1
DTB sha256          81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

V64 仅 recovery 分区镜像通过了全部 59 项组装检查：

```text
image size      16050176
image sha256    6194f12b7fa5ea4e671a505067a663af4b0ea44fd84492bfc377165dfc6a7953
ramdisk sha256  1d36629bf44997352b6b98c1fb24e3636d640aab86dfb5e075861617b2c49d6e
dt_table sha256 744eeb82e42e84273ea4c226b01eabc153e44efda172344385b3b545ea7e6f80
```

刷机预演通过，恢复预演报告 `already-restored`。V64 尚未写入手机。

V64 已写入并测试。它产生了与 V63 相同的故障：DRM/card/fb 和连接器都存在，白色帧缓冲写入完成，但 vblank 超时三次且 RDMA IRQ 313 仍为零。因此，仅补丁 0039 未能解决这一阻塞性故障。

小米 MT6873 DRM 驱动使用 35840 字节的 RDMA FIFO，而正式版 DTS 继承了 MT8192 的 5120 字节值。它的 MT6873 OVL 启动路径还设置了 `GCLAST_EN`、`OUTPUT_CLAMP` 和强制中继模式，这些在当前主线启动路径中均未应用。补丁 0040 和 0041 添加了明确的 MT6873 OVL 和 RDMA 数据；DTS 现在选择 35840 字节的 FIFO。V65 必须在硬件上验证这些更改。

随后 V65 通过了干净树构建和 recovery 组装：

```text
DT Check run        46042294627  success
Build Mainline run  46042299611  success
Image.gz sha256     6a0ae0af3a2910c4d661e568fbe4d4fd29390d079d5e86b8ae3020d1514c42dc
DTB sha256          f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256        20f1790c090965691330c3913327d3273b31c030c01b2fe24257e958b1920571
```

该镜像通过了全部 59 项组装检查，并写入 recovery，进行了完整回读和受保护分区哈希校验。设备未重启。

V65 硬件验证完全复现了 V63/V64 的故障：DRM 和帧缓冲状态有效，白色写入完成，RDMA IRQ 仍为零且 vblank 超时三次。因此，DSI0 互斥位 12、35840 字节 RDMA FIFO 和 MT6873 OVL 启动设置本身均不充分。

一个仅用于诊断的 V66 镜像复用了完全相同的 V65 内核/DTB，并扩展了 initramfs 以捕获 DSI 中断状态、DRM debugfs 状态和只读 MMIO 值。V66 通过了全部 59 项组装检查，写入 recovery，并在硬件上运行。其标记、early/settled/post-framebuffer 快照以及受控的 `sysrq` panic 均存在。

V66 直接证明了 DSI 控制器处理了面板初始化：IRQ 309 为 `31`，而 OVL IRQ 311 为 `1`、OVL-2L IRQ 312 为 `0`、RDMA IRQ 313 为 `0`，且 `vblank wait timed out` 出现了三次。DRM plane 和 CRTC 状态显示了预期的活动 1080x2400 XR24 帧缓冲，但未发生帧完成或可见输出。所有尝试的 `/dev/mem` 读取都返回 `raw=unavailable`，因为严格 devmem 拒绝了它们。

供应商的 MT6873 `ddp_ovl.c` 从源码 SHA `5339a9bd...` 重新检查。`ovl_start()` 设置 `HF_FOVL_CK_ON` 第 10 位，`ovl_clock_on()` 设置 `OVL_READ_WRK` 第 20 位和 `OVL_BYPASS_SHADOW` 第 22 位。补丁 0042 在启动 MT6873 OVL 时保留这些位。补丁 0043 添加了针对 MMSYS、OVL、RDMA、DSI 和互斥锁寄存器的一次性、只读内核侧延迟快照，使 V67 不再依赖 `/dev/mem`。

随后 V67 通过了干净的 `v6.18.59` 构建：

```text
Build Mainline run  46122277644  success
Image.gz sha256     1e091bfccdc20f1e39d8114e761d5b1b1effe41d869580b6b7487cff04fbab92
DTB sha256          f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
```

构建日志编译了 `mtk_mt6873_diag.o`，且没有编译器警告/错误门控失败。仅 recovery 分区镜像通过了全部 59 项组装检查。它被写入 recovery 分区并回读，大小和 SHA-256 均匹配：

```text
image sha256             2bd407c97bb8c3a872fed2b12c51b49f2ac01d1e9f250a34240eefc2b828eb11
recovery readback sha256 2bd407c97bb8c3a872fed2b12c51b49f2ac01d1e9f250a34240eefc2b828eb11
```

手机保持在 Android 系统中，未重启。硬件执行和寄存器解读仍待进行。

随后 V67 在硬件上成功运行。直接寄存器证据显示：

```text
mmsys[0x0f04]=0x00000001
ovl0[0x000c]=0x00500401
ovl0[0x0038]=0x09600438
ovl0[0x0044]=0x100010e0
ovl0[0x0f40]=0xfe000000
ovl0[0x0008]=0x00006025
rdma0[0x0004]=0x0000002f
mutex0[0x0030]=0x00000005
```

MMSYS 路由、OVL 使能位、1080x2400 图层几何、pitch、地址和 mutex 模块位均已配置。OVL 状态仍然置位 `ABNORMAL_SOF`、`RDMA0_EOF_ABNORMAL` 和 `FME_UND`；RDMA 状态置位 frame/EOF/underflow 标志，而 RDMA IRQ 313 保持为零，DSI IRQ 309 保持在 31。

目标小米 Android 11 源码显示，上游缺少若干 MT6873 实时读路径设置。V68 增加了厂商 OVL GMC/FIFO/GREQ 和 buffer 值、端口 2 和 3 的 LARB0 WRR 值 `0x7`、LARB 节流 `0x370256`、置零 video-mode RDMA 输出阈值，以及额外的 SMI/IOMMU 寄存器诊断。

V68 通过了干净的 Linux `v6.18.59` 构建运行 `46127177683`：

```text
Image.gz sha256  5b402b001e74c738ae3d123802ca9f7b3f999f228b423a60f75feee79a2c01dd
DTB sha256       f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256     bb2b8c42787ee42afb8897454a46c0ebdbc0a7e98754aceff056ebfeb74716e8
```

构建编译了 `mtk_disp_ovl.o`、`mtk_disp_rdma.o`、`mtk-smi.o` 和 `mtk_mt6873_diag.o`。仅 recovery 分区镜像通过了全部 59 项组装检查，且只写入 recovery。回读与镜像哈希一致；V68 的 recovery 分区哈希为 `627629d69b6d6c7c9e3910a568ed7aeafc6fb1fbe4f781c937473cb127491019`。手机保持在 Android 系统中，未重启。

V68 在硬件上运行。其 OVL 和 RDMA 调优值全部存在：

```text
ovl0[0x00c8]=0x03ff03ff
ovl0[0x00d0]=0x01800000
ovl0[0x01e0]=0x207f00ff
ovl0[0x01f8]=0xf1ff7777
ovl0[0x020c]=0x00008040
rdma0[0x0040]=0x88c00000
```

故障仍然存在：OVL 状态仍为 `0x6025`，RDMA 状态为 `0x77` 并带有 FIFO underflow/empty 标志，RDMA IRQ 313 保持为零，三次 vblank 等待超时。LARB0 未保留预期配置：

```text
larb0[0x0024]=0x00370246
larb0[0x0108]=0x00000000
larb0[0x010c]=0x00000000
larb0[0x0208]=0x00003f3f
```

预期值为 `0x370256`、端口 2/3 的 WRR `0x7` 以及端口 2 的 OSTD `0x28`。补丁 0048 在 IOMMU 组件绑定期间强制配置 MT6873 LARB，保持 runtime PM 直到解绑，并记录即时回读。

V69 通过了干净的 Linux `v6.18.59` 构建运行 `46131176338`：

```text
Image.gz sha256  4fa93f9ad287da91b35417f42979b2635fa9656a8b875d51032b923e2597b2ed
DTB sha256       f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256     d9caef909f6ed9e61d7df499cb781ecfdca9e2d33bbe21103dae8b330434f6d5
```

镜像通过了全部 59 项组装检查。一次 1 MiB 块写入只改变了最后一个填充块内候选之后未使用的间隙；候选前缀精确回读，且从偏移 16 MiB 起的每个 recovery 字节都与备份一致。V69 脚本现在使用 4 KiB 写入。

随后 V69 在 recovery 中运行。其绑定时诊断回读仍为 `0x370246 / 0x0 / 0x0 / 0x3f3f`，证明即使是强制的组件绑定配置也未在 LARB0 中保留。延迟诊断快照未变：OVL 状态保持 `0x6025`，RDMA 状态保持 `0x77`，RDMA IRQ 313 保持为零，所有观察到的 vblank 等待均超时。

V69 的 initramfs 时钟转储确定了下一个具体阻碍。它读取了以下实时 `clk_summary` 条目：

```text
mm_smi_common  2 2 0 0 0 0 ... ?  14002000.smi
mm_smi_infra   2 2 0 0 0 0 ... ?  14002000.smi
mm_smi_gals    3 3 0 0 0 0 ... ?  14002000.smi
mm_smi_iommu   2 2 0 0 0 0 ... ?  1401d000.m4u
```

非零的 prepare/enable 计数证明消费者请求了这些时钟；`?` 硬件状态是时钟 provider 没有 gate 后端的直接证据。补丁 0020 曾将四者全部声明为 `GATE_DUMMY`。厂商 CCF 也将其标记为 dummy，但厂商 power-domain 代码单独清除了 MMSYS CG0 位 11/17/27 和 CG1 位 0。补丁 0049 现在在上游 `mtk_clk_register_gates()` 中将这四个时钟表示为真实的 MMSYS gate。

V70 通过了干净的 Linux `v6.18.59` Build Mainline 运行 `46135235963`。编译器警告/错误扫描干净，构建日志显示 `drivers/clk/mediatek/clk-mt6873-mm.o` 已编译：

```text
Image.gz sha256  27813ac1cebeb85cc89ac3bf59446ce57b6830df39974e6b94a9435412b6de3e
DTB sha256       f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256     90918d3f8db33888fa3f58ddd016cf94ae2161fb3cbd1a945c2eeffec10c998c
```

仅 recovery 分区镜像为 16,054,272 字节，通过了全部 59 项组装检查。非写入烧录预检确认了预期的当前 recovery 哈希 `3bcdb7329697cb200d3faae3aeeb8241b25c11cb15281338f4a0e4287c973468`。

V70 随后仅写入 recovery 分区并手动启动成功。四个 SMI 时钟在 546 MHz 下报告硬件使能 `Y`。LARB0 保持 throttle `0x370256`、WRR 端口 2/3 为 `0x7`、OSTD 端口 2 回读 `0x2828`。物理面板显示了 Linux 启动文字、彩色 Linux 企鹅以及纯白的 framebuffer。

此前的 vblank 超时消失了。OVL 状态从 `0x6025` 变为 `0x007fc003`，清除了 FME underflow、RDMA0 异常 EOF、RDMA0 SMI underflow 和异常 SOF。RDMA 状态从 `0x77` 变为 `0x67`，清除了 FIFO underflow 和异常 EOF，同时 FIFO-empty 仍保持锁存。RDMA IRQ 313 读为零，因为 `mtk_crtc_enable_vblank()` 只使能 component 0，而在这条路径上它就是 OVL0。OVL0 IRQ 从 38 推进到 292，且没有 vblank 等待超时，与上游实现一致。

这为直接的 `OVL0 -> RDMA0 -> DSI0` 路径确立了基本的可见输出。V76/V80/V127/V129 后来验证了动画、长时间 flip 压力以及用户态 Weston/Panfrost 输出；独立的面板上电与完整的 PQ 链路仍未验证。

V71 复用了完全相同的 V70 内核/DTB，只改动 initramfs。它先写入一帧初始白色画面，随后进行六次定时的白/灰更新。用户直接观察到了正确的两秒节奏，没有冻结、画面损坏或颜色错误。全部六次写入与延迟快照均已完成。LARB0、OVL `0x007fc003`、RDMA `0x67` 以及全部四个已使能的 SMI 门控保持稳定，没有 vblank 超时或显示故障。

直接的 fbdev 写入并没有让 OVL IRQ 超过初始 modeset 产生的值，这区分了 framebuffer 内存更新与 DRM page-flip 事件。下一个显示关卡是真正的 DRM 用户态客户端。

V72 在同一个 V70 内核与 DTB 上加入了一个经过审查的 freestanding aarch64 `drmprobe`。它以读写方式打开 `/dev/dri/card0`，启用了 atomic 与 universal-plane 客户端能力，分配并销毁了一个 64x64 XRGB8888 dumb buffer，并枚举出一个 CRTC、一个 connector 和一个 encoder。显示寄存器与白帧路径保持稳定，没有告警或 vblank 超时。

该探针尚未映射 framebuffer、提交 page flip 或等待 flip 完成事件。真正的 DRM page-flip 仍是下一个功能关卡。

V73 使用同一个 V70 内核与 DTB 加入了一个经过审查的 freestanding `drmflip` 工具。它获取 DRM master，在 1080x2400/63 Hz 下读取 CRTC 59，分配并映射两个 10,368,000 字节的 dumb buffer，创建 framebuffer 62 和 63，并提交了三次 legacy page flip。红色、蓝色以及原始 framebuffer 分别在序列号 295、407 和 520 收到 `DRM_EVENT_FLIP_COMPLETE` 事件。用户观察到约两秒红色、两秒蓝色、原始控制台恢复，随后是白色画面。

该工具以零值退出并释放 DRM master。OVL/RDMA/LARB/SMI 状态保持稳定，没有 vblank 超时或显示故障。真正的主线 KMS page-flip 呈现现已通过硬件验证。

V74 用同一个内核/DTB 运行了 600 次 flip 的压力构建。从 60 到 600 的每个进度检查点都已完成，随后恢复了原始 framebuffer 并输出 `DROP_MASTER=0`。用户直接观察到红色、蓝色、预期的缓慢红/蓝块变化、原始 framebuffer 的恢复以及最终的白色画面。OVL 保持 `0x7fc003`，RDMA 保持 `0x67`，LARB 和所有 SMI 门控保持使能，OVL IRQ 达到 1356，且没有发生 vblank 超时、OOM、WARN 或显示故障。

持续的短时 KMS page flipping 现已通过硬件验证。剩余工作是更长时间/内存压力下的压力测试、真正的合成器以及不依赖引导程序的面板供电。

补丁 0050 增加了一个标准背光设备，其底层使用面板原始厂商确认的 DCS `0x51` 写入，保留既有的默认亮度 1023，并通过 `max_brightness=2047` 暴露 11 位范围。它并未启用未经验证的 MMSYS PWM 路径。干净的 Linux `v6.18.59` 构建运行 `46148455487` 通过，编译了 `panel-samsung-s6e8fc01.o` 且编译器告警/错误为零，并产出：

```text
Image.gz sha256  b0401eaa7194e7cde27221bfd18dd9e1962b6597e96a1c5a45902d3f694b080e
DTB sha256       f041bf87b0b7b9df72be2e00b274c184b19eb7ea4625b5f0211f7ddd2288d665
image sha256     38acb2148371ec240f02e4cee16f8182f3c0e99f513867866011f0a100674a2c
```

16,064,512 字节的仅 recovery 分区 V75 镜像通过了 62 项静态检查，且仅写入 `recovery`；候选镜像回读与其 SHA-256 一致。在用户手动进入 recovery 之前，手机一直停留在 Android。

V75 随后通过硬件验证。标准背光注册为 `14010000.dsi.0`，`max_brightness=2047`，所请求的每个亮度级别 `0, 64, 256, 512, 1024, 2047, 1023` 都精确回读。用户观察到了正常的亮度行为。在 SMI 门控、MIPI TX PLL、VIBR 稳压器、OVL/RDMA 与 LARB 状态保持有效的同时，DSI IRQ 从 33 推进到 47。没有发生亮度传输失败、vblank 超时或显示故障。受控 panic 之后，手机返回 Android。

V76 复用了 V75 的内核/DTB，并运行了一次持续数分钟的 KMS 压力构建：

```text
12,000 completed page flips
216 seconds measured stress interval
12 buffer-churn cycles
4 full-size dumb buffers per cycle
48 buffers created and released in total
DMA-BUF final state: 0 objects, 0 bytes
```

全部 20 个进度检查点和全部 12 个 churn 周期均已完成。内存保持稳定（`MemAvailable` 之前为 5,708,340 kB，之后为 5,688,740 kB），OVL IRQ 达到 12,854，OVL/RDMA/LARB/SMI 状态保持不变。用户未观察到死机、花屏、异常色块或意外重启，手机返回了 Android。

开头附近上报的看似 `v60` 的文本经过了核查：V76 的 initramfs 和诊断标记中不含 `V60` 字符串。解压后的内核包含三处普通的 `v60` 出现，全部来自不相关的上游 `5p49v60` 调节器驱动名称。它并不是镜像中遗留的 V60 测试标记。

V77-V79 从 `sdc58` 上的只读 Arch Linux ARM rootfs 点亮了 Weston 15.0.1。V78 证明了 libseat 的 `builtin` 后端不可用。V79 添加了 Arch 的 `seatd 0.9.3`；随后 libseat 授予了会话控制权，Weston 以原子模式设置打开了 `/dev/dri/card0` 并启用了 `DSI-1`。Weston 一直存活到测试框架将其停止。

最初的几次运行没有显示动画客户端，因为测试框架等待的是错误的 Wayland socket 路径。V80 将检查移至 `/run/user/0/wayland-0`，显式选择 `wayland-0`，并启动了 `weston-simple-shm`。硬件日志显示客户端存活且 OVL IRQ 从 7 增长到 3,552；用户观察到 Weston 背景上的动画 256x256 客户端。

V81 同时启动了全屏客户端和动画客户端。两者都存活，但全屏顶层窗口覆盖了普通客户端，且 OVL IRQ 在 30 秒和 60 秒快照之间没有推进。因此 V82 依次对它们进行了测试：约 15 秒的全屏输出，随后约 60 秒的动画。

V82 直接记录了两个阶段以及 `weston_simple_shm_alive=yes`。OVL IRQ 从全屏阶段的 535 推进到动画 30 秒时的 2,275 以及动画 60 秒时的 4,023。DSI 保持连接并启用，没有 IOMMU 故障、欠流、vblank 超时或驱动警告。用户观察到了全屏图案，随后是不断变色的动画窗口。

主线显示栈现已通过真实的 Wayland 合成器完成了硬件验证。Weston 使用了 Pixman 软件渲染。物理输入、GPU 加速、持久化的桌面根文件系统以及 suspend/resume 仍未验证。

I2C0 触摸调查确认，活跃器件是地址为 `0x38` 的 FocalTech FT3518，而 Goodix 节点被禁用。补丁 0051 添加了厂商支持的 `imp_iic_wrap_n` 时钟提供器，正式的 DTS 以经过验证的寄存器/中断/时钟/引脚资源重建了 I2C0，V83 添加了一个只读的 FT3518 寄存器探针。DT Check run `46211650005` 和 Build Mainline run `46210768565` 均通过。V83 仅写入 `recovery`，回读与 candidate-prefix 匹配，手机保持在 Android 中。

V83 随后启动并证明了 I2C 控制器路径：`/dev/i2c-0` 注册为 `i2c-mt65xx`，GPIO204/205 由该控制器持有，FT3518 寄存器事务以 `-ENXIO` 完成，这意味着是地址 NACK 而非超时。V84 添加了 MT6360 LDO2 VTP 调节器，并在再次探测控制器之前加入了一个用户态 GPIO20 复位脉冲。V84 的 DT Check run `46214710167` 和 Build Mainline run `46215262666` 均通过，最终的仅 recovery 分区镜像通过了 79 项结构检查。该镜像仅写入 `recovery`，回读匹配，手机保持在 Android 中。

V84 随后启动。通过 `/dev/gpiochip0`，GPIO20 的线路请求、输出低电平、释放为高电平以及整个 FT3518 复位序列都成功了，但所有 FT3518 读取仍返回 `-ENXIO`，且没有记录到 `vtp` 调节器。Linux v6.18.59 的 MT6360 调节器驱动查找的是单数子节点名 `regulator`，这与真实的 MT8195/MT8395 板级 DTS 文件一致；V84 使用了 `regulators`。V85 修正了该节点名，并在诊断中添加了显式的 MT6360 绑定/调节器枚举。DT Check run `46217761456` 和 Build Mainline run `46217761381` 均成功，包括严格的警告/错误门限，并产生了相同的 DTB 哈希。V85 的 recovery 镜像通过了 79 项结构检查，且仅写入 `recovery`；candidate-prefix 和全分区回读都与预期值匹配。

V85 随后启动，并将 MT6360 LDO2 注册为 `vtp`，电压为 3.3 V，状态为 `enabled`；GPIO20 的输出低电平和复位释放高电平 ioctl 也都返回零。FT3518 在地址 `0x38` 仍然 NACK。因此 V86 匹配了厂商的 400 kHz I2C0 速率，添加了 gpio-cdev 的芯片/线路标识与输出回读，请求厂商的复位上拉偏置并带有回退方案，并将复位后的 chip-ID 就绪窗口延长到两秒以上。DT Check run `46228104185` 和 Build Mainline run `46228104367` 均成功并产生了相同的 DTB。V86 镜像通过了 79 项结构检查，且仅写入 `recovery`；candidate-prefix 和全分区回读都与预期值匹配。

V86 随后启动并确认了 SoC 的 PIO 映射和复位路径：`gpiochip0` 是 `pinctrl_paris`，有 228 条线路，GPIO20 的上拉/输出请求成功，输出回读为 1。FT3518 在经过十次 400 kHz 尝试后仍然 NACK。V87 添加了厂商风格的 GPIO21 输入上拉、MediaTek I2C 驱动中精确的 `irq_stat` 日志、I2C5 时钟基线以及相关的 IO-rail 状态日志。DT Check run `46232105871` 和 Build Mainline run `46232105682` 成功；仅 recovery 分区镜像通过了 79 项检查并已刷写。在点亮接下来的核心子系统期间，触摸现已被列为延后项。

V88 验证了 `cust` 这个 Arch rootfs 在硬件上以只读方式挂载。tmpfs 挂载掩盖了其预先创建的 overlay 目录，因此 V88 没有启动 systemd。V89 修正了挂载顺序，并收紧了 PID 命名空间和多用户检查。它复用了 Build Mainline run `46234673880` 的内核和 DTB；重新打包的 recovery 镜像通过了 79 项结构检查，且仅写入 `recovery`，前缀回读匹配。一次手动 V89 启动验证了只读根目录和易失性 overlay；systemd 在子 PID 命名空间中到达了 `basic.target`。一次只读审计确认该 rootfs 缺少 `/bin/sh`、`systemctl` 及其他工具。完整发行版的测试被延后；`multi-user.target` 仍未验证。

## 待办事项

- 将 `weston-simple-egl` 通过 KMSRO 路径创建缓冲区视为独立的 Mesa/客户端限制；V129 的 dmabuf 客户端路径已验证，因此继续推进 IOMMU/DMA 以及 suspend/resume；
- 不依赖 LK 预初始化的独立面板/背光上电；
- 完整发行版以及显示管理器/会话启动，延后至内核硬件支持取得进展且具备完整 rootfs 时再进行；
- 显示输入设备、seat 分配和交互式客户端（触摸延后至核心 rootfs、GPU/IOMMU、面板供电以及 suspend/resume 完成后再进行）；
- 完善厂商 PQ 组件链和路由；
- MT6873 SMI 流量验证、LARB0 WRR 处理以及旧式 IOMMU bank 故障报告；
- IOMMU DMA 映射、TLB 故障/恢复以及 suspend/resume；
- 摄像头、音频、视频编解码及其他多媒体模块；
- 完整的 pinmux/eINT 生命周期验证；
- 存储、USB、PMIC 和显示方面的 suspend/resume 与错误恢复。
