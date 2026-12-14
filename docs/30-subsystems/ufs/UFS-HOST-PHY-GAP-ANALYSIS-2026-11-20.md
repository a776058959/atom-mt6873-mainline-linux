# MT6873 UFS Host / M-PHY 差异审计

> 日期：2026-11-20
>
> 状态：只读源码审计。未修改或生成 UFS host/PHY 补丁，未编译，未刷机。
>
> 上游基准：Linux stable `v6.18.59` 稀疏工作副本，commit
> `1253a6aa5d104312bf0992afacc15220ae35bdf9`。
>
> 原厂基准：`kernelsrc` HEAD
> `48e944ab1cd8da3b81ebf8ff2dbd7cbbdb250f05`。

## 结论摘要

UFS host 和 M-PHY 都有可复用的通用框架，但当前证据还不足以把 MT6873 直接声明为
MT8183/MT8195 硬件等价，也不能只加一个 compatible alias 就作为可启动补丁提交。

可以确认：

- host 寄存器窗口为 `0x11270000 + 0x2300`，IRQ 为 SPI 105。
- M-PHY 窗口为 `0x11fa0000 + 0xc000`。
- 原厂日志已经证明两颗 lane、HS-Gear 3 和 UFS boot device 工作。
- 原厂 UFS 节点的 UART/clock provider 依赖已由 clock 补丁覆盖其主要部分。
- v6.18 host driver 的时钟 scaling 会在一组特殊时钟缺失时自动关闭，不会因为缺少
  `ufs_sel_max_src` 等可选 scaling clock 而强制 probe 失败。
- v6.18 host driver 允许 named reset controls 获取失败并继续 probe；没有 reset
  provider 时会打印日志并跳过，而不是立即返回错误。

仍不能确认：

- MT6873 的 UFSHCI IP 是否与 MT8183 或 MT8195 在版本寄存器、quirk 和 MCQ 行为上
  等价。
- MT6873 M-PHY 是否完整复用 `phy-mtk-ufs.c` 的 register power sequence。
- 当前 atom bootloader/ATF 实现的是哪一版 UFS SMC 命令 ABI。
- `UFS_AXI_CG`、`ulposc`、MTCMOS、VCC/VCCQ 和设备 reset 在冷启动/热启动时的
  真实状态。

## Host match 与 binding

v6.18 `drivers/ufs/host/ufs-mediatek.c` 的 match table 只有：

- `mediatek,mt8183-ufshci`
- `mediatek,mt8195-ufshci`

原厂 MT6873 host compatible 是通用字符串：

- `mediatek,ufshci`

原厂字符串不能直接交给上游 driver 使用。可行方向是新增 MT6873-specific compatible
并在 DT binding 中明确允许，但是否需要 platform data 仍取决于下面的 IP 和 SMC 差异。

## Host 输入资源

原厂 UFS 节点实际提供：

- `reg = <0 0x11270000 0 0x2300>`
- interrupt：`GIC_SPI 105`
- 七项 clocks，其中四项由通用 UFS core 使能，三项由 MediaTek vendor clock parser
  解析
- `vcc-supply = <&mt_pmic_vemc_ldo_reg>`
- `lanes-per-direction = <2>`

原厂非上游属性，迁移时必须重新处理：

- `vcc-fixed-regulator`
- `mediatek,auto-hibern8-timer`
- `mediatek,spm-level`
- `mediatek,rpm-enable`
- `mediatek,rpm-autosuspend-delay`
- `mediatek,rpm-level`
- `mediatek,perf-crypto-vcore`

这些属性不能静默保留并假定上游会解释。应逐项确认 mainline 对应机制，或在上游
property 未支持时先省略，而不是伪造兼容。

## SMC/ATF ABI 差异

两边使用同一个 SMC function number `0x82000276`：

- 原厂宏：`MTK_SIP_KERNEL_UFS_CTL`
- 上游宏：`MTK_SIP_UFS_CONTROL`

但命令参数并不完全一致：

| 操作 | 原厂 MT6873 | v6.18 上游 | 结论 |
|---|---|---|---|
| 设备 reset | command `2` | `UFS_MTK_SIP_DEVICE_RESET = BIT(1)` | 数值一致 |
| reference clock notify | command `4`，带 on/off | `UFS_MTK_SIP_REF_CLK_NOTIFICATION = BIT(3)` | 数值不同，需确认 ATF ABI |
| crypto control | 原厂 platform 文件未发现独立调用 | `UFS_MTK_SIP_CRYPTO_CTRL = BIT(2)` | 上游值与原厂 ref-clock 值相同，不能据此推断语义 |

因此不能根据“都有 UFS SMC call”就认定两者 ABI 一致。需要原厂 ATF/LK 资料、实际
SMC 返回值或寄存器/日志证据来确认。

## Reset

原厂 `ufs-mtk-platform.h` 给出 infracfg_ao 直接 reset 位：

- UFSHCI set `0x130` bit 15，clear `0x134` bit 15
- UniPro set `0x140` bit 7，clear `0x144` bit 7
- M-PHY set `0x140` bit 9，clear `0x144` bit 9
- UFSCPT set `0x150` bit 21，clear `0x154` bit 21

上游 host 按以下 names 获取 reset controls：

- `hci_rst`
- `unipro_rst`
- `crypto_rst`
- `mphy_rst`

驱动会忽略这些 reset 获取失败，但这只说明“可以继续 probe”，不说明没有 reset 时
硬件一定能从任意启动状态恢复。若采用 `ti,syscon-reset`，必须用上述已知寄存器位构造
准确的 reset provider，不能只声明 property。

## M-PHY

v6.18 `drivers/phy/mediatek/phy-mtk-ufs.c`：

- match 只有 `mediatek,mt8183-ufsphy`
- 要求两个 clocks：`unipro`、`mp`
- 使用 `0x008c`、`0xa09c`、`0xa0ac`、`0xb044` 寄存器完成 power on/off

原厂 MT6873 M-PHY 节点只提供：

- compatible `mediatek,ufs_mphy`
- reg `0x11fa0000 + 0xc000`

没有 clocks、`phys` 引用或上游 PHY 属性。原厂 MT6873 platform source 也没有像
MT6785 平台代码那样直接实现同一组 M-PHY power sequence。现有资料只能证明地址窗口
相同，不能证明 v6.18 MT8183 PHY power sequence 与 MT6873 初始化要求完全一致。

下一步至少需要从下列来源之一取得证据：

- 原厂 M-PHY 驱动或 LK/ATF 初始化代码
- MT6873/MT6853/MT6885 之间更完整的 M-PHY 数据比较
- atom 上电后 M-PHY 关键寄存器 dump
- probe-only 镜像的实际初始化结果

## 可安全推进的顺序

1. 恢复构建环境，先编译 UART+UFS clock 补丁。
2. 补齐 UFS host/PHY bistream 的 Kconfig 配置，但先不启用有风险的 crypto、clock
   scaling、RTFF-MTCMOS 或 AH8 自定义路径。
3. 建立 MT6873-specific binding/compatible 的最小方案，并对实际 probe 资源数量做
   schema 校验。
4. 明确 SMC command ABI 和 reset provider 后再生成 host patch。
5. 最后再接 M-PHY power sequence，避免把 PHY 初始化错误误判成 UFS device 或
   regulator 故障。

2026-11-20 更新：步骤 1、2 已通过 GitHub Actions 实际完成。run `44725430533`
在干净 v6.18.59 上生成了 `ufs-mediatek.o`、`phy-mtk-ufs.o` 和
`reset-ti-syscon.o`，且 `SCSI_UFS_MEDIATEK` 的 select 按预期生效。该结果没有
提供 MT6873 compatible、PHY 初始化或 SMC ABI 等价性证据，步骤 3-5 仍未开始。

## 是否需要手机

当前不需要。源码审计仍可继续。真正需要 atom 的时点是：

- 获取原厂/主线启动后的 UFS host/M-PHY 寄存器状态；
- 验证 ATF SMC 是否接受预期命令；
- 刷入 recovery-only UFS probe 镜像并读取 ramoops/串口日志。
