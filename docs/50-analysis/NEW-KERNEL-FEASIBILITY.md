# 红米 10X 5G（MT6875 / 天玑 820）适配新内核可行性分析

> 2026-11-30 状态提示：本文的“主线不可行”结论是 2026-10-19 的早期判断，
> 已被后续实际移植推翻。主线 v6.12/v6.18.59 已实机启动，UFS、USB、
> DRM/显示和多个 clock/power/IOMMU 路径已有硬件验证。当前状态以
> `mainline/PROJECT-STATUS.md` 为准。

日期：2026-10-19
结论先行：**新内核（主线 6.x）不可行，且不必要。** 真正的拦路虎只有一处，而且可以在现有 4.14 内核上补掉。

---

## 一、主线内核：这颗 SoC 完全没有支持

直接查主线源码 `arch/arm64/boot/dts/mediatek/`（2026-10 的 master），SoC 级设备树一共这些：

```
mt6755  mt6779  mt6795  mt6797  mt7622  mt8167  mt8173  mt8183
mt8186  mt8188  mt8192  mt8195  mt8365  mt8370  mt8516
```

**没有 mt6873、mt6875、mt6853、mt6833。**

值得注意的是 `mt6359.dtsi`（这颗芯片实际使用的 PMIC）**在主线里是有的**——说明零散部件（PMIC、SPMI 控制器、devapc、irqchip）历史上都进过主线：

- [Add SPMI support for Mediatek MT6873/8192 SoC IC（v5 补丁）](https://lkml.iu.edu/hypermail/linux/kernel/2012.2/05267.html)
- [Add MediaTek MT6873 devapc driver](https://lkml.iu.edu/hypermail/linux/kernel/2006.2/05742.html)

但 **SoC 本体的设备树从未落地**。原因是联发科同期把主线化精力放在了 Chromebook 那条线（mt8183 / mt8192 / mt8195），手机线（mt68xx）基本只做安卓 BSP。

### 要在主线里"从零加一颗 SoC"意味着什么

不是写一个 dts 就完事，需要补齐整条平台支撑链：

| 子系统 | 内容 |
|---|---|
| 时钟 / 电源域 | clk-mt6873、scpsys 电源域、mtcmos |
| 引脚控制 | pinctrl-mt6873（几百个 pin 的定义） |
| 中断 | sysirq / cirq |
| 互联总线 | 各类 QoS、SMI、m4u（IOMMU） |
| 存储 | UFS（这颗用的是 UFS，不是 eMMC） |
| 显示 | mtk-drm 的 DSI/DP_INTF 通路 |
| USB | mtu3 控制器的 SoC 适配 |
| 音频 / 传感器 / 充电 | 各自的 glue 层 |

**量级：有经验的 MTK 内核开发者投入数月**，而且调制解调器、摄像头、指纹这些永远不会有主线驱动（厂商闭源）。所以"跑个能打电话的主线系统"是不存在的目标。

---

## 二、厂商内核：也不存在更新版本

有人会想"那我用厂商的 4.19 / 5.4 / 5.10 内核不就行了"。查证结果：

**Planet Computers 的 Astro Slide 是同一颗 MT6873**，而且那是一家专门做 Linux 手机的厂商（Gemini PDA、Cosmo Communicator 都是他们）。他们的内核仓库
[planet-community/android_kernel_planetcom_mt6873](https://github.com/planet-community/android_kernel_planetcom_mt6873)
里 `Makefile` 写的是：

```
VERSION = 4
PATCHLEVEL = 14
SUBLEVEL = 186
```

**和我们手里的一模一样。** 连最有可能推新内核的厂商都没有 5.x 版本。

另外 [mt6873-dev/android_device_xiaomi_atom](https://github.com/mt6873-dev/android_device_xiaomi_atom) 是这台机器的 AOSP 设备树仓库，我们编译内核用的就是这个组织的内核源码，同样是 4.14。

**结论：这颗 SoC 生态上就只有 4.14 一条路。** 换内核不是"难"，是"没有可换的目标"。

---

## 三、我们真正需要新内核的理由，其实只有一条

回顾一下为什么要折腾新内核——不是因为 4.14 性能差，而是因为**现代 systemd 跑不起来**。而这条拦路虎的具体形态是：

```
systemd[1]: Failed to determine whether /proc is a mount point: Protocol driver not attached
systemd[1]: Freezing execution.
```

`Protocol driver not attached` 是 `ENODEV`，来自 `name_to_handle_at()`。systemd 判断"某路径是不是挂载点"的流程是：

1. 先用 `statx()` 取 `STATX_ATTR_MOUNT_ROOT` 属性（**5.8 内核才有**）——4.14 上取不到；
2. 回退到 `name_to_handle_at()`——procfs/sysfs 没有 `export_operations`，直接返回 `ENODEV`；
3. 两条路都断了，systemd 认为无法判断，直接冻结。

**关键点：`STATX_ATTR_MOUNT_ROOT` 是个极小的特性。** 它的实现就是"如果这个 dentry 是它所在挂载的根，就在 statx 结果里置一个位"。在 4.14 上回移大概只需要：

- 定义 `STATX_ATTR_MOUNT_ROOT`（`include/uapi/linux/stat.h`）
- 在 `vfs_getattr()` / `statx` 的填充路径里加一句：
  `if (path->dentry == path->mnt->mnt_root) attr->attributes |= STATX_ATTR_MOUNT_ROOT;`
- 在 `attributes_mask` 里声明支持这一位

**这大概几十行改动，加进我们已有的 CI 内核配置流程里毫无压力。** 补上之后，systemd 的第 1 步就能成功，永远不会走到那个会返回 ENODEV 的回退分支——**systemd 261（Arch 当前版本）就能直接跑起来**，连降级都不需要。

这条路径比"换内核"现实一百倍。

---

## 四、4.14 上其余限制的现状与对策

| 能力 | 4.14 现状 | 对策 |
|---|---|---|
| systemd | 缺 statx 挂载根属性 → 冻结 | **回移 `STATX_ATTR_MOUNT_ROOT`（首选）**；或降级到 247 那一档 |
| 屏幕文本控制台 | **已跑通**（fbcon，实测 `Console: switching to colour frame buffer device 135x150`） | 无需处理 |
| 存储 / 文件系统 | ext4 / FAT / squashfs / overlay / loop 都可用 | 无需处理 |
| USB 网络与串口 | **已跑通**（CDC-ACM 串口 + RNDIS + 大容量存储） | 无需处理 |
| DRM / 显示 | 厂商 `mtk_drm` 完整可用：atomic、dumb buffer、universal planes、modifiers、3 CRTC / 2 connector 全部实测通过 | 可做软件渲染合成器（Weston `--use-pixman`、wlroots `WLR_RENDERER=pixman`） |
| GPU 硬件加速 | Mali-G57 是 Valhall，panfrost 只进主线（5.20+），4.14 的厂商内核没有；厂商 blob 只认 Android Gralloc，没有 GBM/dmabuf | **软件渲染**，或维持现状；这是 4.14 的硬限制，无解 |
| 网络（pacman 的前提） | WiFi 驱动 `wlan_drv_gen4m.ko` 与我们的内核 vermagic 匹配，可 insmod，但需补固件/nvram | 可做，是下一步的现实目标 |

---

## 五、建议的推进顺序

1. **先解决 systemd**：往 CI 内核里加 `STATX_ATTR_MOUNT_ROOT` 回移补丁，用现有 Arch 的 systemd 261 直接验证。这一步成功就彻底绕开了"降级 systemd"和"换内核"两条麻烦路。
2. **若第 1 步受阻**：再走已备好的 systemd 247（Debian bullseye 那版，文件已解出待传）。
3. **联网**：把 WiFi 固件/nvram 补上，让 pacman 能用——这才是"完整 Arch"的实质门槛。
4. **图形界面**：在 DRM 可用、GPU 不可用的前提下，走软件渲染合成器；不追求 3D 加速。

---

## 六、一句话总结

**换新内核：不可行**——主线没有这颗 SoC，厂商也没有比 4.14 更新的树，同 SoC 的 Linux 厂商设备同样停在 4.14.186。

**但没必要换**——挡在 systemd 前面的只是一条 5.8 才加入的 statx 属性，回移几十行就能解决，而这正是我们唯一真正需要"新内核"的地方。
