> 本文对应英文原文：[docs/00-overview/BASELINE.md](../../../00-overview/BASELINE.md)

# 本仓库的基线与范围

## 这个仓库是什么

面向小米红米 10X 5G 的主线 Linux 点亮工作 —— 代号 **atom**，
型号 `M2004J7AC`，SoC 商品名联发科天玑 820，平台代码 **MT6873**，
软件标识 **MT6875**（GPU 部分为 MT6875T）。

这是硬件移植，不是 Android 内核移植。Android 只作为只读的行为参考和刷机／取日志的主机。

## 冻结的基线

| 项 | 值 |
|---|---|
| 内核 | Linux stable **v6.18.59** |
| 分支 | `ci/iommu-dma-v130`（历史分支）|
| 设备树 | `mainline/mt6873-atom-usb.dts`（+ `mt6873-atom-usb.dtb`）|
| 补丁 | `mainline/patches/00xx-*.patch` —— 97 个，按文件名顺序应用 |
| 引导链 | preloader → LK → *（payload 放在 recovery 槽）* |
| 刷机 | 只动 recovery + misc；`boot`、`lk`、`lk2` 保持原厂 |

本仓库是 **6.18 的记录**，作为参考保留：补丁序列、设备树、CI 和现场笔记描述的是
一个在真机上验证过的状态，不会再往上 rebase。

## 真机上已验证可用

- 显示：Panfrost → DMA-BUF → Weston → MediaTek KMSRO → DSI-1，1080×2400
- s2idle 20/20 次循环；真实面板 `unprepare`/`prepare` 3/3，`power_retained=0`
- 触摸：FT3518 走 I²C，evdev MT-B，跟手
- 按键：`mt6779-keypad`（input0）+ `mtk-pmic-keys`（input1）
- 电池：IIO，4.44 V / 0.29 A / 37.3 °C
- USB：CDC-ACM 虚拟串口（`VID_1D6B&PID_0104`）与 xHCI 主机（挂 U 盘）
- UFS：只读块设备访问
- IOMMU/DMA 压力测试：零 fault

## 已知硬限制 —— 不要再重复讨论

1. **CPU 被锁在 26 MHz。** 核心时钟在安全世界决定；AP 侧八种办法全部失败。
   见 `docs/20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md`。
2. **这颗 SoC 上 U-Boot 提供不了 USB 控制台**，插在 LK 之后对 CPU 频率也没有帮助。
   见 `docs/20-pitfalls/UBOOT-AS-LK-PAYLOAD.md`。
3. **WiFi 被 DEVAPC 在 AP 侧拦住**，不是驱动问题。

## 下一版基线

下一个移植目标是更新的内核版本。开始时要带过去两件事：

- 97 个补丁必须**在新上游基底上重新打**，绝不整文件复制
  （见 `docs/00-overview/PROJECT-RULES.md`）；
- 新仓库的 `mainline/patches/` 从空开始，只增补真机验证过的补丁。

设备树部分是最容易迁移的：`mt6873-atom-usb.dts` 加上 `docs/40-references/`
（厂商 DTS、厂商 defconfig、mt8192 对比基线）就是新基底需要的输入。
