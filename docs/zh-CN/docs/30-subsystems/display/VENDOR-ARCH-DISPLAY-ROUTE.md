> 本文对应英文原文：[docs/30-subsystems/display/VENDOR-ARCH-DISPLAY-ROUTE.md](../../../../30-subsystems/display/VENDOR-ARCH-DISPLAY-ROUTE.md)

# 厂商 4.14 内核下 Arch Linux 的启动与显示路线

本篇记录此前可用的下游 4.14 Linux 环境是如何运行 Arch Linux ARM 并驱动 Redmi 10X 5G 面板的。它是主线移植的参考，并不表示下游的二进制或 ABI 可以原样复用。

## 启动路线

当时可用的路线并不是把 Arch 直接当作 Android `boot` 分区的替代来启动：

1. 把下游 4.14 的 `Image.gz` 与自定义 initramfs 一起打包成 recovery 大小的 Android boot 镜像。
2. 该镜像被写入 `recovery` 分区，并通过 `misc` 中的 `boot-recovery` BCB 让 LK 引导到那里。
3. 内核使用设备的厂商 DTB/DTBO，并初始化下游驱动。
4. initramfs 在 `cust` 上找到 Arch Linux ARM 根文件系统，挂载后执行 `switch_root`。
5. initramfs 清除 BCB，这样 Linux 启动失败时，下次重启会回退到 Android。

在实际使用中，这个 LK 并不接受常规的 `fastboot boot` 流程：命令返回 OKAY，但并没有把提供的镜像交接过去。Android `boot` 分区则保留作为 recovery 路径。

成功跑起来的用户空间使用的是由 `mt6873-dev/android_kernel_xiaomi_mt6875` 系列构建的下游 4.14.336 内核，而不是上游 Linux。把该内核替换成出厂原版二进制后，同样的 initramfs 路线无法完成，因为出厂内核的 tty/init 语义不同。因此，出厂原版二进制与可用的自编译 4.14 二进制不能被当作可互换的证据。

## 显示栈

下游内核提供了完整的联发科显示驱动栈：

- `CONFIG_DRM=y` 与 `CONFIG_DRM_MEDIATEK=y`；
- 来自厂商 DTB/DTBO 的 MT6873 MMSYS、mutex、SMI、IOMMU/LARB、OVL、RDMA、DSI、MIPI TX 与 PWM 设备；
- 来自设备显示 overlay 的厂商 LCM/面板数据与初始化表；
- 下游 ABI 特有的 runtime PM、时钟、电源域与 IOMMU 处理。

对 `Can186/Redmi10X-android11-kernel@058d3f7f74c5b0fb9a5442f7f42b8cc6a16fed98` 处对应的 MT6873 下游代码进行源码审阅，得到的主 DDP 组件链为：

```text
OVL0_2L -> OVL0 -> RDMA0 -> COLOR0 -> CCORR0 -> AAL0
        -> GAMMA0 -> POSTMASK0 -> DITHER0 -> DSI0 -> PWM0
```

面板时序与初始化数据通过厂商的 `disp_lcm_probe()` 路径选择，再由厂商 DDP/DSI 代码写入。这不是上游的 `simple-framebuffer`，也不是 Arch 提供的硬件驱动。

在 LARB 流量开始之前，厂商电源域代码会为 `SMI_INFRA`、`SMI_COMMON`、`SMI_GALS` 和 `SMI_IOMMU` 清除 MMSYS CG0 的第 11、17、27 位以及 CG1 的第 0 位。同一条厂商显示上电序列还会使能显示模块时钟。因此这些顶层 SMI 门控是最小显示初始化的一部分，而不是可选的调优项。

门控的偏移、位以及置位/清除/状态寄存器布局已由厂商时钟驱动和上电回调直接确认。主线侧临时的门控描述符以 `disp_sel` 作为父时钟，因为当前精简的 MT6873 时钟树没有独立的 SMI 父时钟。这会影响频率上报，仍是一个待验证的假设；它不改变已确认的门控使能位。

## Arch Linux 实际用到的部分

内核首先把面板暴露为 DRM DSI 连接器，并用 DRM fbdev 模拟加上 `FRAMEBUFFER_CONSOLE` 提供文本控制台。下游内核报告了一个 1080x2400 的 `DSI-1` 连接器和一个 4.14 的 `/dev/fb0`。

之后的 Weston 测试使用标准 DRM ioctl，并带 `--renderer=pixman`。`modetest -M mediatek -s 28:1080x2400` 成功使能了可见输出。Weston 能显示 framebuffer 和终端，但厂商主平面在 EGL/GBM 路径上拒绝了 XRGB8888，因此 GPU 渲染不可用。

直接写下游的 `/dev/fb0` 并不是可靠的扫描输出测试：该 framebuffer 上报的尺寸很不寻常（在观察到的系统里是 `1088x7200`），而实际显示的刷新由 DRM CRTC 控制。有用的功能证据是 DSI 连接器已使能、modeset 成功以及 Weston 输出可见，而不是 fbdev 内存看起来是否发生变化。

当前的 Android 出厂内核提供了一个直接的硬件交叉验证：

```text
/sys/class/drm/card0/device/driver -> mediatek-drm
card0-DSI-1 status                 -> connected
card0-DSI-1 enabled                -> enabled
fb0 mode                          -> U:1080x2400p-0
/proc/version                      -> 4.14.186-perf
```

## 与主线移植的关系

下游之所以成功，是因为掌握了整套 MT6873 平台 glue 代码和厂商 DDP 数据，而不是因为 Arch Linux 本身。主线移植必须显式复现所需的顺序：

1. DIS 电源域；
2. `SMI_INFRA`、`SMI_COMMON`、`SMI_GALS` 与 `SMI_IOMMU` 门控；
3. SMI common/LARB 配置；
4. IOMMU 与 LARB 挂接；
5. OVL/RDMA/MMSYS 资源与路由；
6. DSI host 与 MIPI PHY/面板。

主线 Stage C2b 路径目前测试的是更小的直连路线 `OVL0 -> RDMA0 -> DSI0`。这种简化只有在它的 MMSYS 路由和内存路径于 MT6873 上得到验证后才成立。它不会自动继承下游的完整 PQ 路径，也不会自动继承下游的电源/时钟序列。


在写本篇时，V69 证明了：尽管使用方请求了 SMI 时钟，它们却只被注册成 dummy 门控。补丁 0049 把这四个 ID 映射到真实的 MMSYS 门控。V70 在硬件上验证了该改动：四个门控都报告 `Y`，LARB0 保持了厂商配置，vblank 超时消失，实际面板显示出彩色的 Linux 控制台输出以及一个白色 framebuffer。随后 V71 显示了六次定时的白色/灰色 framebuffer 更新，没有出现可见的或日志记录的显示故障。接着 V72/V73 以独立 KMS 客户端的身份打开主线 DRM 节点，完成了真正的双缓冲 page flip，得到可见的红色和蓝色 framebuffer。V74 持续完成 600 次 flip，未再出现 underflow、vblank 超时或显示故障。
