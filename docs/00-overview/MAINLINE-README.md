# 主线（mainline）适配 — MT6873 family / MT6875T（MT8192 仅作参考实现）

> **当前主记录：`mainline/PROJECT-STATUS.md`。** 下方 2026-10-28 内容保留为历史调查
> 记录，其中关于构建基线、未上机状态和未完成事项的描述已经被后续实机结果取代。

> 2026-11-30 状态更新：主线基线是 Linux v6.18.59，完整构建通过公开仓库
> GitHub Actions 执行；原 WSL 工作树当前不可用。v6.18.59 已多次实机启动到
> recovery-only initramfs，UFS、USB、DRM/显示和 V89 用户态基础探针已有硬件
> 证据。V90-V96 已完成 SPMI/MT6315、MFG clock/power-domain、Panfrost probe、
> runtime resume 和 GLES 渲染循环验证（EGL/GLES 3.1，Mali-G57 MC5，
> Panfrost job IRQ 107→4907）；当前下一步是 MT6875T OPP/regulator coupling、
> 显式像素抓取和 KMS scanout。

## 为什么走这条路
厂商 4.14 内核 + recovery 引导这条路上，WiFi 被 DEVAPC 挡死（详见 handoff 账本）：connsys MCU 起来后访问 `0x11c08064` 被判 FORBIDDEN，权限表由 ATF 下发，内核侧只有 `PERM_GET`。
主线路线换掉整个内核，能把「新内核 / GPU(panfrost) / 显示 / 触控 / 电源管理」拿回来；但**内置 connsys(MT6635) 的 WiFi 主线没有驱动**，所以 WiFi 不会自动解决。

## 已知事实（来自上游检索）
- 上游 pwrap 和 SPMI 驱动明确包含 `mediatek,mt6873-pwrap` 与
  `mediatek,mt6873-spmi` 数据。共享这两个兼容项不代表 MT6873 与 MT8192 的时钟、
  pinctrl、存储或其他硬件常量可以互换。
- MediaTek 官方产品页明确标注 Kompanio 820 的型号为 MT8192
  （`https://www.mediatek.com/zh-cn/products/chromebooks/mediatek-kompanio-820`）；
  官方 Dimensity 820 发布页描述的核心/GPU 组合同为 4×Cortex-A76 +
  4×Cortex-A55 与 Mali-G57。上游 MT8192 DTSI 还直接复用 MT6873 的 PWRAP/SPMI
  兼容项。这支持把 MT8192 当作最强的同平台参考，但不能据此把全部寄存器表视为相同。
- Linux v6.12 的 Git 基线是上游 `v6.12`；当前工作树额外加入的只有一个最小
  MT6873 UART 时钟驱动补丁。v6.12 上游有完整的 MT8192 平台 DTSI 和驱动，
  但没有完整的 MT6873 SoC DTSI；MT6873 在相关上游 DTS 中只以 PWRAP/SPMI
  等局部 compatible 出现。不要把 MT8192 的完整平台支持直接称为 MT6873 支持。
- 已实测到 initramfs 的 v6.12 镜像内嵌的是原厂 MT6873 DTB，不是
  `mt6875-atom.dts`，也不是 `mt8192.dtsi` 编译出的测试 DTB。该测试 DTS 是
  MT8192 参考脚手架，不能作为“实际启动使用的设备树”或 SoC 等价证据。
- 设备在软件层同时使用 `mt6873` 和 `MT6875` 命名：原厂 DT 根节点、平台宏和
  consys 路径使用 `mt6873`，但 `ro.soc.model` 为 `MT6875`。2026-11-30
  的原厂 GPU 状态为 `segment_id=3`，对应厂商枚举的 MT6875T 和 5 个 shader
  分组；原厂 `eem` 也明确区分 MT6873 2.0 GHz、MT6875 2.2 GHz 和
  MT6875T 2.6 GHz。因此 `mt6873` 更适合视为共享平台代码命名，本机则是
  MT6875T 变体。具体市场型号对应仍可由官方机型资料补充，但不得再把
  “MT6875”仅当作无依据字符串。
- 2026-10-28 的只读 Android 属性也呈现混合命名：型号 `M2004J7AC`，
  `ro.board.platform`/`ro.hardware`/`ro.boot.hardware` 为 `mt6873`，
  `ro.soc.model` 和 `/proc/cpuinfo` 为 `MT6875`；product/board 名称为
  `atom`，而 `ro.product.device` 为 `rothko`、`ro.build.product` 为
  `missi`。不能把其中任一属性直接推广成完整 SoC 身份。
- 主线 `arch/arm64/boot/dts/mediatek/mt8192.dtsi` 已提供：timer、gic、watchdog、pwrap、spmi、spi、i2c、`uart0/1`、`mmc0/1`、`xhci`。
- 板级参考：`mt8192-asurada.dtsi`（Chromebook），`chosen { stdout-path = "serial0:115200n8" }` + `memory@40000000`。
- 官方 EDK2：`github.com/linux-mediatek/edk2-mtk`（社区那套「EDK2 替代 LK」的引导可以后续考虑；**首测不需要**，我们沿用 recovery 分区引导）。

## 里程碑
1. **主线内核运行**：v6.12 已完成一次内核初始化；v6.18.59 诊断镜像已构建，
   临时 Kbuild 工作树中的完整 `dtbs` 编译已通过，但尚未上机。
2. **串口控制台可用**：UART 驱动和真实时钟依赖就绪，`console=ttyS0` 能登录。
3. **eMMC/UFS 可读**：板级节点和供应商依赖正确，能访问目标存储并挂载文件系统。
4. **USB gadget**：ACM/RNDIS/MSC 起来，作为调试与传输通道。
5. **显示/触控**：确认目标 panel 和触摸硬件，移植并验证对应驱动。
6. **IOMMU/GPU**：逐项核对 Mediatek IOMMU 和 panfrost 的平台依赖后启用。

## 相关文件
- `mainline/mt6875-atom.dts` — 首测用最小板级 DT（2GB 窗口、uart0、earlycon）。
- `ci-repo/.github/workflows/build-mainline.yml` — 主线构建 workflow（`workflow_dispatch`，输入 linux tag，产出 `Image.gz` + `mt6875-atom.dtb`）。
- `/root/atom-kernel/linux-v6.18.59` — 当前 v6.18.59 主线开发工作树。
- `/root/atom-kernel/linux-v6.12` — 已知可启动的 v6.12 回退工作树。
- `linux-mainline/` — Linux v6.12 的 Windows 稀疏源码树，用于兼容性对照和 DT 分析。

## 当前测试流程

不要把本文旧示例中的 earlycon 命令行继续用于无物理串口的诊断。当前 v6.18.59
镜像只允许按 `local-build/v6.18.59-20261028/README.md` 记录的 recovery-only
流程，在用户明确授权后测试。`boot`、`misc`、`dtbo` 不得随诊断测试一起修改。

## 风险与未知
- mt8192 的时钟/pinctrl 驱动是否与 6873 完全一致（同族但可能有差异），UART 时钟可能拿不到。
- 当前首测 DTB 的根节点仍使用 `mediatek,mt8192` 和 `MT6875` 模型名；已确认原厂
  根节点为 `mediatek,MT6873`，在把该 DTB 当 MT6873 定义使用前必须核对并修正，
  不能仅凭编译通过认定兼容。
- `dtbs_check` 已实际运行，但没有通过：板级 compatible 尚未进入上游
  `mediatek.yaml`，probe DTB 中最小 UART 节点缺少 binding 要求的 `clocks`，
  include 的 MT8192 audio 节点还会触发继承的上游 schema 错误。已修正两个 DTB
  中非法的 `stdout-path = "serial0:921600n1"` 为 `921600n8`。
- PWRAP 的 `-EINVAL` 已有直接源码依据：原厂 DT 的 `10026000.pwrap` 子节点是
  `compatible = "mediatek,mt6359-pmic"`，而 v6.18 的 PWRAP slave 表和 MT6397
  MFD 表都只接受 `compatible = "mediatek,mt6359"`。离线方案已选择在 DT 注入
  阶段归一化，而不是给两个上游匹配表增加非绑定 alias。`inject_dt.py` 的
  `pmic`/`uart-pmic` 阶段同时把 PWRAP 时钟缩到主线 MT8192 同构的两项 PMIC
  AP/TMR 门控；原厂 `mt6873.c` 已确认这两项分别位于 INFRACFG_AO
  `0x80/0x84/0x90` 的 bit 0 和 bit 1、父时钟为 `f26m_sel`。
- 最小 MT6873 CCF 驱动已增加 `clk26m -> f26m_sel` 固定时钟和 PMIC TMR/AP
  门控。ULPOSC 频率及其校准方式尚未从 MT6873 资料完整确定，因此本阶段不在
  Linux 内猜测或重写该链路，保留预引导器状态。
- `inject_dt.py` 原先把错误的大端常量 `0x1eabb7d7` 写入，生成文件 magic
  `1eabb7d7`。原厂 dtbo 和既有成功镜像使用大端字段，正确 magic word 为
  `0xd7b7ab1e`、文件字节为 `d7 b7 ab 1e`。现已修正，并在
  `check_bootimg.py` 中加入 dt_table 总长、entry、page 和 FDT payload 断言。
  独立工具 `tools/mkdtbtable.py` 的输出已确认与注入器字节级一致。
  `uart-pmic` 注入后的 DTB 为 166,655 字节，dt_table 为 166,719 字节，
  FDT 可重编译、`__symbols__` 保留，完整 boot.img 结构检查通过。
- 新的 recovery-only 诊断镜像已生成但尚未刷写或启动。其 probe 行为、PWRAP
  初始化结果以及 PMIC MFD 是否继续因 pinctrl/IRQ 依赖 deferred probe 均未验证。
- `build-mainline.yml` 已增加 `inject_stage` 手动输入，可选 `uart`、`pmic`、
  `uart-pmic`、`storage`、`both` 或 `none`；默认仍是 `uart`。工作流尚未在
  GitHub Actions 实跑。
- MT6873 原厂 pinctrl 数据与主线 MT8192 都包含 228 个 pin 条目，数据头只有
  36 行差异；主要差异是最多 6 个 pin 的驱动组以及 GPIO220-227 的 function 0。
  但驱动源码有 383 行接口/寄存器描述差异，原厂 DT 还使用 `reg_bases` 和
  4-cell interrupt specifier，而当前主线 binding 使用 `reg`、`reg-names` 和
  2-cell specifier。因此下一阶段可以移植数据，不能把 compatible 直接别名或把
  MT8192 驱动原样套到原厂 pio 节点。
- 我们的 UART 在预引导阶段已被 mux（厂商内核能用），但主线 pinctrl 若接管可能冲突。
- DDR 大小/地址窗口需要用厂商 DT 的真实值替换（现在是保守 2GB）。
- mainline 内核不带 MTK 的 DEVAPC/connsys，所以不会有黑屏风险；但也意味着 WiFi 不可用。
