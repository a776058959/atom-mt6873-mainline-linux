> 本文对应英文原文：[docs/30-subsystems/iommu-gpu/GPU-PREREQUISITES.md](../../../../30-subsystems/iommu-gpu/GPU-PREREQUISITES.md)

# MT6875T GPU 前置条件构建

## 目的

验证 MT6875T Mali GPU 所需的电源、时钟和调节器拓扑，但不启用 Panfrost，也不给 GPU 上电。

设备报告 `ro.soc.model=MT6875`。其供应商 GPU 选择器返回 `segment_id=3`，该值选择 MT6875T 五着色器组路径。共享平台代码使用 MT6873 系列名称。

## 内核改动

- 添加 MT6873 系列 SPMI 主时钟链；
- 在 SPMI USID 7 上注册 `mediatek,mt6315-regulator` VGPU；
- 添加 MT6359 `vsram_others`；
- 添加 MFGPLL、`mfg_pll_sel`、`mt6873-mfgcfg` 和 BG3D 门控；
- 暴露默认关闭的 MFG0 至 MFG6 电源域；
- 添加 `mediatek,mt6875-mali` Panfrost 数据，包含一个调节器和五个域；
- 保持 GPU 节点禁用。

## 验证

```text
validated code commit 1d27f7d
Build Mainline run  46288340611  success
DT Check run        46288285093  success

Image.gz SHA-256    84b3064b406e7bcd9e214a3393a1dfdd51c8c86713127e8c2da5071118757806
DTB SHA-256         e86f3e30d74a39fa7ac03d68f92501e035ba2a447ba3036a005f2089f2f16826
initramfs SHA-256   9776f20c3522ffc6c6dff2d94f4ba7af2e8135c9f014e0b1eed0361071f30562
V90 image SHA-256   a06ebcf9cf283cc6006ab8d9ba76308a8b1d6606e3b661ab7bc4d483c40810b4
```

完整内核构建编译了 MT6315 调节器、SPMI PMIF、MFG 时钟提供者和 Panfrost 对象。DT Check 和 Build Mainline 生成了相同的 DTB。V90 镜像通过了 32 项结构和拓扑检查。

## 刷写状态

只写入了 `recovery`。候选前缀回读与 V90 镜像一致。

```text
recovery before  06259ce84327d010ec418d8cbf9de6e7c1a5ec1fc6430dc630fcf2b11dad02db
recovery after   17c32f94a2caa90064ebfa791da713dcbf1236913c37e785e7334407b3a36ac5
```

刷写脚本没有重启手机。

## V90 硬件结果

V90 成功启动并保留了 pstore 证据：

- `10027000.spmi` 绑定到 `spmi-mtk`；
- SPMI 客户端 `0-07` 绑定到 `mt6315-regulator`；
- `13fbf000.clock-controller` 绑定到 `clk-mt6873-mfg`；
- VGPU 和 VSRAM 回读为 750000 uV；
- MFG0 至 MFG6 均报告 `off-0`；
- `13000000.gpu` 不存在，证明被禁用的 GPU 节点没有进行探测。

观察到两个提供者缺陷：

- `spmi_mst_sel` 无法重新设置父时钟为 TOPCKGEN 的 `f26m_sel` 包装器（`-EINVAL`）；SPMI 只使用了引导程序预选的 `clk26m`；
- `mfg_bg3d` 不存在，因为单门控描述符只分配了一个槽位，而绑定 ID 是供应商值 1。

V91 将指定的父时钟改为根时钟 `clk26m`，并对 BG3D 门控使用上游提供者 ID 0，同时保留硬件门控移位 0。它还记录了调节器 `num_users` 和实际的 `spmi-mtk` 驱动名称。该修复已提交为 `9ace8f5`。Build Mainline run `46352999734` 和 DT Check run `46353002769` 均成功：

```text
Image.gz SHA-256    3f8b7150244409f83fe3402531d1c9508686611c19570e843cb46d2e5bd356fc
DTB SHA-256         22492a61cc5227a99422dccb9e7c5ecae286ab3ef443cba24bfe8ee57f3c42da
initramfs SHA-256   b192061c089ea479ff05755d9dfe8a5171f84896b384951cb42bcfd814d9fcca
V91 image SHA-256   ab43a0be021d3c2554e26705acd8fb33c6ef8d1255baec79059a710a42c7919c
```

V91 镜像通过了 32 项结构/拓扑检查。

## V91 硬件结果

V91 只写入了 `recovery` 并手动启动。前缀回读与镜像一致，完整的 recovery 分区哈希变为 `b10dc6fd1ccac49a32c0a1f9f235138320383c4793b62a9776d93d0ef41caa24`。

pstore 控制台记录显示：

- `10027000.spmi` 绑定到 `spmi-mtk`；
- SPMI 客户端 `0-07` 绑定到 `mt6315-regulator`；
- `13fbf000.clock-controller` 绑定到 `clk-mt6873-mfg`；
- 没有 `failed to reparent spmi_mst_sel` 消息；
- `spmi_mst_sel` 为 26000000 Hz，被 `10027000.spmi` 消耗；
- `mfg_bg3d` 存在于 357999878 Hz，prepare/enable 用户数为零；
- VGPU 和 VSRAM 读为 750000 uV，`num_users=0`；
- MFG0 至 MFG6 均保持 `off-0`；
- `13000000.gpu` 仍然不存在；
- `probe_complete=yes`，随后是预期的受控 panic。

捕获的控制台日志 SHA-256 为 `c2176928dd1d5f02982f3ed1bfea0174f7f17e6ab2cc233c91cf0d0edf3f4740`。探测之后，未改动的 `boot`、`misc` 和 `dtbo` 哈希与其既有值一致。随后恢复了原始 recovery，并验证为 `6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6`。

这仅验证了提供者的前置条件。已启用的调节器状态是从引导阶段继承而来，没有 Linux 消费者；它并没有验证 GPU 上电时序。

## 下一次探测的准备

下一次源码改动将启用 GPU 节点，并使用 `mfgcfg` BG3D 门控作为其时钟，同时保留引导程序确立的 358 MHz 频率和 750000 uV VGPU。DVFS 和 OPP 被有意排除，直到供应商 MFGPLL 后分频器和 MT6875T 电压表被建模为止。

源码侧的 DTS 和检查器改动已在本地检查。它尚未从源码编译，因为这台 Windows 主机没有完整的 Kbuild 工具链。因此，通过只更改 GPU 节点的 `status` 和 `clocks` 属性，从已验证的 V91 内核派生出一个仅用于 recovery 的诊断候选镜像。它只写入了 `recovery`，前缀回读一致，完整分区哈希也符合预期。Panfrost 探测结果记录如下。

## V92 Panfrost 探测结果

V92 从 `recovery` 启动。Panfrost 绑定到 `13000000.gpu` 并报告：

```text
clock rate = 357999878
mali-g57 id 0x9093 major 0x0 minor 0x0 status 0x0
shader_present=0x50045 l2_present=0x1
[drm] Initialized panfrost 1.4.0 for 13000000.gpu on minor 0
```

BG3D 门控由 `13000000.gpu` 使能；三个 Panfrost IRQ 已注册；`/dev/dri/card0` 与 `/dev/dri/renderD128` 已创建。MediaTek 显示设备移动到 `card1`。

在 15 秒快照时，Panfrost 已经处于运行时自动挂起：MFG0 到 MFG6 为 `off-0`，`Vgpu` 为 750000 uV、`num_users=1`，`vsram_others` 已禁用且无使用者。这说明的是空闲状态，而不是上电序列。

该探测证明了驱动绑定、GPU 识别、MMU/Job Manager 初始化以及 DRM 节点创建。它并不证明运行时恢复、GPU 作业、中断完成、OPP/DVFS 或渲染。

在收集完 V92 的 pstore/expdb 证据之后，原始 recovery 镜像已被恢复并校验。

后续的 recovery 探测复用 V92 内核与 DTB，把 GPU 从运行时自动挂起强制切到 `power/control=on`，采集 MFG/稳压器/时钟状态，恢复 `auto`，并再次采集挂起状态。它已组装并通过 dry-run 检查，只写入 `recovery`。

后续探测随后启动。强制 `power/control=on` 使运行时状态从 `suspended` 变为 `active`；MFG0 到 MFG6 变为 `on`，VGPU 读数为 750000 uV、两个使用者，VSRAM 读数为 750000 uV、一个使用者。恢复 `auto` 后各域回到 off，VSRAM 回到禁用。未报告电源域、稳压器、时钟或 runtime-PM 错误。

这验证了运行时恢复与活动电源拓扑，但没有验证 GPU 作业、Job Manager 中断完成、OPP/DVFS、系统挂起/恢复或渲染。

再一个 recovery 镜像复用同一内核/DTB，并以只读方式挂载测试用的 Arch rootfs。V94 启动时 Panfrost 仍正常探测，但 Weston 在创建 GL 上下文之前就停止了：

```text
Error: EGL surfaceless platform cannot be used.
fatal: failed to create compositor backend
```

该 rootfs 有 Mesa 的 `libEGL_mesa.so.0`，但没有 `/usr/share/glvnd/egl_vendor.d` 配置。因此 libglvnd 分发器没有暴露 `EGL_EXT_platform_base`，而 Weston 15 的 surfaceless 渲染器需要它。`weston-simple-egl` 从未运行，Panfrost IRQ 计数保持为零。

V95 保持内核与 DTB 不变，尝试用 `__EGL_VENDOR_LIBRARY_FILENAMES=/usr/lib/libEGL_mesa.so.0` 让 libglvnd 直接指向已有的 Mesa vendor 库；同时它也移除了全局的 `EGL_PLATFORM=surfaceless` 覆盖。V95 镜像通过了 38 项结构检查，只写入 `recovery`，前缀与全分区回读哈希均匹配。V95 启动时仍失败于同一个 EGL 错误。libglvnd 期望 `__EGL_VENDOR_LIBRARY_FILENAMES` 中是 vendor JSON 的**配置路径**，而不是共享库路径，所以 V95 的 `.so` 值被拒绝。

V96 创建一个有效的 `50_mesa.json`，指向 `/usr/lib/libEGL_mesa.so.0`，并设置 `__EGL_VENDOR_LIBRARY_FILENAMES=/mnt/weston-runtime/50_mesa.json`。它通过了 38 项结构检查，只写入 `recovery` 且回读哈希匹配，随后启动。

V96 到达了 Mesa Panfrost 渲染器：

```text
Using rendering device: /dev/dri/renderD128
EGL version: 1.5
GL version: OpenGL ES 3.1 Mesa 26.2.5-arch1.1
GL renderer: Mali-G57 MC5 (Panfrost)
Using GL renderer
```

Weston 的无头 GL 合成器与 `weston-simple-egl` 在 20 秒的客户端运行区间内保持存活。Panfrost 作业 IRQ 从 107 增加到 4907，客户端停止后达到 5099；MMU IRQ 增加到 2。日志中没有 Panfrost 故障、GPU 复位、作业超时、MMU 故障或 OOM。

在客户端活跃时的快照中，MFG0 到 MFG6 为 on，VGPU 读数为 750000 uV、两个使用者，VSRAM 读数为 750000 uV、一个使用者。客户端停止后，MFG0 到 MFG6 回到 off，VSRAM 被禁用，VGPU 保持使能并有一个使用者。这证明了 GLES 上下文创建、持续的 GPU 作业提交与中断完成，而不是像素正确性或 KMS 扫描输出。

## V101-V110 OPP 与 MFG 时钟点亮

V101 添加了全部八个 MT6875T OPP 条目，并对照实时的稳压器校验每个电压：358/562500、440/587500、523/600000、605/612500、688/625000、772/668750、855/700000 与 902/718750（Hz/uV）。十六次手动切换全部成功，VSRAM 固定在 750000 uV。

V102/V103 表明默认的 EGL 客户端尺寸不会把 `simple_ondemand` 调高。V104 使用四个全屏客户端并关闭 vsync，调频器确实到达 902 MHz/718750 uV，但 Panfrost 因 `DATA_INVALID_FAULT` 超时，并在约 1.4 秒后复位 GPU。

V105 从启动起就锁定 902 MHz/718750 uV。四个全屏客户端运行 15 秒，没有故障、超时或复位；作业 IRQ 达到 70117，恢复 358 MHz/562500 uV 也成功。因此 902 MHz 的 OPP 是稳定的，剩下的失败点在运行时 MFGPLL 切换。

V106 增加了 MFG mux 换频通知器，在 MFGPLL 换频期间把 `mfg_pll_sel` 停在 `mfg_ref_sel` 上。板子仍然复位，`mfg_ref_sel` 读到的是 218400000 或 604999878 Hz，而不是 26 MHz。

V107/V108 尝试通过 DTS `assigned-clocks` 把 `mfg_ref_sel` 钉住，先是在 topckgen 上，然后在 `mfgcfg` 上。DT 检查通过，但板子仍然复位，时钟仍停在高频父时钟上。`clk-conf.c` 会跳过 provider 正是被探测节点的 assigned clocks。

V109 直接从 topckgen 的 probe 里设置父时钟。新增的 `clk_dbg` 输出暴露了真实行为：

```text
clk_dbg=mfg_ref_sel parent=univpll_d6 rate=357999878
clk_dbg=mfg_pll_sel parent=mfg_ref_sel rate=357999878
```

clk 框架为了满足 358 MHz 的频率请求，把 `mfg_ref_sel` 重新挂到 `univpll_d6`，所以停放从未落在晶振上。板子仍然复位。

V110 新增补丁 0064，把 `mfg_ref_parents[]` 限制为只有 `clk26m`。这样频率请求必须使用 `mfgpll_ck`，而停放父时钟仍保持 26 MHz。Mainline 构建 `46455252383` 与 DT Check `46455259853` 均成功。V110 启动并确认了修复：

```text
clk_dbg=mfg_ref_sel parent=clk26m rate=26000000
clk_dbg=mfg_pll_sel parent=mfgpll_ck rate=357999878
```

自动调频器完成了 16 次切换，包含 358->902 与 902->358 两个方向。五次负载探测都停在 902000000 Hz、VGPU 为 718750 uV，四个全屏客户端全部存活，job IRQ 达到 85112，且没有出现 Panfrost 超时、`DATA_INVALID_FAULT`、GPU 复位或 AP watchdog。

V111 复用 V110 的内核与 DTB，配三轮 load/idle 的 initramfs。两次恢复尝试都没有产生受控日志；expdb 记录了 watchdog 复位（`wdt_status 0x5/0x6`），但用户指出恢复入口可能并未成功进入，因此这次失败不能归因于三轮脚本或立即执行的 `kill -9`。V112 仍改为两轮，在 SIGTERM 后等待五秒，并去掉大量的 Weston/客户端日志转储。它在 902000000 Hz/718750 uV 下完成了两轮，并在每个空闲期后回到 358000000 Hz/562500 uV。job IRQ 达到 107092，没有超时、故障或复位。

V113 保持同样的内核/DTB 与温和循环，在每次负载与空闲阶段后增加紧凑的 VGPU/VSRAM/MFG0..6 快照。镜像 `b62d00ba...` 完成了两轮：负载阶段读到 902000000 Hz/718750 uV，VSRAM 在 750000 uV 下为 `enabled`，MFG0..6 为 `on`；空闲阶段读到 358000000 Hz/562500 uV，VSRAM 为 `disabled`，MFG0..6 为 `off`。job IRQ 达到 113893，无故障。V114 用三轮温和循环重复同一流程，以便与 V111 的尝试直接对比。三轮全部完成：902000000 Hz/718750 uV，VSRAM 在 750000 uV 下 enabled，MFG0..6 on，然后是 358000000 Hz/562500 uV，VSRAM disabled，MFG0..6 off。job IRQ 达到 165273，无故障。V115 运行一次 60 秒的 902 MHz 持续负载阶段；镜像 `ef1b64b6...` 完成了它：从 35.3 s 到 108.8 s 的 20 次探测全部读到 902000000 Hz/718750 uV，四个客户端全部存活，job IRQ 达到 271768，VSRAM 保持 enabled（750000 uV），MFG0..6 on，空闲阶段回到 358000000 Hz/562500 uV，VSRAM disabled，MFG0..6 off。没有发生故障、超时或复位。

V116–V120 是早期的 DRM/llvmpipe 路线，后来被 V124 的 Mesa KMSRO 工作与 V127/V129 中已验证的客户端路径取代。V116 把 Weston 从 headless 后端切到 DRM 后端，目标是 `/dev/dri/card1` 并使用 GL 渲染器，同时启用背光并记录 DRM 卡信息。内核通过 mediatek-drm 注册了 card1，但经 seatd 的 Weston 打不开它（`no drm device found`），所以故障在 seat 设备列表里，而不是硬件缺失。V117 使用 `--launcher=direct`，但这个 Weston 构建仍然选择 libseat，打不开 card1。V118 先探测 card0/card1 的权限与直接 `open()` 访问，再尝试 `--drm-device=card1`；镜像 `a9645ffe...` 后来被运行。它打开了 card1 并初始化了 EGL/GL，但选中了 llvmpipe（当时 MediaTek 卡没有 render node），随后因没有可用输入设备而失败。V119 增加 `--continue-without-input`，先测显示/KMS 路径。它点亮了 DSI-1 连接器（1080x2400@63.3）并启用了输出。四个 `weston-simple-egl` 客户端保持存活，但 `job_irq=0`，GPU 停在 358 MHz：Weston 用的是 llvmpipe，客户端没有提交 Panfrost job。V120 恢复逐客户端日志转储，确认客户端尝试了 Zink、失败，没有使用 Panfrost。`libweston-15` 没有单独的 render-device 选项；GL 渲染器使用显示端的 DRM fd。那个早期 llvmpipe 限制后来是通过 Mesa KMSRO 与显式 DMA-BUF 客户端解决的，而不是通过添加 MediaTek render node。

V121 走 Mesa KMSRO 路线，对 DRM 节点的属主/权限、Mesa DRI 驱动、EGL vendor JSON 和 Mesa 环境变量做只读探测，以确认是否存在 MediaTek KMS + Panfrost 渲染的配对。它确认 card0/renderD128 属于 panfrost，card1 属于 mediatek-drm，全部为 0600 root:root。chroot 里的 Mesa 探测无法运行，因为 Arch rootfs 没有 `/bin/sh`。V122 直接读取 `/arch/usr/lib/dri` 与 EGL vendor JSON：`mediatek_dri.so`、`panfrost_dri.so`、`libEGL_mesa.so.0` 和 `libgbm.so.1` 都在，而 `/usr/share/glvnd/egl_vendor.d` 缺失。V123 确认两个 DRI 驱动都含有 `kmsro` 字符串；rootfs 里没有 eglinfo/kmscube。V124 强制 `MESA_LOADER_DRIVER_OVERRIDE=mediatek`，Weston 报告 `GL renderer: Mali-G57 MC5 (Panfrost)`，DSI-1 1080x2400@63.3 扫描输出，job IRQ 66110，并达到 902 MHz。客户端 `weston-simple-egl` 仍记录 `DRM_IOCTL_MODE_CREATE_DUMB failed`；那仍是另一个独立的客户端限制，不阻塞已验证的 dmabuf 路径。


V125 为客户端强制 `EGL_PLATFORM=wayland`。Weston 保持在 Mali-G57 MC5 (Panfrost)，DSI-1 扫描输出保持启用，四个客户端全部存活，负载阶段读到 902000000 Hz/718750 uV，job IRQ 61902。此时客户端 DUMB 缓冲错误没有变化。V127 与 V129 后来验证了 shm 与 dmabuf 客户端路径；剩下的 `simple-egl` DUMB 路径是另一个 Mesa/客户端限制，不是显示阻塞项。

V126 确认 Arch rootfs 没有 strace/lsof，客户端日志从 `DRM_IOCTL_MODE_CREATE_DUMB failed` 开始并以它结束。这是 Mesa renderonly 在 card1 上创建扫描输出缓冲，不是 Panfrost 或内核故障。V127 用四个 `weston-simple-shm` 客户端替换 EGL 客户端：全部存活，Weston 仍在 Mali-G57 MC5 (Panfrost)，DSI-1 保持 1080x2400@63.3，job IRQ 达到 8961，且没有 DUMB 错误。因此面板/KMSRO 路径是可用的。V129 后来验证了 dmabuf 客户端路径。`simple-egl` 的 renderonly/DUMB 路径仍是另一个独立的客户端限制。用户在物理面板上目视确认了四个动画彩色窗口（两个分开、两个重叠），为 Panfrost + KMSRO + DSI-1 路径提供了直接的像素输出证据。

V128 用四个 `weston-simple-dmabuf-egl` 实例替换客户端。Weston 仍报告 Mali-G57 MC5 (Panfrost)、DSI-1 扫描输出与 job IRQ 113，但每个客户端都以 `failed to get gbm_bo_handle` 退出。Weston 做 KMSRO 所需的全局 `MESA_LOADER_DRIVER_OVERRIDE=mediatek` 被客户端继承，使它们的 render-node GBM 设备回落到 zink/kmsro 路径。这是客户端 Mesa/GBM 的选择问题，不是内核 DMA/IOMMU 或 Panfrost 故障。V129 只对客户端把该变量覆盖为 `panfrost`。在硬件上四个客户端全部存活，各自持有 `renderD128` 文件描述符，Weston 仍在 Mali-G57 MC5 (Panfrost) 与 DSI-1 扫描输出，job IRQ 升到 8543，没有 GBM/DUMB 错误、GPU 故障或 IOMMU 故障。用户目视确认了四个黑底窗口，带移动的彩色方块（两个分开、两个重叠）。这条完整的 Panfrost -> DMA-BUF -> Weston -> MediaTek KMSRO -> DSI-1 路径现在对该客户端已验证。

## 尚未验证

- `weston-simple-egl` 客户端经 KMSRO 路径的缓冲创建（与已验证的 dmabuf 客户端不同）；
- 多缓冲/多格式 DMA-BUF 压力测试、fence 与错误恢复；
- 显式的 VSRAM 耦合与 regulator 上电时序；
- 独立的帧缓冲抓取或视觉正确性；
- 系统 suspend/resume 与错误恢复。
