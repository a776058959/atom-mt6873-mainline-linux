# MT6873 / MT8192 主线兼容矩阵

> 日期：2026-11-19
>
> 状态：只读源码核对。未修改内核、DTS、Kconfig、构建配置，未刷机。
>
> 上游基准：Linux stable `v6.18.59`，annotated tag
> `16d7cd88b5357b25076bceaa37f011b79f4939d0`，peeled commit
> `1253a6aa5d104312bf0992afacc15220ae35bdf9`。
>
> 原厂基准：`kernelsrc` 工作树当前 HEAD
> `48e944ab1cd8da3b81ebf8ff2dbd7cbbdb250f05` 中的 MT6873 Git 对象。

## 结论

MT8192 是当前最强的上游同平台参考，但不是 MT6873 的直接替代。可以直接复用或
只需规范化设备树的部分集中在 UART、PWRAP/SPMI 和部分通用控制器；时钟、pinctrl、
power domain、UFS、GCE、显示、IOMMU/SMI、GPU 和 USB PHY 仍需要逐项处理。

本机主存储已由原厂启动日志直接确认是 UFS，不是 MSDC。原厂日志记录了
`ufshcd bootdevice`、HS-Gear 3 和双 lane 工作状态。因此 UFS 是存储 bring-up 的
核心路线，现有 `ci-repo/tools/inject_dt.py` 的 `storage` 阶段只处理
`msdc@11f60000`，不能代表主存储移植完成。

## 状态定义

| 状态 | 含义 |
|---|---|
| 已验证 | 有 atom 实机启动或 probe 直接证据 |
| 直接复用 | 上游 compatible 和驱动路径可以直接匹配，仍可能需要普通时钟依赖 |
| DT 规范化 | 上游驱动已有对应平台数据，但原厂 compatible、属性或供应商节点需要转换 |
| 移植数据 | 驱动框架可复用，但必须增加 MT6873 的 ID、寄存器、电源域、时钟或 ABI 数据 |
| 新集成 | 上游缺少完整 MT6873 集成，涉及驱动绑定、PHY、GCE/IOMMU 等多个依赖 |
| 后置 | 不是启动必需项，或当前硬件是否使用尚未确认 |

## 子系统矩阵

| 子系统 | MT8192 上游 | 原厂 MT6873 | 驱动匹配现状 | 状态 | 主要缺口 |
|---|---|---|---|---|---|
| UART0/1 | `mt8192-uart` fallback `mt6577-uart` | `mt6577-uart` | `8250_mtk.c` 直接匹配 | 已验证 | provider、probe 和 `ttyS0` 注册已验证；物理收发、最终 pinmux 未验证 |
| UART DMA | `mt6577-uart-dma` APDMA | `mt6577-uart-dma` | `mtk-uart-apdma.c` 直接匹配 | 直接复用，未验证 | 控制台禁止 DMA；未证明 UART DMA 数据路径 |
| PWRAP | `mt6873-pwrap` | `mediatek,pmic` | `mtk-pmic-wrap.c` 有 MT6873 数据 | DT 规范化 | compatible、PMIC 子节点、PWRAP 时钟集合；现有候选未上机 |
| SPMI/PMIF | `mt6873-spmi` | `mediatek,pmif` | `spmi-mtk-pmif.c` 有 MT6873 数据 | DT 规范化 | compatible、寄存器区块和时钟数量/名称转换 |
| 核心时钟 | `mt8192-{topckgen,infracfg,pericfg,apmixedsys}` | 通用 `topckgen`、`infracfg_ao`、`pericfg`、`apmixed` | `clk-mt8192*` 不匹配 MT6873 | 移植数据 | UART 已有上机基线；UFS clock 补丁已完成补丁级静态验证，尚待编译；完整 pinctrl/display 等时钟和 reset 数据未移植 |
| Pinctrl/GPIO/EINT | `mt8192-pinctrl` | `mt6873-pinctrl` | `pinctrl-mt8192.c` 只匹配 MT8192 | 移植数据 | 228 pin 数据接近，但驱动接口和 DT ABI 不同：`reg_bases`/4-cell IRQ 对 `reg`/2-cell IRQ |
| Power domain | `mt8192-scpsys`、`mt8192-power-controller` | 通用 `scpsys` | `mtk-pm-domains.c` 只匹配 MT8192 | 移植数据 | MT6873 domain ID、寄存器、时钟和父子关系 |
| UFS host | `mt8192/mt8195/mt8183-ufshci` 绑定 | `mediatek,ufshci` | v6.18 `ufs-mediatek.c` 仅匹配 `mt8183-ufshci`、`mt8195-ufshci` | 新集成 | MT6873 compatible、IRQ、多时钟、regulator、reset、ATF/SMC 和平台 quirk |
| UFS M-PHY | `mt8195-ufsphy` fallback `mt8183-ufsphy` | `mediatek,ufs_mphy` | `phy-mtk-ufs.c` 只匹配 `mt8183-ufsphy` | 新集成 | root-compatible、`unipro`/`mp` 时钟、host `phys` 引用和上电顺序 |
| MSDC/MMC | `mt8192-mmc` fallback `mt8183-mmc` | `mediatek,msdc` | `mtk-sd.c` 只匹配 SoC/MT8183 compatible | DT 规范化 | 可用于 SD/次要存储调查，但不是已确认的启动盘 |
| GCE | `mt8192-gce`，`#mbox-cells = <2>` | `mt6873-gce`，`#mbox-cells = <3>` | `mtk-cmdq-mailbox.c` 无 MT6873 项 | 移植数据 | mailbox ABI、线程/事件/子系统和 MT6873 平台数据 |
| USB XHCI host | `mt8192-xhci` fallback `mtk-xhci` | `mt67xx-xhci` | `xhci-mtk.c` 匹配通用 `mtk-xhci` | DT 规范化并验证 | 必须补齐兼容属性、PHY、时钟和电源依赖 |
| USB gadget/MTU3 | 通用 `mediatek,mtu3` | `mt6873-mtu3` | `mtu3_plat.c` 只匹配 `mt8173-mtu3`、`mtu3` | DT 规范化并验证 | dr_mode、extcon、时钟和 PHY；USB gadget 可作为后续日志通道 |
| USB PHY | `mt8192-tphy` fallback `generic-tphy-v2` | `mt6873-phy` | `phy-mtk-tphy.c` 无 MT6873 项 | 移植数据 | PHY 子节点、时钟、调校值、power domain 和 controller 绑定 |
| Display/DRM | MT8192 mmsys/DSI/OVL/RDMA 等完整链 | `mt6873-mmsys`、`mt6873-dsi`、`mt6873-disp-*` | `drm/mediatek` 无 MT6873 项 | 新集成 | mmsys 路由、所有显示块 compatible、GCE、IOMMU/SMI、时钟、电源域和 panel |
| IOMMU/SMI | `mt8192-m4u`、`mt8192-smi-*` | `mt-pseudo_m4u`、旧式 `smi_larb*`/`smi_common` | 只匹配 MT8192 数据 | 移植数据 | port ID、LARB 映射、clock/power domain 和 DT ABI |
| GPU | `mt8192-mali` fallback `arm,mali-valhall-jm` | `mediatek,mali` fallback `arm,mali-valhall` | Panfrost 不匹配原厂 fallback | 移植数据 | GPU clocks、5 个 MFG power domain、OPP/regulator、quirk 和 irq 顺序 |
| I2C | `mt8192-i2c` | `mediatek,i2c` | `i2c-mt65xx.c` 只匹配 SoC 字符串 | DT 规范化 | compatible、DMA/时钟和 pinctrl 依赖 |
| SPI | `mt8192-spi` fallback `mt6765-spi` | `mt6765-spi` | `spi-mt65xx.c` 直接匹配 | 直接复用，未验证 | pinctrl、时钟和实际从设备 |
| PCIe | MT8192 有节点和驱动 | 当前 MT6873 DTS 未找到实际 PCIe 节点 | 无法确认 atom 硬件使用 | 后置 | 没有证据前不作为首轮目标 |

## 上游文件核对点

### PWRAP/SPMI

- `drivers/soc/mediatek/mtk-pmic-wrap.c` 匹配 `mediatek,mt6873-pwrap`。
- `drivers/spmi/spmi-mtk-pmif.c` 匹配 `mediatek,mt6873-spmi`。
- `arch/arm64/boot/dts/mediatek/mt8192.dtsi` 也直接使用这两个字符串。

这只是 IP 兼容证据，不表示原厂 PWRAP/SPMI DT 节点可以直接 probe。原厂
`pwrap@10026000` 和 `spmi@10027000` 的 compatible、时钟列表及 PMIC 子节点仍需转换。

### UFS

- `drivers/ufs/host/ufs-mediatek.c` 的 v6.18.59 match table 只有
  `mediatek,mt8183-ufshci` 和 `mediatek,mt8195-ufshci`。
- `drivers/phy/mediatek/phy-mtk-ufs.c` 只有 `mediatek,mt8183-ufsphy`。
- 原厂 `drivers/scsi/ufs/mediatek/mt6873/ufs-mtk-platform.c` 和
  `ufs-mtk-platform.h` 提供了 MT6873 的 reset、参考时钟、ATF/SMC 和偏差修调查询依据。
- 原厂 UFS host 使用 `mediatek,ufshci`，M-PHY 使用 `mediatek,ufs_mphy`。
- Host/M-PHY compatible、SMC 命令 ABI、reset 位和 PHY 上电顺序的逐项差异见
  `mainline/UFS-HOST-PHY-GAP-ANALYSIS-2026-11-20.md`。

不能只把原厂 compatible 改成 `mt8183-ufshci`。必须验证 MT6873 的时钟表、reset、
M-PHY、regulator 和热启动状态是否满足主线驱动。

### 显示链

MT8192 的上游 DRM 支持完整，只能说明驱动框架成熟。原厂 MT6873 节点使用
`mediatek,mt6873-disp-*`、`mt6873-dsi` 和 `mt6873-mmsys`，且依赖厂商 GCE、
IOMMU/SMI、电源域和 panel。显示不能排在核心时钟、pinctrl、power domain、
GCE 和 IOMMU 之前。

### GPU

Panfrost 匹配 `mediatek,mt8192-mali` 和 `arm,mali-valhall-jm`。原厂 GPU 节点只有
`mediatek,mali`、`arm,mali-valhall`，并把频率/电源资源放在独立的 `gpufreq` 节点，
不符合上游 Panfrost DT 模型。

## 建议 bring-up 顺序

| 优先级 | 工作 | 完成判据 |
|---|---|---|
| P0 | 在 atom 重新连接后，recovery-only 测试现有 v6.18 UART+PMIC 候选 | PWRAP、MT6359 MFD 和 UART probe 结果可从 ramoops 读取；不对 boot/misc/dtbo 做额外写入 |
| P1 | 完整核对并移植 UFS host/M-PHY 依赖 | 能进入 UFS probe 并按真实错误继续收敛；不以 DTB 编译通过为完成 |
| P1 | 扩充 MT6873 clock/reset 和 pinctrl | UFS、I2C、SPI、PMIC IRQ 所需 provider 和 pin function 有源码依据 |
| P2 | power domain、GCE、USB host/gadget | 能解释并消除对应 `-EPROBE_DEFER`，USB gadget 可提供第二条观测通道 |
| P3 | IOMMU/SMI、显示、触控和 panel | 依赖链稳定后逐块 probe，再进行真实输出验证 |
| P4 | GPU/Panfrost、多媒体、WiFi/connsys | 在核心启动、存储和显示路径稳定后处理 |

## 当前阻塞

- 当前 ADB 设备是 `model:25102RKBEC`、代号 `myron`，不是已知 atom，不能用于本项目
  的硬件验证。
- 当前 `wsl -l -v` 显示没有可用 WSL 发行版，记录中的
  `/root/atom-kernel/linux-v6.18.59` 无法访问。
- 因 WSL 不可用，本轮没有重新编译、运行 `dtbs_check` 或进行上机测试。
- 已在 Windows 侧使用隔离的 v6.18.59 稀疏 Git 副本完成 UFS clock 补丁的
  `git apply --check`、`git diff --check` 和分补丁 `checkpatch.pl` 检查；
  这不等于内核编译或硬件验证。详见
  `mainline/UFS-CLOCK-BRINGUP-2026-11-19.md`。

## 下一步唯一逻辑问题

UFS clock 依赖已经形成叠加补丁；下一个逻辑问题是 MT6873 UFS host/M-PHY 接入：

1. 先恢复可构建环境并实际编译 UART+UFS clock 补丁，不能只停留在文本检查。
2. 以 v6.18.59 `drivers/ufs/host/ufs-mediatek.c`、
   `drivers/phy/mediatek/phy-mtk-ufs.c` 和对应 binding 为基线。
3. 逐项映射原厂 MT6873 UFS 节点的七项 clock、VCC/VCCQ/VCCQ2、reset/ATF 调用和
   M-PHY 上电顺序。
4. 只加入有原厂源码或主线同平台实现支撑的 SoC-specific compatible 与数据。
5. WSL 恢复后进行 binding 检查、驱动编译和最小 UFS probe 诊断；设备连接后再做
   recovery-only 启动验证。

