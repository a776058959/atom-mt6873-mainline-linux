[中文](INDEX.md) | [English](../../README.md)

# 中文文档索引

英文原文共 **59 篇**。其中**核心结论已全文翻译**（见下方「已译」标记），
其余是逐版过程日志与原始抓取记录 —— 逐字翻译既无价值也容易失真，这里给中文导读。

**译文与英文原文冲突时，以英文原文为准。**

## 目录

- [从哪读起](#从哪读起)
- [已全文翻译](#已全文翻译)
- [00-overview 总览](#00-overview-总览)
- [10-hardware 硬件](#10-hardware-硬件)
- [20-pitfalls 踩坑](#20-pitfalls-踩坑)
- [30-subsystems 子系统](#30-subsystems-子系统)
- [40-references 参考](#40-references-参考)
- [50-analysis 分析](#50-analysis-分析)
- [ci 工具链](#ci-工具链)

## 从哪读起

| 顺序 | 读什么 | 为什么 |
|---|---|---|
| 1 | [BASELINE 基线](docs/00-overview/BASELINE.md) | 60 秒搞清这仓库是什么、到哪一步、三件做不到的事 |
| 2 | [PITFALLS 踩坑总表](../20-pitfalls/PITFALLS.md) | 24 条红线，全是真金白银换来的 |
| 3 | [DVFS 26MHz](docs/20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md) | CPU 频率这条线为什么到头了 |
| 4 | [U-Boot 载荷](docs/20-pitfalls/UBOOT-AS-LK-PAYLOAD.md) | 为什么 U-Boot 给不了串口 |
| 5 | [打包工具链](ci/README.md) | 怎么构建、怎么刷、boot header 参数 |

## 已全文翻译

<!-- memory:已翻译 21 篇 -->

> 共 **21 篇**全文翻译，覆盖全部英文正文文档。
> `PITFALLS.md`（24 条红线）原文即中文，见 [../20-pitfalls/PITFALLS.md](../20-pitfalls/PITFALLS.md)。

| 中文版 | 英文原文 | 内容 |
|---|---|---|
| [README.md](ci/README.md) | [原文](../../ci/README.md) | 仅 recovery 打包链路、boot header v2 参数、刷机规矩 |
| [BASELINE.md](docs/00-overview/BASELINE.md) | [原文](../00-overview/BASELINE.md) | 基线、已验证能力、三条硬限制 |
| [PATCHES.md](docs/00-overview/PATCHES.md) | [原文](../00-overview/PATCHES.md) | 97 个补丁的分组清单 |
| [PRETEST-2026-11-20.md](docs/00-overview/PRETEST-2026-11-20.md) | [原文](../00-overview/PRETEST-2026-11-20.md) | 正式移植前的预测试，bootimg 参数来源 |
| [STATUS.md](docs/00-overview/STATUS.md) | [原文](../00-overview/STATUS.md) | 分阶段（Stage A/B/C0/C1/C2/C2B）验证记录 |
| [VALIDATION-HISTORY.md](docs/00-overview/VALIDATION-HISTORY.md) | [原文](../00-overview/VALIDATION-HISTORY.md) | 每条结论对应的 CI run 与产物 SHA256 |
| [PROJECT-STATUS-2026-11-26.md](docs/00-overview/history/PROJECT-STATUS-2026-11-26.md) | [原文](../00-overview/history/PROJECT-STATUS-2026-11-26.md) | 11-26 状态快照（序列号已脱敏） |
| [DVFS-26MHZ-SECURE-WORLD.md](docs/20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md) | [原文](../20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md) | 八条 AP 侧路径全失败及其根因 |
| [UBOOT-AS-LK-PAYLOAD.md](docs/20-pitfalls/UBOOT-AS-LK-PAYLOAD.md) | [原文](../20-pitfalls/UBOOT-AS-LK-PAYLOAD.md) | OF_SEPARATE、缺 clocks、厂商 PHY/IPPC |
| [INIT-CRLF.md](docs/20-pitfalls/INIT-CRLF.md) | [原文](../20-pitfalls/INIT-CRLF.md) | init 带 CR → 127 → panic |
| [PATCH-HUNK.md](docs/20-pitfalls/PATCH-HUNK.md) | [原文](../20-pitfalls/PATCH-HUNK.md) | hunk 头不可手改 |
| [STAGE-B.md](docs/30-subsystems/display/STAGE-B.md) | [原文](../30-subsystems/display/STAGE-B.md) | 面板 probe 绑定成功 |
| [STAGE-C0.md](docs/30-subsystems/display/STAGE-C0.md) | [原文](../30-subsystems/display/STAGE-C0.md) | SMI 节点调整后编译与 dtb 检查通过 |
| [STAGE-C1.md](docs/30-subsystems/display/STAGE-C1.md) | [原文](../30-subsystems/display/STAGE-C1.md) | DSI/PHY 时钟与电源域点亮 |
| [STAGE-C2.md](docs/30-subsystems/display/STAGE-C2.md) | [原文](../30-subsystems/display/STAGE-C2.md) | 首次出画面 |
| [STAGE-C2B.md](docs/30-subsystems/display/STAGE-C2B.md) | [原文](../30-subsystems/display/STAGE-C2B.md) | C2B 阶段完整排查记录 |
| [VENDOR-ARCH-DISPLAY-ROUTE.md](docs/30-subsystems/display/VENDOR-ARCH-DISPLAY-ROUTE.md) | [原文](../30-subsystems/display/VENDOR-ARCH-DISPLAY-ROUTE.md) | 厂商显示通路架构（mtkfb→DRM 对应） |
| [I2C0.md](docs/30-subsystems/i2c/I2C0.md) | [原文](../30-subsystems/i2c/I2C0.md) | I²C0 控制器点亮 |
| [GPU-PREREQUISITES.md](docs/30-subsystems/iommu-gpu/GPU-PREREQUISITES.md) | [原文](../30-subsystems/iommu-gpu/GPU-PREREQUISITES.md) | Panfrost 跑起来的前置条件清单 |
| [SYSTEMD-ROOTFS.md](docs/30-subsystems/userspace/SYSTEMD-ROOTFS.md) | [原文](../30-subsystems/userspace/SYSTEMD-ROOTFS.md) | systemd rootfs 方案 |
| [SOURCE-NOTES.md](docs/40-references/vendor-dts/xiaomi-redmi10x-058d3f7/SOURCE-NOTES.md) | [原文](../40-references/vendor-dts/xiaomi-redmi10x-058d3f7/SOURCE-NOTES.md) | 厂商源码摘录的来源与校验说明 |

## 00-overview 总览

| 文档 | 语言 | 一句话 |
|---|---|---|
| [PROJECT-STATUS.md](../../docs/00-overview/PROJECT-STATUS.md) | 中英混排 | 最长的一份状态总账，逐版记录到 v233 左右；要查"当时到底怎么做的"来这里 |
| [STATUS.md](../../docs/00-overview/STATUS.md) | 英文 | 分阶段（Stage A/B/C0/C1/C2/C2B）的验证记录，偏形式化 |
| [VALIDATION-HISTORY.md](../../docs/00-overview/VALIDATION-HISTORY.md) | 英文 | 每条结论对应的 CI run 号与产物 SHA256，可回溯 |
| [PROJECT-RULES.md](../../docs/00-overview/PROJECT-RULES.md) | 中文 | 项目硬规则：只动 recovery+misc、补丁纯 LF、告警即失败等 |
| [PATCHES.md](../../docs/00-overview/PATCHES.md) | 英文 | 97 个补丁的分组说明 |
| [PRETEST-2026-11-20.md](../../docs/00-overview/PRETEST-2026-11-20.md) | 英文 | 正式移植前的预测试记录（bootimg 参数来源）|
| [HANDOFF.md](../../docs/00-overview/HANDOFF.md) | 中文 | 早期交接说明 |
| [MAINLINE-README.md](../../docs/00-overview/MAINLINE-README.md) | 中文 | mainline 目录原始 README |
| [NEXT-SESSION.md](../../docs/00-overview/NEXT-SESSION.md) | 中文 | 历史"下次接着做"清单，多数已完成 |
| [WORKSPACE.md](../../docs/00-overview/WORKSPACE.md) | 中文 | 工作区布局说明 |
| [history/PROJECT-STATUS-2026-11-26.md](../../docs/00-overview/history/PROJECT-STATUS-2026-11-26.md) | 英文 | 11-26 的状态快照（设备序列号已脱敏）|

## 10-hardware 硬件

| 文档 | 语言 | 一句话 |
|---|---|---|
| [SOC-COMPAT.md](../../docs/10-hardware/SOC-COMPAT.md) | 中文 | MT6875 与 MT8192 的同源性验证结论 —— 说明为什么能借 mt8192 的驱动 |
| [COMPAT-MATRIX-2026-11-19.md](../../docs/10-hardware/COMPAT-MATRIX-2026-11-19.md) | 中英混排 | 逐模块的兼容性矩阵，判断"这个驱动能不能直接套" |

## 20-pitfalls 踩坑

| 文档 | 语言 | 一句话 |
|---|---|---|
| [PITFALLS.md](../../docs/20-pitfalls/PITFALLS.md) | **中文** | 24 条红线，按「症状→根因→正确做法」写，可直接当检查清单 |
| [DVFS-26MHZ-SECURE-WORLD.md](docs/20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md) | **已译** | CPU 卡 26MHz 的完整根因与八次失败 |
| [UBOOT-AS-LK-PAYLOAD.md](docs/20-pitfalls/UBOOT-AS-LK-PAYLOAD.md) | **已译** | U-Boot 作 LK 载荷能跑但没串口 |
| [INIT-CRLF.md](docs/20-pitfalls/INIT-CRLF.md) | **已译** | 一个 CR 导致 exit 127 panic |
| [PATCH-HUNK.md](docs/20-pitfalls/PATCH-HUNK.md) | **已译** | 新文件补丁的 hunk 计数必须重算 |

## 30-subsystems 子系统

**display 显示**（最成熟的一块）

| 文档 | 一句话 |
|---|---|
| [STAGE-B.md](../../docs/30-subsystems/display/STAGE-B.md) | 面板 probe 绑定成功（s6e8fc01 + GPIO29/42 + VIBR 轨）|
| [STAGE-C0.md](../../docs/30-subsystems/display/STAGE-C0.md) | SMI common/LARB 节点调整后编译与 dtb 检查通过 |
| [STAGE-C1.md](../../docs/30-subsystems/display/STAGE-C1.md) | DSI/PHY 时钟与电源域点亮 |
| [STAGE-C2.md](../../docs/30-subsystems/display/STAGE-C2.md) | 首次出画面 |
| [STAGE-C2B.md](../../docs/30-subsystems/display/STAGE-C2B.md) | 最长的一篇（27K），C2B 阶段完整排查记录 |
| [V191-PANEL-POWER-AUDIT.md](../../docs/30-subsystems/display/V191-PANEL-POWER-AUDIT.md) | 面板上下电时序审计 |
| [V194-NO-LK-PANEL-AUDIT.md](../../docs/30-subsystems/display/V194-NO-LK-PANEL-AUDIT.md) | 无 LK 介入时面板能否自初始化 |
| [VENDOR-ARCH-DISPLAY-ROUTE.md](../../docs/30-subsystems/display/VENDOR-ARCH-DISPLAY-ROUTE.md) | 厂商侧的显示通路架构（mtkfb → DRM 的对应关系）|

**iommu-gpu**

| 文档 | 一句话 |
|---|---|
| [GPU-PREREQUISITES.md](../../docs/30-subsystems/iommu-gpu/GPU-PREREQUISITES.md) | Panfrost 跑起来需要的前置条件清单（18K）|
| [GPU-OPP-PLAN-2026-11-30.md](../../docs/30-subsystems/iommu-gpu/GPU-OPP-PLAN-2026-11-30.md) | GPU OPP 表方案 |
| [IOMMU-DMA-PLAN-2026-12-01.md](../../docs/30-subsystems/iommu-gpu/IOMMU-DMA-PLAN-2026-12-01.md) | IOMMU/DMA 压力测试方案与零 fault 结果 |

**power 电源**

| 文档 | 一句话 |
|---|---|
| [V195-CHARGER-PD-BATTERY-AUDIT.md](../../docs/30-subsystems/power/V195-CHARGER-PD-BATTERY-AUDIT.md) | PD 充电与电池路径审计 |
| [V195-CHARGER-PD-BATTERY-RESULT.md](../../docs/30-subsystems/power/V195-CHARGER-PD-BATTERY-RESULT.md) | 上条的结果 |
| [V196-CHARGER-POLICY.md](../../docs/30-subsystems/power/V196-CHARGER-POLICY.md) / [...-RESULT](../../docs/30-subsystems/power/V196-CHARGER-POLICY-RESULT.md) | 充电策略与结果 |
| [V196B-CHARGER-POLICY-RESULT.md](../../docs/30-subsystems/power/V196B-CHARGER-POLICY-RESULT.md) | 策略修订后再测 |
| [V197-MIVR-AICR-RESULT.md](../../docs/30-subsystems/power/V197-MIVR-AICR-RESULT.md) | MIVR/AICR 寄存器调整结果 |
| [V198-BATTERY-IIO-PLAN.md](../../docs/30-subsystems/power/V198-BATTERY-IIO-PLAN.md) / [...-RESULT](../../docs/30-subsystems/power/V198-BATTERY-IIO-RESULT.md) | 电池接入 IIO 的方案与结果 |
| [V199-BATTERY-ADC.md](../../docs/30-subsystems/power/V199-BATTERY-ADC.md) | 电池 ADC 通道 |
| [V200-BATTERY-UNITS.md](../../docs/30-subsystems/power/V200-BATTERY-UNITS.md) | 电量/电压单位换算修正 |

**touch 触摸**

| 文档 | 一句话 |
|---|---|
| [V201-V203-TOUCH-BUS.md](../../docs/30-subsystems/touch/V201-V203-TOUCH-BUS.md) | I²C 总线与中断通路打通 |
| [V204-TOUCH-DRIVER.md](../../docs/30-subsystems/touch/V204-TOUCH-DRIVER.md) | FT3518 驱动接入 |
| [V210-V211-TOUCH-RESUME.md](../../docs/30-subsystems/touch/V210-V211-TOUCH-RESUME.md) | 休眠唤醒后触摸失效的修复 |

**其它**

| 文档 | 一句话 |
|---|---|
| [buttons/V213-BUTTONS-AUDIT.md](../../docs/30-subsystems/buttons/V213-BUTTONS-AUDIT.md) | 两组按键（keypad + pmic-keys）审计 |
| [i2c/I2C0.md](../../docs/30-subsystems/i2c/I2C0.md) | I²C0 控制器点亮（触摸与偏置都挂在这条总线）|
| [uart/UART-CLOCK-PROVIDER-FINDINGS.md](../../docs/30-subsystems/uart/UART-CLOCK-PROVIDER-FINDINGS.md) | 串口时钟 provider 的排查结论 |
| [ufs/UFS-CLOCK-BRINGUP-2026-11-19.md](../../docs/30-subsystems/ufs/UFS-CLOCK-BRINGUP-2026-11-19.md) | UFS 时钟打通 |
| [ufs/UFS-HOST-PHY-GAP-ANALYSIS-2026-11-20.md](../../docs/30-subsystems/ufs/UFS-HOST-PHY-GAP-ANALYSIS-2026-11-20.md) | UFS host/PHY 还差什么（rootfs 落地的关键）|
| [userspace/SYSTEMD-ROOTFS.md](../../docs/30-subsystems/userspace/SYSTEMD-ROOTFS.md) | systemd rootfs 方案 |
| [userspace/V205-V207-WESTON-SEAT.md](../../docs/30-subsystems/userspace/V205-V207-WESTON-SEAT.md) | Weston seat 配置 |
| [userspace/V208-V209-WESTON-TOUCH-CLIENT.md](../../docs/30-subsystems/userspace/V208-V209-WESTON-TOUCH-CLIENT.md) | Weston 触摸客户端 |
| [userspace/ARCH-ROOTFS-INPUT-SURVEY-2026-11-29.md](../../docs/30-subsystems/userspace/ARCH-ROOTFS-INPUT-SURVEY-2026-11-29.md) | Arch rootfs 输入设备调研 |

## 40-references 参考

| 文档 | 一句话 |
|---|---|
| [SOURCE-NOTES.md](../../docs/40-references/vendor-dts/xiaomi-redmi10x-058d3f7/SOURCE-NOTES.md) | 厂商源码摘录的来源与 SHA256SUMS 说明 |

> 同目录下的 `.dts`/`.dtsi`/`.h`/`.c` 是代码，不翻译。
> 含厂商 `atom.dts`、`mt6873.dts`、`atom_user_defconfig`、SMI/IOMMU 驱动头文件，以及 mt8192 对比基线。

## 50-analysis 分析

| 文档 | 语言 | 一句话 |
|---|---|---|
| [CONNSYS-WIFI-BT.md](../../docs/50-analysis/CONNSYS-WIFI-BT.md) | 中英混排 | WiFi/BT 连接子系统的深度分析（36K）；结论是被 DEVAPC 拦住 |
| [POWER-USB.md](../../docs/50-analysis/POWER-USB.md) | 中英混排 | 电源/USB 路径分析（43K），含充电与关机各类场景 |
| [FINDINGS-2026-10-21.md](../../docs/50-analysis/FINDINGS-2026-10-21.md) | 中英混排 | 最早一轮的发现汇总 |
| [FEATURE-BACKLOG.md](../../docs/50-analysis/FEATURE-BACKLOG.md) | 中文 | 功能清单与优先级 |
| [NEW-KERNEL-FEASIBILITY.md](../../docs/50-analysis/NEW-KERNEL-FEASIBILITY.md) | 中文 | 换新内核的可行性评估 |

## ci 工具链

| 文档 | 语言 | 一句话 |
|---|---|---|
| [ci/README.md](ci/README.md) | **已译** | 打包链路 + boot header v2 参数 + 刷机规矩 |

> 代码与二进制（`ci/pack/p2/*.py`、`ci/pack/tools/*.py`、`vendor-base.dtb`）不翻译。
