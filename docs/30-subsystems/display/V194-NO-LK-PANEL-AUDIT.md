# V194：无 LK Panel 初始化可行性审计

日期：2026-12-03  
状态：只读审计完成；kexec/U-Boot/无 LK 冷启动暂缓，记录为待实现

## 结论

当前启动链没有发现可以跳过 LK panel 初始化的 bootarg、环境变量或
设备树开关。只要 LK 正常进入显示初始化路径，它就会：

```text
mt_disp_drv_init()
  -> primary_display_init()
    -> disp_lcm_probe()
    -> disp_lcm_init()
      -> lcm_drv->init_power()
      -> lcm_drv->init()
```

atom 对应的 LK panel 驱动是 `s68fc01_fhdp_vdo_samsung_aod`，
`lcm_init()` 会执行 reset 和完整 init table。`LCM_name`/`plcm_name`
只用于选择 panel，不是跳过 panel 初始化的开关。

因此，要验证真正的“无 LK panel 初始化”，必须至少满足以下之一：

1. 修改 LK，跳过 `disp_lcm_init()` 或把 panel 的 `init` 置空；
2. 用另一个 bootloader 替换/绕过 LK；
3. 用 kexec 启动第二个 Linux 内核，并在第一个内核里先把 panel
   真正断电，再由第二个内核独立初始化。

前两种风险明显高于当前阶段；kexec 是更合适的下一小步，但它仍然
不是无 LK 冷启动。

## LK 源码证据

审计使用的 LK 树：

`D:\tj820\kernel-port\tmp\lk2src`

这是相关 MTK LK 树，不是设备原厂 LK 的逐字节副本；但本地 `lk.img`
中的 `s6e8fc01_lcm_drv`、`s68fc01`、`lcm_init` 和 `lcm_init_power`
字符串与这套实现一致，可作为启动路径证据。

关键位置：

| 文件 | 行 | 事实 |
|---|---:|---|
| `platform/mediatek/mt6873/disp/mt_disp_drv.c` | 360 | `primary_display_init(NULL, fdt)` 无条件调用 |
| `platform/mediatek/mt6873/disp/primary_display.c` | 530-627 | 初始化显示路径后调用 `disp_lcm_init()` |
| `platform/mediatek/mt6873/disp/disp_lcm.c` | 1258-1280 | `disp_lcm_init()` 调用 `init_power` 和 `init` |
| `dev/lcm/s68fc01_fhdp_vdo_samsung_aod/s68fc01_fhdp_vdo_samsung_aod.c` | 294-305 | `lcm_init_power()` 为空 |
| 同上 | 338-391 | `lcm_init()` reset 并发送 init table |
| 同上 | 421-438 | `lcm_suspend()`/`lcm_resume()` 实际为空，代码在 `#if 0` 内 |
| 同上 | 633-649 | `LCM_DRIVER` 绑定 `.init`、`.init_power` 等回调 |

没有发现 `skip_lcm`、`no_panel`、`LCM_name=NONE` 之类的跳过逻辑。
`LCM_name`/`plcm_name` 只在 `disp_lcm_probe()` 中用于选择驱动。

## kexec 可行性

v6.18.59 上游 arm64 `defconfig` 包含：

```text
CONFIG_KEXEC=y
CONFIG_KEXEC_FILE=y
CONFIG_CRASH_DUMP=y
CONFIG_RANDOMIZE_BASE=y
```

没有看到 `CONFIG_KEXEC_SIG` 强制签名项；当前启动命令行已经带
`nokaslr`。因此从内核配置层面看，kexec 具备基本条件。

当前 V192 initramfs 的 665 个条目中没有 `kexec`、`kexec-tools`
或 EFI 工具，实际测试前需要加入静态 AArch64 `kexec` 二进制。已从
V192 `Image.gz` 的 embedded config 核对实际构建配置：

```text
CONFIG_IKCONFIG=y
CONFIG_IKCONFIG_PROC=y
CONFIG_KEXEC_CORE=y
CONFIG_KEXEC=y
CONFIG_KEXEC_FILE=y
# CONFIG_KEXEC_SIG is not set
CONFIG_CRASH_DUMP=y
```

因此内核侧 kexec 支持已经确认；仍缺的是 initramfs 内的静态
`kexec` 用户态工具和实际 load/execute 测试。

kexec 测试的正确边界：

1. 第一个内核先把 panel 真正 `unprepare`/断电；
2. 不在两次内核之间运行 LK；
3. kexec 启动同一个主线内核和 DTB；
4. 第二个内核重新执行 `prepare`、完整 init table、DCS 和显示。

这能证明第二个内核不依赖 LK 的 panel 初始化，但第一个内核仍然是
LK 启动的，所以不是“无 LK 冷启动”。

## U-Boot / UEFI 路线

已有调查见：

`D:\820Linux\ci-repo-ufs-ci\mainline\SECONDARY-BOOTLOADER-FEASIBILITY-2026-11-24.md`

结论仍然是：

- lk2nd 是 Qualcomm LK，不能直接用于 MT6873；
- 上游 U-Boot 没有 MT6873/MT8192 机器目标，需要真实板级移植；
- U-Boot/EDK2 作为 LK 的 chain-load payload 时，第一次跳转前仍会
  经过原厂 LK 的 `primary_display_init()`；
- 除非 U-Boot 自己重新断电并初始化 panel，否则它不能自动消除
  LK panel 预初始化。

因此 U-Boot/UEFI 是中长期路线，不是当前一周内可完成的验证。

## 外部公开资料核对

外部资料中最接近本项目的不是 MT6878 仓库列表，而是 MT6768 /
Redmi 9（lancelot）的 LK → U-Boot → Linux 6.18 实例。其 README
已经公开了可复核的实际结果和失败记录：

- 原厂 LK 加载 gzip 后的 U-Boot payload；kernel slot 必须是 gzip，
  否则 LK 解压器先崩溃。
- boot image 的 `ramdisk_size` 不能为 0；缺少 AVB footer 也会导致
  `lk_crash`。
- U-Boot 可以完全不用存储驱动：把真正的 Linux `Image` 和 DTB 放在
  LK 已加载的 ramdisk RAM 区域，用 `booti` 启动；`booti` relocation
  会覆盖 DTB，所以要先 `cp.b` 到安全地址。
- 该设备的 LK 留下 18 个 reserved-memory 区域，其中包含 TEE、ATF、
  modem/CCCI、framebuffer、ram console 和 pstore；不能只声明总 RAM。
- 该案例通过 `CONFIG_SAVE_PREV_BL_FDT_ADDR` 读取 LK 留下的 FDT，
  再复制 memory/reserved-memory，避免手工抄地址。
- U-Boot 的 `serial_memlog` 写入 Linux ramoops 的同一缓冲区，因此
  没有 UART 也能从下一次启动的 `/sys/fs/pstore` 读 U-Boot 日志。
- 测试循环不写 BCB，flash recovery 后一次性启动；失败由 watchdog
  回到已知可启动的 `boot`。

这些是 Redmi 9 的实测事实，不能直接套到 atom：

- 18 个保留区和地址不能复用；
- atom 的 LK 是否同样要求 gzip、非空 ramdisk、AVB footer，需要单独
  实验确认；
- atom 的 U-Boot 仍需要 MT6873 时钟、pinctrl、PMIC、UFS、DSI/panel
  等板级支持。

MT6878-Mainline 同时公开 U-Boot、EDK2、TF-A 和 `lplk`，适合作为
组件组织参考；没有公开证据表明这些代码已在 MT6873/MT6875 上启动。
`linux-mediatek/edk2-mtk` 已归档，支持设备列表中也没有 atom。
lk2nd 是 Qualcomm CAF LK 的深度分支；其 Issue #436 明确建议 MTK
设备基于 MTK BSP LK 做专用二级启动器，或直接采用 U-Boot，而不是
把 Qualcomm lk2nd 当通用底座。

对当前项目最有价值的结论是：MT6768 案例证明了“原厂 LK 仍先初始化
硬件，U-Boot 作为第二阶段接管 Linux”的可行性，但它没有消除 LK 的
panel 初始化。若要在 atom 上验证无 LK panel 初始化，U-Boot 必须
自己断电并重新初始化 panel，或者最终替换 LK；这与本审计前面的结论
一致。

## 对另一份 MT6873 Bootloader 调研的核对

另一份资料提出“U-Boot 伪装成 LK 镜像直接刷入 lk 分区”和
“二进制 patch 原厂 LK 的 `lcm_init`/`primary_display_init`”两条
路线。方向可以作为后续调查线索，但其中若干细节必须用本地证据
校正，不能直接执行：

- 本地 `lk.img` 的头部确实是 MTK `0x58881688` magic，前 512 字节
  是 MTK header；这一点与资料一致。但本地前 512 字节里没有
  `0x4c000000`、`0x4c400000` 或 `0x41e00000` 的直接字面量，
  不能把“头部包含加载基址”当成已确认事实。
- 资料猜测 `LK_BASE` 在 `0x4c000000` 或 `0x41e00000` 附近；本地
  `lk.img` 的代码/字面量更支持 **`0x4c400000`** 附近（仍需用
  完整加载器工具确认，不能只凭一个字面量定论）。
- 本地 LK 是 32 位 ARM/Thumb 混合代码，不是纯 AArch64。资料给出的
  ARM32 `BX LR` 编码 `1e ff 2f e1` 和 AArch64 `RET` 编码
  `c0 03 5f d6` 本身正确，但 **Thumb 函数的 `BX LR` 是 `70 47`**；
  如果实际目标函数是 Thumb，套用 ARM 编码会破坏指令流。
- LK 源码显示 `mt_disp_drv.c` 无条件调用 `primary_display_init()`，
  `disp_lcm_init()` 再调用 panel 的 `init_power`/`init`；这与
  “直接 patch 掉 panel 初始化”在逻辑上可行，但必须先确认目标函数
  地址、ARM/Thumb 模式、调用者以及是否有校验和。
- 资料称 MT6878/MT6789 的 U-Boot 已直接替换 `lk` 分区，并称
  MT6885 与 MT6873 的时钟/PMIC/DISP “几乎完全相同”；这些说法
  目前没有本地 MT6873 实机证据，不能作为 atom 的硬件事实。MT6873
  与 MT6875/MT6878/MT6885 的时钟、PMIC、显示寄存器仍应逐项核对。
- “U-Boot 不配置 DISP/SimpleFB”确实能让 U-Boot 自身不初始化
  panel，但只有在 **U-Boot 直接取代 LK、由 Preloader/ATF 加载**
  时才可能绕开 LK 的 panel init；如果 U-Boot 仍由 LK chain-load，
  LK 已经先初始化了 panel，这个前提不成立。

因此，这份资料支持“把 U-Boot 替换 LK”列为中长期候选，但不支持
现在直接改 `lk` 分区或照抄某个 SoC 的 U-Boot 配置。当前仍应先做
kexec 低风险验证，并保留原厂 LK/分区备份和 BROM 救砖路径。

## 若恢复该项的技术顺序

以下顺序只在以后决定重新推进无 LK 冷启动时适用；当前已按下一节
“当前决策”暂缓。

1. **V194A（只读/构建检查）**：确认最终内核 `.config` 的
   `CONFIG_KEXEC=y`、`CONFIG_KEXEC_FILE=y`，准备静态 `kexec`。
2. **V194B（受控 kexec）**：增加一个最小 panel power-off 调试入口，
   先 unprepare panel，再 kexec 同一内核/DTB；验证第二个内核的
   `prepare`、DCS 和实际显示。
3. **V194C（可选，高风险）**：只在 kexec 不足以证明目标时，才考虑
   修改 LK 的 `disp_lcm_init()` 或 panel `init`，并保留 BROM 救砖
   路径和完整分区备份。

## 当前决策

2026-12-03 决定暂缓 V194B/V194C，不把“第二个内核验证”作为近期
工作项：

- LK 当前仍能正常启动，V192 已证明 Linux 能在 LK 首次启动后完成
  真实 panel 断电/重初始化和动画恢复；
- 真正的无 LK 冷启动在日常使用中很少发生；
- kexec 只能验证第二个内核，不是无 LK 冷启动，投入产出比暂时不高；
- 直接改 LK 或替换 U-Boot 风险高，需要单独的认证/BROM/分区恢复
  评估。

以下条件出现时再恢复该项：

- 需要验证完全冷启动 panel 初始化；
- 决定用 kexec 做快速迭代或 kdump；
- 开始替换 LK、U-Boot、EDK2 或 kexec 启动链；
- 需要证明 Linux 不依赖 LK 的 panel 预初始化。

## 如果以后切换二级引导

当前 Linux 侧工作大部分可以保留，但启动链相关部分需要重新核对：

| 类别 | 影响 |
|---|---|
| Linux 驱动、DTS 硬件节点、GPU/显示、IOMMU/DMA、PM、充电等 | 基本保留；这些是内核和硬件描述层的工作 |
| Weston、Mesa/Panfrost、systemd、rootfs、测试工具 | 基本保留；只要新启动链能正确加载同一内核、DTB、initramfs 和 rootfs |
| panel 初始化 | V192 已证明 Linux 能从断电状态重初始化，风险较低；但仍需在新启动链下复测冷启动 |
| memory / reserved-memory | **重点重做**。当前 DTS 可能依赖 LK 的 mblock/FDT fixup；U-Boot/EDK2 不会自动复制这些保留区 |
| DTB 注入、vendor dtbo、LK 的 `set_fdt()` | 需要替换或重新实现；新启动链必须提供自包含的 DTB 和正确 cmdline |
| ramoops/pstore、U-Boot 日志 | 地址和写入者可能变化；需要重新规划，避免覆盖 Linux console |
| boot/recovery/BCB/AVB、LK 头部和加载地址 | 需要按新 bootloader 重新打包、验证和恢复 |
| clock/power handoff、`clk_ignore_unused`/`pd_ignore_unused` | 需要重新确认；新 bootloader 留下的时钟/电源状态可能不同 |

最大的风险不是驱动，而是 **memory/reserved-memory 和 DTB 是否自包含**。
如果未来切到 U-Boot/EDK2，必须先把当前 LK 注入的内存布局、保留区、
cmdline 和分区假设完整审计出来，不能假设现有 DTS 已经独立完整。

## 本轮未做

- 未修改 LK、boot、misc、dtbo 或 recovery。
- 未运行 kexec。
- 未把 U-Boot/UEFI 镜像写入设备。
- 未把“第二个内核能初始化 panel”当作“无 LK 冷启动已通过”。
