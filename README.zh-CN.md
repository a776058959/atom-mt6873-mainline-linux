[中文](README.zh-CN.md) | [English](README.md)

# 红米 10X 5G（atom / MT6873）主线 Linux 点亮记录

在小米红米 10X 5G 上运行 **主线 Linux** 的移植笔记、设备树、内核补丁与 CI。

| | |
|---|---|
| 设备 | 红米 10X 5G，代号 **atom**，型号 `M2004J7AC` |
| SoC | 联发科天玑 820 —— 平台代码 **MT6873**，软件标识 **MT6875** |
| 基线 | Linux stable **v6.18.59**（已冻结，见 `docs/00-overview/BASELINE.md`）|
| 运行方式 | 只占 recovery 分区 —— `boot`、`lk`、`lk2` 保持原厂 |

这是硬件移植，不是 Android 内核移植。Android 在这里只作为**只读的行为参考**和刷机／取日志的主机。

> 中文文档若与英文原文有出入，以英文原文为准。历史过程日志（约 500 KB）未逐字翻译，
> 只做了中文导读，见 [`docs/zh-CN/INDEX.md`](docs/zh-CN/INDEX.md)。

## 已经能工作的部分

显示（Panfrost → DMA-BUF → Weston → KMSRO → DSI-1，1080×2400）· s2idle 20/20 次循环 ·
面板 unprepare/prepare 3/3 · FT3518 触摸走 I²C · 两组按键 · 电池走 IIO ·
USB CDC-ACM 虚拟串口 + xHCI 主机 · UFS 只读 · IOMMU/DMA 压力测试零 fault。

## 三件做不到的事 —— 动手前必读

1. **CPU 被锁在 26 MHz。** 核心时钟由安全世界掌握；AP 侧试过八种办法，全都在真机上失败。
   → [`docs/zh-CN/docs/20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md`](docs/zh-CN/docs/20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md) ✅ 中文
2. **这颗 SoC 上 U-Boot 给不了 USB 串口控制台**，把它插在 LK 之后也不能改善 CPU 频率。
   → [`docs/zh-CN/docs/20-pitfalls/UBOOT-AS-LK-PAYLOAD.md`](docs/zh-CN/docs/20-pitfalls/UBOOT-AS-LK-PAYLOAD.md) ✅ 中文
3. **WiFi 被 DEVAPC 拦住**，在 AP 侧无解 —— 不是驱动没写对。

## 目录结构

```
mainline/          设备树 + 97 个内核补丁 + 配置   （CI 的输入，不要挪）
uboot/             U-Boot 作为 LK 载荷的 overlay（实验代码，结论见 docs/）
tools/             设备上的探针：i2cprobe、drmflip、GPU 探针、键盘 …
ci/                recovery 镜像打包工具链 + boot header 参数
docs/00-overview/  状态、规则、交接、基线
docs/10-hardware/  地址映射、SoC 对比、原厂基线
docs/20-pitfalls/  踩过的坑（从这里开始读）
docs/30-subsystems/ 显示、USB、触摸、UFS、IOMMU/GPU、电源、连接子系统 …
docs/40-references/ 厂商 DTS、厂商 defconfig、mt8192 对比基线
docs/50-analysis/  电源/USB、连接子系统、可行性研究
docs/zh-CN/        本目录 —— 中文版
```

`mainline/`、`uboot/`、`tools/`、`.github/` 这几个路径是 CI 依赖的，不能改；文档归类只在 `docs/` 下做。

## 从哪里开始读

| 想知道什么 | 读哪篇 |
|---|---|
| 这个移植到什么程度了 | [docs/00-overview/STATUS.md](docs/00-overview/STATUS.md)（英文，阶段验证记录）|
| 别再踩我们踩过的坑 | [`docs/20-pitfalls/PITFALLS.md`](docs/20-pitfalls/PITFALLS.md) |
| 怎么构建和刷入测试镜像 | [`docs/zh-CN/ci/README.md`](docs/zh-CN/ci/README.md) |
| 看懂设备树 | `mainline/mt6873-atom-usb.dts` |
| 看补丁序列 | [`docs/00-overview/PATCHES.md`](docs/00-overview/PATCHES.md) |
| 移植更新的内核 | [`docs/00-overview/BASELINE.md`](docs/00-overview/BASELINE.md) |

## 这块板子的铁律

- **只写 `recovery` 和 `misc`。** 写自制 `boot` 会把设备变砖：无限重启，adb 和 fastboot 都进不去。
- 刷完必须**回读分区比对** —— 一次截断的写入在屏幕上看起来和内核卡死完全一样。
- 测试期间不要从 shell 里重启。
- CI 把任何编译告警都当失败。
- 补丁必须是纯 LF、由 `git diff` 生成、并且过 `git apply --check --whitespace=error`。
  绝对不要手改 hunk 头（见 [`docs/20-pitfalls/PATCH-HUNK.md`](docs/20-pitfalls/PATCH-HUNK.md)）。

## 参考的上游工作

MT6873 没有上游设备树。本移植站在 `mt8192`/`mt8183` 的支持之上（时钟、pinctrl、MMSYS、IOMMU、Panfrost），
另外把联发科厂商 4.14 树只作为**行为参考**。

## 许可

内核补丁与被修改的文件一致，为 GPL-2.0-only；仓库其余部分除另行说明外为 GPL-2.0-or-later。见 `LICENSE`。
