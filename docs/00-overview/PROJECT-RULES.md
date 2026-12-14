# atom 主线内核移植项目规则

## 适用范围

本文件约束 `D:\820Linux` 工作区。工作区包含的资料、构建仓库和内核源码均属于
Redmi 10X 5G 主线移植项目。涉及内核源码的修改必须以实际 Git 仓库根目录为准。记录
中的主线开发工作树是 WSL 中的 `/root/atom-kernel/linux-v6.18.59`，分支
`atom-mainline-port`；截至 2026-11-19，WSL 发行版已不在系统注册表中，该路径当前
不可访问。`D:\820Linux\kernelsrc` 仍是厂商 4.14 内核工作树，只用于原厂实现调查。

## 项目事实

### 设备与目标

- 设备：Redmi 10X 5G，型号 `M2004J7AC`，代号 `atom`。
- SoC 市场名称：联发科天玑 820。
- 2026-11-30 的设备只读检查显示：`ro.soc.model` 和 `/proc/cpuinfo` 的
  `Hardware` 为 `MT6875`，而 `ro.board.platform`、`ro.hardware` 和
  `ro.boot.hardware` 仍为 `mt6873`；原厂设备树根节点 `compatible` 也使用
  `mediatek,MT6873`。
- 原厂源码和本机状态进一步支持 MT6875 不是单纯的字符串：GPU
  `segment_id=3` 对应厂商标识法中的 `MT6875T`，且选择 5 个 shader
  分组；厂商 `eem` 配置明确区分 `MT6873` 2.0 GHz、`MT6875` 2.2 GHz 和
  `MT6875T` 2.6 GHz。当前把本机视为 MT6875/MT6875T 硬件变体，把
  `mt6873` 视为平台/公共代码命名。具体的市场型号对应关系仍应以小米官方
  机型资料或硬件资料补充确认。
- MT6873 与 MT6875/MT6875T 可复用大量同族时钟、电源和驱动代码，但不代表
  所有 OPP、shader 分组、供电电压、pinmux 或 register 数据可互换。引用共享
  代码时必须同时检查变体选择值和实际硬件状态。
- MediaTek 官方 Kompanio 820 产品页明确将 Kompanio 820 标注为 MT8192；官方
  Dimensity 820 发布页也描述相同的 4×Cortex-A76 + 4×Cortex-A55 与 Mali-G57
  架构组合。上游 `mt8192.dtsi` 又使用 `mediatek,mt6873-pwrap` 和
  `mediatek,mt6873-spmi`。因此 MT8192 是本项目最有价值的同平台参考实现，
  但这仍不等于所有时钟、pinctrl、电源域和寄存器 ID 可互换。
- 2026-10-28 的只读 Android 属性检查进一步显示命名并不统一：设备型号是
  `M2004J7AC`，`ro.board.platform`、`ro.hardware` 和 `ro.boot.hardware` 均为
  `mt6873`，但 `ro.soc.model` 和 `/proc/cpuinfo` 的 `Hardware` 显示 `MT6875`；
  `ro.product.name`、`ro.product.board`、vendor/ODM device 为 `atom`，而
  `ro.product.device` 为 `rothko`、`ro.build.product` 为 `missi`。这些属性来自
  当前 Android 环境，不能单独作为硬件等价性的结论。
- MT8192 只能作为已核对的上游参考实现；引用同族代码前必须比较绑定、驱动数据表、
  时钟编号和实际硬件资料，不能把 MT8192 的常量直接视为 MT6873 的常量。

目标是把主线 Linux 移植到该设备，逐步建立并验证 SoC 支持、设备树、时钟与电源管理、
串口、存储、显示、USB、IOMMU、GPU 及其他硬件支持。最终可工作的功能集取决于实际
硬件资料和上游支持，不能预先承诺所有外设均可在主线中工作。

本项目是**主线 Linux 硬件移植项目**，不是高版本 Android 内核移植，也不是以“在主线
内核上启动完整 Android”为验收目标。Android 系统、APK、APEX 和 Android 可执行文件
只能作为只读测试样本、原厂行为参考或存储/ABI 验证工具。不得因为 Android 用户态测试
通过就把完整 Android init、Binder、SELinux、apex 服务或 Android 兼容性加入项目目标；
只有直接服务于主线 Linux 硬件验证时，才继续调查 Android 运行时细节。

### 工作区结构

- `linux-mainline/`：Linux v6.12 主线源码的 Windows 稀疏检出。Git 对象包含该标签，
  工作树只检出 arm64、Mediatek、设备树绑定及主要外设子系统。NTFS 不支持内核中的
  `aux.c` 等保留文件名，也不能可靠表示仅大小写不同的路径，不能把该目录视为完整
  Kbuild 工作树。它保留为 v6.12 参考源码。
- 记录中 WSL 的 `/root/atom-kernel/linux-v6.12` 是已知可启动的 v6.12 参考工作树，
  分支为 `atom-uart-clocks`。当前 WSL 不可用时无法访问；恢复后也不要覆盖或删除该
  分支及其诊断产物。
- 记录中 WSL 的 `/root/atom-kernel/linux-v6.18.59` 是基于稳定标签 `v6.18.59`
  （commit `1253a6aa5d104312bf0992afacc15220ae35bdf9`）的主线开发树。当前 WSL
  不可用时无法访问，不能假设其中仍有未提交修改或构建产物。
- `kernelsrc/`：厂商 MTK Android 内核 Git 工作树。当前分支为 `SukiSU-Ultra`，
  `Makefile` 标识 Linux `4.14.336`。当前是部分克隆和稀疏检出，主要包含
  `drivers/misc/mediatek/connectivity/`，不能据此假定本地拥有完整内核源码。
- `ci-repo/`：独立的构建与实验仓库，包含厂商 P2 构建、主线构建和 DT 注入工作流。
  该仓库当前有用户未提交修改，必须保护。
- `atom-mainline-linux/`：脱敏后的公开主线源码/CI 仓库本地 checkout，remote 为
  `https://github.com/a776058959/atom-mainline-linux`。公开仓库只包含主线补丁、
  DTS、配置、检查工具、公开 workflow 和脱敏文档；设备序列号、日志、ROM/rootfs、
  原厂二进制 DTB/DTBO 和私有历史继续保留在私有证据环境中。
- `mainline/`：主线移植记录、最小设备树和调查结论。固定路径的主状态记录是
  `mainline/PROJECT-STATUS.md`，集中维护已完成、进行中、待完成和恢复步骤；
  带日期的专题文档与 `dumps/` 中的实际日志继续作为详细证据。
- `local-build/`、`dumps/`、`logs/`、`reports/` 等：历史构建产物、设备日志和报告，
  不能作为当前运行状态的替代证据。
- `mainline/FINDINGS-2026-10-21.md` 记录了按时间追加的实验过程。后段更正优先于前段
  旧结论；发生冲突时，以其中最新明确标注“已证实”或“结论已定”的部分为准。

### 已确认的构建与验证线索

- 当前宿主为 Windows，终端为 PowerShell；Git 可用。
- 主线移植基线已从 Linux v6.12 切换到 Linux v6.18 LTS 的稳定版本 `v6.18.59`。
  v6.12 仅保留为已实测可启动的回退和对照基线。早期的 v6.18.59 schema 失败和
  MT8192 根节点问题是历史状态，已被后续正式 DTS、硬件启动和聚焦绑定/DTB
  检查取代。不能把当前的一次编译或 schema 通过推广为全部板级硬件已验证。
- 公开提交 `1d27f7d` 的 Build Mainline run `46288340611` 和 DT Check run
  `46288285093` 已完成：完整 `Image.gz`、目标 DTB、所选
  `dt_binding_check`/`dtbs_check`、MT6315、SPMI PMIF、MFG clock 和 Panfrost
  对象均构建成功。V90/V91 已实机确认 SPMI/MT6315、MFG clock provider、
  MFG0..6 default-off，并修复 SPMI assigned-parent 误指和 BG3D 一位基 ID；
  V92/V93 已确认 `13000000.gpu` 绑定 `panfrost`、Mali-G57、
  `shader_present=0x50045`、三个 Panfrost IRQ、`card0`/`renderD128` 和
  runtime resume。验证后原厂 recovery 已写回并复核。
- GPU/显示链路截至 2026-12-01 的当前状态：V96 已完成 EGL/GLES 3.1
  Mali-G57 MC5（Panfrost）；V110 把 `mfg_ref_sel` 父级限制为 `clk26m`，
  修复自动升频 fault；V115 在 902 MHz/718750 uV 持续 60 秒稳定；
  V124 Weston 通过 Mesa KMSRO 使用 Panfrost；V127 四个 `weston-simple-shm`
  和 V129 四个 `weston-simple-dmabuf-egl` 均已在物理 panel 上目视确认。
  V129 的 dmabuf 客户端全部存活，job IRQ 从 0 增长到 8543，无 GBM/DUMB
  错误、无 GPU fault 或 IOMMU fault。当前未验证的是 IOMMU/DMA 压力、
  suspend/resume、独立 panel 上电和长期稳定性；不要再把“MediaTek card1
  没有 render node”或“GPU 只能 llvmpipe”当作当前结论。
- V130 是 IOMMU/DMA 诊断内核（`CONFIG_DMA_API_DEBUG=y`、
  `CONFIG_IOMMU_DEBUGFS=y`），已实机通过两轮 dmabuf/UFS 压力：
  8 个客户端存活、902 MHz、job IRQ 20506、UFS 32 次 4 KiB 读取一致、
  dma-buf 结束 0 objects、无 DMA-API 错误报告、无 GPU/IOMMU fault。
  V131 复用同一内核并实机通过：DMA-API `error_count=0`、
  `all_errors=0`、`disabled=N`；`num_errors=1` 只是显示阈值，不是
  错误数；UFS 32 次读取一致，dma-buf 结束 0 objects；mtk-iommu 没有
  驱动级 debugfs 条目。V132 复用同一内核完成 CDC ACM USB DMA：
  主机侧 3/3 PING/ACK，UDC `configured / high-speed`，DMA-API
  `error_count=0`，无 fault。V133/V134 的 host-mode DTB 均因
  xHCI 节点属性问题 probe 返回 -2；V134 已确认 Type-C 为
  host/source。V135 日志进一步定位到
  `clk: couldn't get parent clock 0 for /soc/usb@11200000`：
  xHCI 仍带 MT8192 的 assigned-clocks。V136 删除该节点的
  `assigned-clocks`/`assigned-clock-parents`；V137 加上
  `vbus-supply` 后又暴露当前 GIC 需要 4-cell interrupts。V138
  使用 4-cell `interrupts = <0 0x61 4 0>` 并实机通过：xHCI host
  bus1/2、OTG VBUS 5.05V、SanDisk U 盘 high-speed 枚举为
  `/dev/sdd`、首 4 KiB 只读成功，DMA-API `error_count=0`。
  V139 盘点确认只有 MTU3 USB、MT6360 charger/TCPC 和 TCPM source
  PSY 唤醒源，没有 RTC/power key；M4U `/dev/mem` 读取为空。
  V140 已在正式 DTS 加 MT6359 RTC 子节点并打开
  `CONFIG_RTC_DRV_MT6397=y`，Build `46634671789` 和 DT Check
  `46634679053` 成功；实机 RTC 注册、wakealarm 设置/回读/清除通过
  （日期读到 2086-11-30）。V141 已刷入 recovery，执行首次
  `freeze` s2idle + 15 秒 RTC wakealarm 测试。RTC/诊断配置不得
  未经审查合并进最终生产 defconfig。
- `ci-repo/.github/workflows/build-mainline.yml` 规定在 `ubuntu-latest` 上用
  `gcc-aarch64-linux-gnu` 构建主线，从 `gregkh/linux.git` 取得 `v6.18.59`，依次应用
  0001（UART 和 PMIC wrapper 时钟）、0002/0003（UFS 时钟链），再构建 `Image.gz`
  和 atom DTB。2026-11-20 的 GitHub Actions run `44719737499`（提交 `568f3f8`）
  已完整成功：补丁、编译、DT 注入和 SHA-256 生成通过，`build-mainline.log` 没有
  compiler error/warning。该次 Actions artifact 因仓库总配额约 805 MB 而继续失败，
  工作流按设计回退到私有 prerelease `ci-44719737499`；本地副本位于
  `local-build/ci-44719737499/`，五份 SHA-256 均与 CI 记录一致。该工作流不生成
  `boot.img` 或 `recovery.img`，不能把产物直接当作刷机包。
- `ci-repo/tools/inject_dt.py` 已增加 `pmic` 和 `uart-pmic` 阶段：把原厂
  `mediatek,mt6359-pmic` 归一化为上游 `mediatek,mt6359`，并把 PWRAP 时钟缩到
  主流驱动需要的 PMIC AP/TMR 两项，保留引导器已设置的 ULPOSC 状态。脚本原先把
  Android dt_table magic 常量与打包字节序组合错误，生成了 `1eabb7d7`。原厂
  `dtbo.img` 和成功镜像证明正确格式是大端字段，magic word 为 `0xd7b7ab1e`、
  文件字节为 `d7 b7 ab 1e`。现已修正 `inject_dt.py`，并增加 dt_table
  total/entry/FDT payload 断言；`uart-pmic` 注入、FDT 重编译、`__symbols__`
  保留和完整 boot.img 结构校验均已实际通过。独立工具
  `tools/mkdtbtable.py` 的输出与注入器生成的 dt_table 字节一致。
- `ci-repo/.github/workflows/build-p2.yml` 是厂商 4.14 构建线，使用
  `ubuntu-22.04`、clang-r383902 和 GCC 4.9 预编译工具链，默认固定内核 SHA
  `5339a9bd98f0a3b350855a0c23f12f6ba20eb266`。这是历史兼容线和对照线，不是
  主线源码的替代品。
- 现有日志曾记录 Linux 6.12 在原厂设备树下完成内核初始化，随后因无法挂载根文件
  系统而 panic；同一日志记录大量外设返回 `-EPROBE_DEFER`。这些是历史实验证据，
  不代表本轮重新编译或上机验证成功。
- 2026-10-28 已通过硬件验证：移除命令行 earlycon 后，Linux 6.12 诊断镜像在原厂
  设备树上运行到 initramfs 并完成受控 panic。`10000000.topckgen`、
  `10001000.infracfg_ao` 和 `1000c000.apmixed` 均绑定到当前 MT6873 时钟驱动，
  UART0/UART1 均绑定到 `mt6577-uart`，且 `ttyS0` 控制台已注册。证据保存在
  `dumps/20261028-mainline-diagnostic/20261028-182114/`。该结果证明内核启动和最小
  UART 时钟链路，不代表串口实际收发、存储、显示、USB 或其他外设已经可用。
  该镜像是原生 Linux v6.12 加本地最小 MT6873 UART 时钟补丁，并内嵌原厂
  `mediatek,MT6873` DT；`mt6875-atom.dts` 的 MT8192 脚手架和编译出的测试 DTB
  不是这次已验证启动所用的设备树。
- 通用 8250 earlycon 的发送路径会无限等待 TX-empty；在本设备上，启用
  `earlycon=uart8250,...,0x11002000,...` 时多次停在 ramoops 和 init 之前。后续
  无物理 UART 的早期诊断不得默认启用该 earlycon。
- 串口、`expdb` 日志读取、ADB 和镜像刷写流程已有历史记录。具体 COM 口、当前手机
  状态、分区内容和镜像可用性均须在每次使用前重新确认。
- 历史上使用的是 `Ubuntu-Build`（Ubuntu 24.04.3 LTS、WSL 2），其
  `ext4.vhdx` 记录为 `D:\wsl\UbuntuBuild\ext4.vhdx`。但截至 2026-11-19，
  `wsl -l -v` 返回没有已安装发行版，该 `ext4.vhdx` 也不存在。此前安装的
  `make`、`dtc`、`pahole`、`cpio`、Python 和 GCC multilib 工具当前不可验证。
  未经用户确认不要自动重新安装、导入或覆盖 WSL；也不要在已有 AOSP 构建环境中
  安装 Debian 发行版。
- 历史上 AArch64 内核交叉编译器是独立的 Arm GNU Toolchain 13.3.Rel1，位于 WSL 的
  `/opt/atom-toolchains/arm-gnu-toolchain-13.3.rel1-x86_64-aarch64-none-linux-gnu`，
  命令前缀为 `aarch64-none-linux-gnu-`。WSL 恢复前该工具链不可验证。不要用 APT 安装
  `crossbuild-essential-arm64`，它会移除 AOSP 所需的 `gcc-multilib` 和
  `g++-multilib`。
- 设备树 schema 检查使用隔离 venv
  `/root/atom-kernel/venvs/dtschema`，其中安装了 `dtschema 2026.9`，并复用
  系统已有的 `python3-libfdt`。运行 Kbuild 检查时应把该 venv 的 `bin` 目录
  加入 `PATH`；不要用这个环境替代系统 Python。
- v6.18.59 诊断构建目录是 `/root/atom-kernel/build-v6.18-diagnostic`，使用
  `O=` 独立输出，不污染源码树。构建命令为：
  `make -j8 O=/root/atom-kernel/build-v6.18-diagnostic ARCH=arm64
  CROSS_COMPILE=aarch64-none-linux-gnu- Image.gz`。
- 2026-11-19 已准备叠加在 UART clock 补丁之后的 MT6873 UFS clock 补丁：
  `mainline/patches/0002-dt-bindings-clock-mt6873-add-ufs-clock-ids-v6.18.patch`
  和
  `mainline/patches/0003-clk-mediatek-add-mt6873-ufs-clock-chain-v6.18.patch`。
  2026-11-20 已在 GitHub Actions 的干净 v6.18.59 树上依次应用并编译通过，
  `CONFIG_COMMON_CLK_MT6873=y`，两个 clock provider 对象均生成。当前
  `mainline/configs/atom-ufs-drivers.config` 又启用了
  `CONFIG_SCSI_UFS_MEDIATEK=y`；Actions run `44725430533`（提交 `03bcf1e`）
  证明 Kconfig 自动 select 出 `CONFIG_PHY_MTK_UFS=y`、
  `CONFIG_RESET_TI_SYSCON=y` 和 `CONFIG_MFD_SYSCON=y`，并实际生成
  `ufs-mediatek.o`、`phy-mtk-ufs.o`、`reset-ti-syscon.o`。这只证明驱动可编译；
  原厂 `mediatek,ufshci` DT 本身仍不满足 upstream binding/clock/PHY 要求，必须
  通过注入的最小资源映射做硬件 probe。
  `UFS_AXI_CG` 因 `axi_sel`/`ulposc` 父链未确认而有意暂缓。
- 2026-11-21 的 recovery-only v3 诊断镜像已实际启动成功，取得以下硬件证据：
  `11270000.ufshci` 绑定 `ufshcd-mtk` 且 probe 返回 0，`11fa0000.ufs_mphy`
  绑定 `ufs_mtk_phy` 且 probe 返回 0，内核注册 `scsi host0` 并枚举 Micron
  `MT128GASAO4U21` 的三个 LUN，创建 `sda`、`sdb` 和 `sdc`；`sda`/`sdb`
  各 4 MiB，`sdc` 为 128 GB 并解析出 `sdc1` 到 `sdc60`。诊断 init 明确没有
  从用户态打开任何块设备；`sdc` 分区表被解析说明内核分区扫描已读到所需数据，
  但尚未执行受控的启动后 4K 读、重复读一致性、分区内容、文件系统、写入或
  suspend/resume 验证。日志位于
  `dumps/ufs-probe-20261121/20261121-171915/`。
- v3 启动中仍有一条非致命日志
  `dme-set: attr-id 0x15d4 val 0x3 failed 0 retries`。v6.18.59 源码将该 ID
  定义为 `PA_TXHSADAPTTYPE=0x15D4`，值 `0x3` 为 `PA_NO_ADAPT`；MediaTek
  fast-auto 路径调用后没有消费返回值。确切 UIC 错误码只由 `dev_dbg()` 输出，
  当前未取得，不能据此判断它在 suspend/resume 或错误恢复中同样可忽略。
- `tools/setup-wsl.ps1` 只检查和配置现有的 `Ubuntu-Build`，不会自动安装或切换
  WSL 发行版。Windows 文件系统中的稀疏源码用于检索和绑定分析；完整 Kbuild
  应在 WSL 原生文件系统中使用完整源码树执行。
- 2026-11-24 的 formal-DTS v45 已通过 GitHub Actions run `45379204558`
  完整编译，并完成 recovery-only 实机验证。新增的最小
  `mediatek,mt6873-power-controller` 只暴露有原厂依据且无前置时钟的 CONN
  domain 2；v44 的 AUDIO domain 0 缺时钟错误和整个 provider probe 失败均已
  消失，devlink `sync_state()` 日志证明 provider 已完成 probe。UFS 三 LUN、
  60 个分区及 `sda`/`sdb`/`sdc` 重复 4 KiB 只读仍全部稳定。继承的 MT8192
  显示、多媒体和 IOMMU 消费者仍请求未实现的 domain 9–20，因此继续
  deferred-probe timeout；这不代表 SCPSYS provider 再次失败，也不代表显示
  或 IOMMU 已工作。证据见
  `dumps/formal-dts-v45-pmdomain-20261124/20261124-200104/`，结论见
  `ci-repo-ufs-ci/mainline/PMDOMAIN-FORMAL-DTS-V45-2026-11-24.md`。
- 2026-11-24 的 formal-DTS v46 已完成 DT schema 和 recovery-only 实机验证。
  原厂 atom dtbo 会主动启用继承的 MT8192 I2C6、SPI7 和 DSI，因此 v46 删除这
  三个节点，并把 `i2c6`、`spi7`、`dsi0` fixup 标签迁到 disabled placeholder；
  同时禁用尚无 MT6873 资源的继承音频、显示、摄像头、编解码、SMI/IOMMU 和
  时钟控制器节点。目标 DTB 为 320 个节点、48 个 overlay placeholder，最终
  76 项 assembler 断言通过。DT 检查 run `45396916729` 通过
  `dt_binding_check`、单 DTB `dtbs_check` 和原厂 dtbo 实际合并，DTB SHA-256
  为 `9caf01f8de89f88be7f649564b0ea318c1fa16b68cc1a5269adbc303df2a1184`。
  v46 recovery-only 镜像复用与 v45 完全相同的 kernel，镜像 SHA-256 为
  `ceb47f89826484759cd463ec7e52cd67f836eb16a91b6887e7d46b80b1f96a9a`。
  实机日志中 `i2c-mt65xx 11f01000`、`mtk-spi 1101e000`、
  `invalid domain index`、`genpd_xlate_onecell` 和 `deferred probe timeout`
  均为 0 次；UFS 三 LUN、60 分区和三次稳定只读仍成功。证据见
  `dumps/formal-dts-v46-isolation-20261124/20261124-210625/`，结论见
  `ci-repo-ufs-ci/mainline/UNSUPPORTED-MT8192-ISOLATION-V46-2026-11-24.md`。
  该结果只证明这些不兼容消费者已被隔离，不证明对应 MT6873 显示、摄像头、
  IOMMU 或 SPI 功能已移植。
- 目标 defconfig、最终交叉工具链版本、DTS 生成路径和当前设备端验证环境仍为待确认
  事项。
- 当前核心问题已转为：IOMMU/DMA 映射、TLB 和错误恢复；系统
  suspend/resume；独立 panel 初始化；触摸/按键；完整发行版。显示/GPU
  主链路已在 V129 打通，但多 buffer 压力、suspend/resume 和长期稳定性
  仍未验证；UFS 写入/文件系统/suspend-resume、USB3 gadget/热插拔/
  suspend-resume 也仍未验证。日志中
  `mediatek,msdc` 节点未
  绑定主线 `mtk-sd`，SPI7 等待尚未注册的 MT6873 pinctrl；历史 PMIC PWRAP
  `-EINVAL` 的直接 compatible 原因已有离线修复和静态验证，但修复后的 probe
  行为必须在设备上确认。2026-11-21 又制作并写入 v4 只读块测试镜像：
  它仅从 `sda`、`sdb`、`sdc` 各读取两次 4 KiB，输出写入 tmpfs，并带 60 秒
  卡死 watchdog。写入后候选前缀回读一致，`boot`、`misc` 和 `dtbo` 再次确认
  保持原厂哈希。手动一次性进入 recovery 后，v4 实际完成三个基础块设备的两次
  4 KiB 读取：三组都返回 4096 字节、256 位 SHA-256 且 `stable=yes`，watchdog
  在受控 panic 前正常取消。证据日志位于
  `dumps/ufs-block-read-20261121/20261121-174835/`。这证明三个 LUN 的逻辑
  块 0 读路径和重复读一致性，不证明任意扇区、分区内容、文件系统、写入或
  suspend/resume。日志收集完成后已将原始 recovery 全量写回并校验，未重启；
  当前 `recovery` 完整分区哈希恢复为
  `6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6`。
  `adb reboot recovery` 曾导致重复进入 recovery 并需要重刷 `misc`；手动按键
  一次性进入则正常。可靠假设是前者在 Android BCB 中留下恢复命令，但尚未通过
  `misc` 前后转储证实。后续不要用 `adb reboot recovery` 测试诊断镜像。
  2026-11-21 又制作并写入 v5 分区映射测试镜像：它枚举主线
  `sdc1`–`sdc60` 的 GPT `PARTNAME`，并对 recovery、misc、vbmeta、boot、
  dtbo、super、userdata 做首 4 KiB 签名和只读 `blkid` 检查。手动启动后，
  主线报告的 60 个 `PARTNAME` 与 Android `/dev/block/by-name` 全部一致；
  7 个选中分区均成功读取 4096 字节，recovery/boot 为 `ANDROID!`，vbmeta
  为 `AVB0`，dtbo 为 `d7b7ab1e`，userdata 被识别为 ext4。日志位于
  `dumps/ufs-partition-map-20261121/20261121-180445/`。这不证明文件系统可
  挂载或解密、任意偏移元数据可读或 UFS 可写。日志收集后原始 recovery 已
  无重启恢复并校验，当前 recovery 哈希为
  `6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6`。
  新诊断镜像、initramfs、静态校验和分区备份位于
  `local-build/v6.18.59-20261121-ufs-probe/` 与
  `local-build/pretest-20261120/`。再次刷入前仍须重新确认手机、分区大小、备份
  哈希和用户明确授权。
- 2026-11-21 至 2026-11-22 已完成 MT6873 USB host/xHCI 的首轮硬件 bring-up。
  v12 诊断证明时钟、IPPC、TPHY provider 和 DT 均能到达内核，但 xHCI 因
  `phys` 写成 `<0>`/`<1>`（`PHY_NONE`/SATA）而返回 `-EINVAL`，日志直接显示
  `mtk-tphy ... unsupported device type: 0`。依据上游
  `include/dt-bindings/phy/phy.h` 和 `mt8192.dtsi`，已改成
  `PHY_TYPE_USB2=0x03`、`PHY_TYPE_USB3=0x04`，并在注入器与镜像验证器中加入
  防回归断言。v13 recovery-only 测试中 `11200000.usb_xhci` 绑定 `xhci-mtk`，
  probe 返回 0，注册 USB bus 1/2、IRQ 257 和两个 root hub（USB2 480 Mbps、
  USB3 10000 Mbps）；`usbpll` 和两个 SSUSB gate 均被 xHCI consumer 实际启用，
  `deferred_usb=none`。证据位于
  `dumps/usb-xhci-v13-20261122/20261122-003523/`，记录见
  `ci-repo-ufs-ci/mainline/USB-XHCI-V13-2026-11-22.md`。这只证明控制器初始化、
  TPHY provider 接受类型参数和 root hub 创建，不证明 PHY 上电、USB 电气链路、
  外部设备枚举、角色切换、suspend/resume 或真实传输。日志采集后原始 recovery
  已无重启恢复并校验，`boot`、`misc`、`dtbo` 均保持原厂哈希。
- 2026-11-23 已完成 MT6873 USB2 gadget/CDC ACM 的双向数据验证。v35 在
  MT6873 T-PHY pdata 中启用 `RG_USB20_DP_100K_MODE`，并在 U2 power-on 时
  force `VBUSVALID`/`AVALID`/`SESSEND` 选择位；内核日志实际打印
  `forced U2 session, DTM1=0x00003426`，UDC 随后达到
  `configured / high-speed`，Windows 成功为 `VID_1D6B&PID_0104` 加载
  `usbser` 并生成 COM9。v36 复用同一内核，加入随机 nonce 的 CDC ACM
  双向握手；2026-11-23 17:45 的最终测试从 Android 到关机、preloader/LK、
  Linux 和测试结束全程未拔线，三组主机 `PING` 均由设备 `/dev/ttyGS0`
  收到并返回对应 `ACK`，UDC 为 `configured / high-speed`。TCPM 日志显示
  CC2 在 Linux 内 attach 后保持到 panic，没有 `CC2: 5 -> 0`。这证明当前
  v35/v36 软件栈不要求亮屏后重插即可 USB2 枚举和数据传输；不证明 USB3
  gadget、host 模式、热插拔重复枚举、suspend/resume 或除 CDC ACM 外的
  gadget 功能。证据和限制见
  `ci-repo-ufs-ci/mainline/USB-MTU3-V32-V33-2026-11-23.md`、Windows 日志
  `dumps/usb-cdc-v36-20261123/cdc-acm-test-v36-continuous-20261123-174443.txt`
  和 pstore/expdb 目录 `dumps/usb-cdc-v36-20261123/20261123-174748/`。
  当前原厂 recovery 已恢复并保持哈希
  `6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6`。
- 2026-11-23 已将已实测的 v36 USB2 peripheral 拓扑迁移为独立正式 DTS
  候选 `ci-repo-ufs-ci/mainline/mt6873-atom-usb.dts`，现有厂商 DT 注入路径
  保持不变。候选显式使用 MT6873 clock provider/ID、MT6359 VUSB、
  MT6873 T-PHY 和 MTU3 peripheral-only high-speed 节点，并保持根 xHCI 禁用
  以避免 IPPC 争用。`tools/inject_dt.py` 的静态断言和新增
  `tools/check_mt6873_usb_dts.py` 的标签、宏及关键资源一致性检查已通过；
  本地没有 WSL、`dtc` 或可用完整 Kbuild 工作树，因此编译与 schema 检查
  通过 GitHub Actions 执行：Linux
  v6.18.59 全量构建 run `45158686949` 成功；聚焦的 `dtbs_check` 首轮暴露出
  INFRACFG 虚报 reset cells、MT6359 regulator 容器缺少 compatible、MTU3
  可选 wakeup 在 binding 中被事实必填三个问题，以及移除无效 reset 后继承
  MT8192 thermal/SVS 节点的三条 DTC warning。修正后的 `dtbs_check` run
  `45172087757` 成功，`dtbs-check.log` 不含 warning、error 或 schema 消息。
  随后工作流加入 `dt_binding_check` 及同样的日志门禁；最终 run
  `45174047853`（提交 `5ecdf84`）中 `dt_binding_check` 和 `dtbs_check`
  均成功，两份日志均无 warning、error 或 schema 消息，DTB SHA-256 仍为
  `078f43a8450ec5af87ff8b719037d83cc4ef46f232e9d28c19416abb47748c51`。
  同哈希 DTB 已在本地按 FDT 结构解析并复核 USB 拓扑及无关 thermal/reset
  隔离。该结论只证明目标 DTB 编译和所选 binding 子集通过，不证明完整板级
  DT 所有继承节点均符合 MT6873，也不代表已上机启动或 USB 驱动 probe。
- 厂商 MT6873 与主线 MT8192 pinctrl 都描述 228 个 pin，数据头仅 36 行差异，
  但现代 driver 接口和原厂 4-cell interrupt DT ABI 不同。pinctrl 移植应复用
  已验证的数据并做 ABI 转换，不能只增加 compatible alias。

## 工作规则

1. 先检查源码、Git 历史和相关文档，再提出修改。
2. 优先检查主线 Linux 中现有的驱动、设备树绑定、SoC 公共代码及同系列设备的实现，
   尽可能复用上游机制。
3. 区分已确认事实、合理推测与待验证假设。
4. 一次聚焦一个逻辑问题，尽量采用可审查、可回滚的最小修改。
5. 修改前后都检查 Git 状态，保护用户已有补丁。
6. 不凭空猜测寄存器值、时钟 ID、复位 ID、电源域、引脚复用或硬件兼容性。
7. 不将设备树通过语法检查等同于硬件能够正常启动。
8. 对每项修复给出依据、改动文件、潜在风险和验证方法。
9. 无法实际运行的测试必须标注为未验证；绝不伪造编译成功、设备启动成功或硬件正常
   工作的结论。
10. 不擅自执行刷机、写分区、修改 Bootloader、擦除数据或其他可能导致设备无法启动
    的操作。
11. 调用终端工具时必须观察实际返回结果。如果命令仍在运行，应检查进程和日志，
    不得把等待超时误报成命令成功。
12. 长任务应分阶段执行，每阶段汇报实际进展和下一步计划。

涉及硬件型号、寄存器、时钟、复位、兼容字符串和上游支持情况时，必须核对实际源码、
原厂资料或可靠的上游提交。设备树、driver probe 生命周期、启动初始化和运行时故障
可分别配合已安装的 `device-tree`、`platform-device-model`、
`linux-kernel-architecture`、`device-drivers` 和
`kernel-debugging-advanced` Skills。不要假定它们会自动触发；需要时明确引用对应
Skill。执行任何 Skill 附带脚本前先审查用途和内容。

工作区只保留继续开发所需内容。不要重新复制完整 ROM、Arch rootfs、旧 boot 镜像集合、
调试缓存或可再生成的中间目录。历史原项目仍保留在 `D:\tj820\kernel-port`，需要某个
被排除的历史文件时先确认用途并只复制该文件。

## 常用验证

- 在 `kernelsrc` 或 `ci-repo` 中分别运行 `git status --short`，确认正在编辑的仓库和
  已有修改。
- 使用 `git diff` 审查补丁，使用 `git diff --check` 检查空白错误。
- 当完整内核源码和相关脚本可用时，使用适用的 `scripts/checkpatch.pl` 检查补丁；
  缺失时报告缺失，不伪造通过结果。
- 根据实际工具链和配置执行目标内核编译、`dtbs_check` 或其他适用的设备树校验。
- 编译成功、DTB 生成、镜像打包、成功启动、外设 probe 成功和硬件功能正常是不同层级
  的证据，必须分别报告。
- 串口日志、内核 panic、probe 返回值和 deferred probe 列表只能证明日志直接显示的
  行为；根因假设必须列出待验证点。
- 没有实际运行完整编译、上机启动或硬件测试时，明确写“未验证”。
