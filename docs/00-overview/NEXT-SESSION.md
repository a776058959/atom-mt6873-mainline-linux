# atom 主线移植接续说明

> 2026-11-30 状态更新：本文件是 2026-10-27 的历史快照，相关 WSL、设备状态和
> 下一步均已过期。当前事实、里程碑和下一步以 `mainline/PROJECT-STATUS.md`
> 为准；截至本更新，V89 已验证只读 Arch/tmpfs overlay，SPMI/MFG GPU 前置补丁
> 已通过 DT Check，完整构建仍在进行。

更新日期：2026-10-27

## 工作区

- 项目根目录：`D:\820Linux`
- 主线源码：`D:\820Linux\linux-mainline`，Linux v6.12 稀疏检出
- 厂商参考源码：`D:\820Linux\kernelsrc`，4.14 稀疏检出
- 构建与实验仓库：`D:\820Linux\ci-repo`
- 项目规则：`D:\820Linux\AGENTS.md`
- 项目 Skill：`.agents/skills/mt6873-mainline-porting/SKILL.md`

Windows 无法完整检出 Linux 源码，因为 NTFS 不接受内核树中的 `aux.c` 等文件名，
并且大小写不敏感会冲突。因此 `linux-mainline` 只检出 arm64、Mediatek 驱动、DT binding、
UART、存储、USB、IOMMU、GPU 等移植所需子系统。完整 Git 对象仍包含 v6.12 提交。

## 当前已经证实的情况

- 历史日志证明 Linux 6.12 曾在原厂设备树下启动，并在约 1.44 秒后因找不到 rootfs
  而发生 `VFS: Unable to mount root fs` panic。
- 同一历史日志显示 UART、SPI、pwrap 等大量节点返回 `-517`，即
  `-EPROBE_DEFER`。
- LK 对重新序列化后的厂商底座设备树存在额外校验。`node` 和大小中性的 `fit`
  实验均失败，设备树注入路线暂时不能作为主线交付方案。
- MT6873 与 MT8192 的时钟编号不同。即使驱动能通过 compatible 绑定，也不能直接假定
  时钟数据等价。
- 主线当前的主要工作是设备树交付、MT6873 clock、pinctrl、power/reset 依赖和后续
  串口、存储、USB、显示、IOMMU、GPU bring-up。

以上是历史实验结果，不代表手机当前仍在运行主线。

## 关键文件

- 主线板级 DT：`mainline/mt6875-atom.dts`
- 仅用于早期启动探针的 DT：`mainline/mt6875-atom-probe.dts`
- 当前主线调查记录：`mainline/FINDINGS-2026-10-21.md`
- MT6873 时钟编号摘录：`analysis/downstream/mt6873-clk.h`
- 厂商底座树：`dumps/20261018-device/vendor-base.dtb`
- 历史主线内核日志：`dumps/20261020-expdb/mainline-clean.log`
- 已知可回退厂商 Linux 镜像：`local-build/boot-p2-clean.img`
- 对应 initramfs：`local-build/initramfs-v22.cpio.gz`
- 原厂内核配置：`local-build/stock-kernel.config`
- CI 主线构建：`ci-repo/.github/workflows/build-mainline.yml`
- CI 设备树注入验证：`ci-repo/.github/workflows/dt-inject.yml`

`boot-p2-clean.img` 的 SHA256：

```text
A0E138406BB2BE5D5F5A2DD19921339E703584154F2765110A5F3B2104786382
```

## 构建与验证

当前已有可用的 `Ubuntu-Build` WSL 2（Ubuntu 24.04.3 LTS），数据文件位于
`D:\wsl\UbuntuBuild\ext4.vhdx`。WSL 内已验证：

- GCC 13.3.0、GNU Make 4.3、DTC 1.7.0、pahole 1.25、CPIO 2.15、Python 3.12.3。
- AOSP 需要的 32 位 multilib 可用。
- Arm GNU Toolchain 13.3.Rel1 位于
  `/opt/atom-toolchains/arm-gnu-toolchain-13.3.rel1-x86_64-aarch64-none-linux-gnu`，
  可正确生成 `ELF64 AArch64` 目标文件。

2026-10-27 用 WSL 内的 `cpp` 和 `dtc` 单独预处理、编译了现有
`mainline/mt6875-atom.dts`，得到 50,118 字节临时 DTB。该结果只证明当前语法和包含
关系可用；文件仍以 MT8192 作为 SoC 描述，并不代表 MT6873 硬件已验证。

Windows 上的稀疏源码通过 `/mnt/d/820Linux` 访问，只适合检索。完整 Kbuild 应使用
WSL 原生文件系统中的完整 Linux v6.12 源码树。现有 GitHub Actions 工作流继续保留为
可重复的远程构建路径。

基本检查：

```powershell
git -C D:\820Linux\ci-repo status --short
git -C D:\820Linux\linux-mainline status --short
git -C D:\820Linux\kernelsrc status --short
rg -n "mediatek,mt6873|mediatek,mt8192" D:\820Linux\mainline
```

在完整 Linux 环境下可执行：

```bash
cd /mnt/d/820Linux/linux-mainline
make defconfig
make -j"$(nproc)" dtbs_check
```

具体 `ARCH`、`CROSS_COMPILE`、目标配置和编译命令必须在核对当前源码后确定。设备树语法
通过、镜像生成、内核启动和外设 probe 成功是不同层级的验证。

## 设备与安全

- 上次检查时 Windows 提供 `COM1` 和 `COM6`，其中 `COM6` 是 USB 串口设备。
- 当时 ADB 和 fastboot 都没有枚举到设备，当前连接状态需要重新检查。
- 串口工具默认端口已改为 `COM6`：`tools/serial.ps1`。
- 不擅自刷写 `boot`、`recovery`、`dtbo`、`misc` 或其他分区。
- 不修改 Bootloader，不擦除用户数据，不伪造启动或编译结果。

## 下一步

1. 当前设备未连接，不执行 ADB、fastboot、串口控制台或刷写操作；连接后再确认设备
   当前处于 Android、fastboot、厂商 Linux 还是其他状态。
2. 在 `linux-mainline` 中核对 Mediatek 串口、clock、pinctrl、PMIC、存储和 USB 的
   现有实现及 binding。
3. 在当前 DTS 明确标记为 MT8192 参考的前提下，提取厂商 MT6873 节点属性和上游驱动
   需求之间的差异；不得把根节点兼容字符串单独改成 MT6873 后就视为硬件已支持。
4. 先实现一个最小、可审查的 MT6873 platform-support 改动。
5. 通过 CI 编译或配置好的 WSL 环境验证，再讨论是否允许上机测试。

本文件是当前工作区的独立交接入口，不再依赖旧 DSH 工具链或外部会话记忆。
