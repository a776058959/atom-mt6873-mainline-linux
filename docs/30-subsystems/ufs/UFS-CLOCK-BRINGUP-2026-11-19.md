# MT6873 UFS 时钟接入记录

> 日期：2026-11-19
>
> 状态：已生成并静态验证补丁，未编译，未刷机，未做设备验证。
>
> 上游基线：Linux stable `v6.18.59`，commit
> `1253a6aa5d104312bf0992afacc15220ae35bdf9`。
>
> 原厂基线：`kernelsrc` HEAD
> `48e944ab1cd8da3b81ebf8ff2dbd7cbbdb250f05`。

## 本轮结论

当前最小 MT6873 时钟 provider 只有 UART 链，无法满足主线 `ufs-mediatek` 的
`clk_get` 和门控使能要求。UFS 启动至少需要：

- APMIXED：`MAINPLL`、现有 `UNIVPLL`、`MSDCPLL`。
- TOPCKGEN：`ufs_sel`、`aes_ufsfde_sel` 及两个 mux 的父时钟分频。
- INFRACFG_AO：UFS/UNIPRO 相关门控。

原厂 UFS 节点的七项 `clock-names` 已直接给出外围连接：

| clock-name | 原厂 clock ID | 源 |
|---|---:|---|
| `ufs-clk` | `INFRACFG_AO_UFS_CG` (83) | `mt6873.dts` |
| `ufs-unipro-clk` | `INFRACFG_AO_UNIPRO_SYSCLK_CG` (66) | `mt6873.dts` |
| `ufs-mp-clk` | `INFRACFG_AO_UFS_MP_SAP_BCLK_CG` (68) | `mt6873.dts` |
| `ufs-crypto-clk` | `INFRACFG_AO_AES_UFSFDE_CG` (84) | `mt6873.dts` |
| `ufs-vendor-crypto-clk-mux` | `TOP_MUX_AES_UFSFDE` (54) | `mt6873.dts` |
| `ufs-vendor-crypto-normal-parent-clk` | `TOP_UNIVPLL_D6` (98) | `mt6873.dts` |
| `ufs-vendor-crypto-perf-parent-clk` | `TOP_MAINPLL_D4` (72) | `mt6873.dts` |

v6.18 通用 UFS 核心会跳过名字含 `vendor` 的时钟，并由
`ufs_mtk_init_clocks()` 单独解析这些 vendor 时钟。因此设备树可以保留原厂命名，
但 provider 必须完整解析其父链。

## mux 与分频

原厂 `clk-mt6873.c` 给出的数据：

### `ufs_sel`

- ID：55
- 寄存器：`CLK_CFG_12`，offset `0xd0`，set `0xd4`，clear `0xd8`
- 位域：shift 24，width 3
- update：offset `0x004`，shift 20
- 父源：`clk26m`、`mainpll_d4_d4`、`mainpll_d4_d8`、
  `univpll_d4_d4`、`mainpll_d6_d2`、`mainpll_d5_d2`、`msdcpll_d2`

### `aes_ufsfde_sel`

- ID：54
- 寄存器：`CLK_CFG_12`，offset `0xd0`，set `0xd4`，clear `0xd8`
- 位域：shift 16，width 3
- update：offset `0x004`，shift 19
- 父源：`clk26m`、`mainpll_d4`、`mainpll_d4_d2`、`mainpll_d6`、
  `mainpll_d4_d4`、`univpll_d4_d2`、`univpll_d6`

对应固定分频均按原厂源码加入，没有用市场名称或 MT8192 常量替代 MT6873
寄存器数据。

## Infra 门控

`MODULE_SW_CG_2`：

- set `0xa4`
- clear `0xa8`
- status `0xac`

已注册：

- bit 11：`UNIPRO_SYSCLK_CG`，父 `ufs_sel`
- bit 12：`UNIPRO_TICK_CG`，父 26 MHz
- bit 13：`UFS_MP_SAP_BCLK_CG`，父 26 MHz
- bit 28：`UFS_CG`，父 `ufs_sel`
- bit 29：`AES_UFSFDE_CG`，父 `aes_ufsfde_sel`
- bit 30：`UFS_TICK_CG`，父 `ufs_sel`

原厂 `f26m_sel` 是从 `clk26m` 派生的固定 26 MHz 时钟。本补丁按 v6.18 MT8192
clock provider 的既有做法直接使用 `clk26m` 作为这两个门的父时钟。

## 暂未加入：`UFS_AXI_CG`

原厂 provider 还定义了 `INFRACFG_AO_UFS_AXI_CG` (92)，位于
`MODULE_SW_CG_3` bit 5，父时钟为 `axi_sel`。本轮没有加入，原因不是遗漏：

1. 原厂 UFS 节点的 `clocks` 列表没有直接请求该门。
2. `axi_sel` 的完整候选父链包含 `osc_d4`，其父 `ulposc` 的 MT6873 rate/source
   尚未从当前资料中确认。
3. 在父链未确认时注册门控名称或猜测 `ulposc` 频率，会制造“clock 可获取但语义
   错误”的假成功。

后续需要原厂早期启动代码、硬件资料或实机寄存器状态来确认该门是否由其他电源流程
保持开启，再决定是否注册为普通门、critical clock 或由 UFS 平台代码显式管理。

## 补丁与应用顺序

补丁位于：

- `mainline/patches/0002-dt-bindings-clock-mt6873-add-ufs-clock-ids-v6.18.patch`
- `mainline/patches/0003-clk-mediatek-add-mt6873-ufs-clock-chain-v6.18.patch`

应用顺序：

1. `0001-clk-mediatek-add-mt6873-uart-clock-providers-v6.18.patch`
2. `0002-dt-bindings-clock-mt6873-add-ufs-clock-ids-v6.18.patch`
3. `0003-clk-mediatek-add-mt6873-ufs-clock-chain-v6.18.patch`

`0003` 依赖 `0002` 新增的 clock ID。

## 实际验证

已实际完成：

- 在 Linux stable `v6.18.59` 的隔离稀疏副本中依次 `git apply --check` 并应用
  0001、0002、0003。
- 三个补丁全部无冲突应用。
- `git diff --check` 通过。
- `scripts/checkpatch.pl --no-tree` 对 0002、0003 分别检查：
  0 errors，0 warnings。
- 补丁应用后的四个文件与生成补丁时的工作副本 SHA-256 完全一致。
- 2026-11-20 在 GitHub Actions 的干净 v6.18.59 树上完整构建
  `Image.gz` 和 `dtbs`。run `44719737499`、提交 `568f3f8` 为
  `completed/success`；`build-mainline.log` 没有 compiler error/warning。
- `clk-mt6873.c` 和 `clk-mt6873-apmixedsys.c` 均生成目标对象，
  `.config` 中 `CONFIG_COMMON_CLK_MT6873=y`。
- `Image.gz` 解压后的 AArch64 Image magic 为 `ARMd`（`41 52 4d 64`）；
  两个 atom DTB 和注入 DTB 均为 FDT magic `d0 0d fe ed`；注入 dt_table
  的 magic 为正确的 `d7 b7 ab 1e`。
- GitHub Actions artifact 配额耗尽后，工作流自动创建私有 prerelease
  `ci-44719737499`。9 个资产已下载到 `local-build/ci-44719737499/`，其中
  `Image.gz`、两个 DTB、kernel config 和构建日志的 SHA-256 均与 CI 记录一致。
- 2026-11-20 又用 `mainline/configs/atom-ufs-drivers.config` 提交
  `03bcf1e`，Actions run `44725430533` 为 `completed/success`。
  `CONFIG_SCSI_UFS_MEDIATEK=y` 实际 select 出
  `CONFIG_PHY_MTK_UFS=y`、`CONFIG_RESET_TI_SYSCON=y` 和
  `CONFIG_MFD_SYSCON=y`；`ufs-mediatek.o`、`phy-mtk-ufs.o`、
  `reset-ti-syscon.o` 均生成，日志无 compiler error/warning。
- 这次产物保存在 `local-build/ci-44725430533/`，五个 SHA-256 均与 CI 一致；
  AArch64 Image magic、两个 DTB 和 dt_table magic 复查通过。
- 原厂 DT 中的 UFS 时钟 cell 与补丁 ID 已核对：`0x53`、`0x42`、`0x44`、
  `0x54` 分别对应 UFS 83、UNIPRO 66、MP-SAP 68、AES/UFSFDE 84；额外的
  `0x36`、`0x62`、`0x48` 对应 AES mux 54、`univpll_d6` 98、
  `mainpll_d4` 72。该证据只确认引用编号，不证明原厂 DT 可以直接由 upstream
  driver probe。

仍未完成：

- `dtbs_check`；当前构建只证明 DTB 能生成，不证明 schema 或硬件正确。
- UFS host、PHY、regulator、reset 或 block probe 测试。
- MT6873-specific compatible/binding、`phys` 引用、SMC/ATF ABI 和 reset
  provider 的设备树建模；原厂 `mediatek,ufshci` 不能直接交给 upstream driver。
- 实机启动验证。

当前 Windows 没有可用的 `make`、GCC、Clang 或 AArch64 交叉编译器，WSL 发行版也已
从系统中注销；上述编译结果来自 GitHub Actions，不能由本机重新构建验证。

## 下一步

1. 对照原厂 MT6873、v6.18 MT8183/MT8195 host/PHY，设计最小 UFS host/M-PHY
   compatible 和平台数据。
2. 明确 VCC/VCCQ/VCCQ2、reset、ATF/SMC 命令编号和 M-PHY 上电顺序后，再做
   probe-only 诊断镜像。
3. 只有进入真实 probe 阶段后，才需要连接 atom 手机读取 ramoops/串口日志。
