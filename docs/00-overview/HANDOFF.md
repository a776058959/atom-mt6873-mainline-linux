# 红米10X 5G（atom / MT6873-MT6875）主线 Linux — 整理接续版

> 2026-11-30 状态更新：本文件主体是 2026-11-19 的历史接续入口，其中“v6.18.59
> 尚未上机验证”等结论已经过期。当前事实、里程碑和下一步以
> `mainline/PROJECT-STATUS.md` 为准；截至本更新，V89 已完成 systemd 基础探针，
> MT6875T GPU 前置时钟/电源链路已通过 DT Check，完整构建仍在进行。

> 整理日期：2026-11-19
> 这份文档把散落在 FINDINGS / NEXT-SESSION / 踩坑总表 / codex 会话里的结论收拢成一份入口。
> 先读这份，再按需翻原始文档。所有"已证实"都是历史实测，手机当前状态未知。

---

## 一句话现状

**主线 Linux 6.12 已经成功启动过**——内核完整初始化到 1.44 秒，
只在挂载 rootfs 时 panic。卡点不在"能不能开机"，而在
`设备树怎么送进去` + `mt6873 的 clk/pinctrl 驱动缺失` 这两件事。
后来基线切到 v6.18.59，已编译出 Image.gz，但**尚未上机验证**。

---

## 已证实的关键事实（别再重复验证）

1. **主线能起来**：6.12 在原厂设备树下跑到 `VFS: Unable to mount root fs` panic。
   日志：`dumps/20261020-expdb/mainline-clean.log`，1.44s，`Hardware name: MT6875 (DT)`，
   内存 `4654540K/6291456K`。
2. **黑匣子 = expdb 分区**，不是 `/sys/fs/pstore`（后者恒空）。LK/AEE 每次开机把
   ramoops + RAM console 整块搬进 expdb 再清空。读法见踩坑总表/FINDINGS。
3. **LK 把 boot.img 里的 DT 当底座，dtbo 分区当 overlay 叠上去**。两者都要有
   `__symbols__`，否则 `ufdt_overlay_do_fixups` 失败 → `fdt_bootargs` ASSERT →
   LK 自己崩（`androidboot.bootreason=lk_crash`），主线根本没被启动。
4. **改设备树这条路走过弯路但没死**：LK 拒绝任何被 dtc 重新序列化后与原厂字节不同的
   底座 dtb。但"以厂商树为底座做加法"（保留原字符串 + 加 compatible/clock 桩）的
   注入流水线**已在 GitHub Actions 跑通**，产物 `injected.dtb` / `injected-table.bin`
   已生成（关键：重编时**不加 `-@`**，让反编译出的 `__symbols__` 原样保留）。
5. **48 个外设 `-517`（EPROBE_DEFER）** 的根因：原厂树节点用 `mediatek,mt6873-*`，
   主线驱动只有 `mediatek,mt8192-*`；MT6873 与 MT8192 同代同族但时钟编号不同，
   compatible 对上 != 寄存器等价。
6. **UART 的 defer** 已定位到 `infracfg_ao` 的 bus clock provider 缺失
   （详见 `mainline/UART-CLOCK-PROVIDER-FINDINGS.md`）；已有
   `mainline/patches/0001-clk-mediatek-add-mt6873-uart-clock-providers*.patch`
   两个补丁（v6.12 版 + v6.18 版），**未上机验证**。
7. **主线没有 MT6635(connsys) WiFi 驱动**；厂商线上 WiFi 被 DEVAPC/ATF 在
   `0x11c08064` 拦死。WiFi 两条线都不通，不要在这上面耗时间。
8. 厂商 4.14 线已跑通 Arch Linux：boot=原厂安卓 / recovery=Linux / misc=BCB，
   cust ext4 chroot，systemd 261.2 能起，串口零丢字。这条是**安全网**。

---

## 下一步（按优先级，第一次回来照这个走）

### 0. 先确认物理状态
设备当前在哪个状态（Android / fastboot / 厂商 Linux / 断电）未知。
`COM6` 是 USB 串口。ADB/fastboot 上次都没枚举到。先连上再判断，
不要假设它还在跑主线 panic 循环。

### 1. 上机验证 DT 注入流水线（最高价值，产物已就绪）
用 `local-build/injected-dt-table.bin` 打包一个 boot 镜像：
```sh
py -3 tools/pack_boot.py --kernel <v6.18.59 Image.gz> \
  --ramdisk local-build/initramfs-v22.cpio.gz \
  --dtb local-build/injected-dt-table.bin \
  --cmdline '<之前的 quiet 参数>' --output local-build/boot-mainline-injdt2.img
```
boot=主线 / recovery=厂商 Linux / misc 干净 → 重启 → 音量上+电源回厂商 → dump expdb。
**期望**：`11002000.serial` 不再 -517；出现 `ttyS0 at MMIO`；内存 ~4.4G/6G。
注意：注入 v1 的 msdc 别名已修正为 `mediatek,mt8183-mmc`（不是 mt8192），
且删了 `vmmc-supply`/`vcore-supply`，这两处别退回旧值。

### 2. 若串口仍 defer：上 UART clock 补丁 + 兼容别名
`mainline/patches/` 里两个补丁挑对应内核版本的。配合给主线 mt8192 系列
clk/pinctrl/mtk-sd/mtu3 驱动的 of_match 加 `mediatek,mt6873-*` 别名
（这一步与 DT 注入互补，可一起上）。

### 3. 能出串口后，按里程碑推进
串口 → eMMC/UFS 挂 rootfs → USB gadget → 显示/触控 → IOMMU/GPU。
每一步都是独立层级，别跳。

### 4. U-Boot / 代理引导器（备用，不是最优先）
它能解决"DTB 来源"死结，但不解决 compatible 匹配；且自身要做 MTK 适配。
零风险但工作量大。只有上面第 1-2 步确认驱动侧就绪、仍卡在 LK 取树时才上。
参考：`msm8916-mainline/lk2nd` issue #436（Adapting For MTK）、`linux-mediatek/edk2-mtk`。

---

## 关键资产位置（都在 D:\820Linux）

| 用途 | 路径 |
|---|---|
| 主线源码 v6.12（稀疏） | `linux-mainline/` |
| 厂商 4.14 源码 | `kernelsrc/` |
| 最新 v6.18.59 编译 | `local-build/v6.18.59-20261028/` |
| 已编译 Image.gz | 同上目录内 |
| 注入产物 | `local-build/injected-dt-table.bin`、`injected.dts` |
| UART clock 补丁 | `mainline/patches/0001-*.patch`（v6.12 / v6.18 两版） |
| 主板级 DT | `mainline/mt6875-atom.dts`、`mt6875-atom-probe.dts` |
| 安全网镜像 | `local-build/boot-p2-clean.img`（sha256 A0E13840…），`initramfs-v22.cpio.gz` |
| 历史主线日志 | `dumps/20261020-expdb/mainline-clean.log` |
| LK 崩溃日志 | FINDINGS 里 01:20 段（lk_crash 原文） |
| 注入流水线 | `ci-repo/tools/inject_dt.py` + workflow `dt-inject.yml` |
| 完整踩坑索引 | `内核移植踩坑总表.md`（24 条，按症状→根因→做法） |
| 项目 Skill | `.agents/skills/mt6873-mainline-porting/SKILL.md` |

**旧项目** `D:\tj820\kernel-port` 完整保留（含 8.19GB ROM、历史镜像），需要时去那里取。
不要为了"复制完整"再批量搬大文件。

---

## 安全红线（踩过坑换来的）

- 不写 `boot` 分区做实验——boot 永远保留原厂安卓。实验只动 recovery + misc。
- misc 里 BCB 会残留导致无限进 recovery；init 里尽早清 misc 自愈。
- Windows 塞进 initramfs 的 shell 脚本必须 0 个 `\r`（CRLF 会让 init 秒重启且无串口输出）。
- LUN0 只有 64MB，cp 镜像后必须 `ls -l` 校验字节数，否则静默截断。
- 任何刷分区前先导出原镜像备份；救援流程先演练（SP Flash + AuthBypass 只刷 misc）。
- RNDIS 在 Windows 恒代码 10，别再试；用 CDC-ACM。
- 厂商内核的 `os_desc` 会 panic，别碰。
- 一次只改一个变量；判据看状态（如 UDC state==configured）不看动作成功。

---

## 环境

- WSL `Ubuntu-Build`（Ubuntu 24.04.3），VHDX 在 `D:\wsl\UbuntuBuild\ext4.vhdx`。
- 工具链 `/opt/atom-toolchains/arm-gnu-toolchain-13.3.rel1-...`，GCC 13 / dtc 1.7 / pahole / cpio 齐。
- Windows 稀疏源码通过 `/mnt/d/820Linux` 只适合检索；完整 Kbuild 用 WSL 原生文件系统。
- GitHub Actions `build-mainline.yml` / `dt-inject.yml` 是可重复的远程构建路径。

---

## 恢复到安卓（兜底）

在厂商 Linux 的 recovery 里：
```sh
dd if=/root/boot-android-backup.img of=/dev/block/by-name/boot bs=1M && sync
```
sha256 应为 `c846d235aaf542516173637b400a0b3404095bae7653f5ab59c96e7c65c18868`。

---

## 这次整理新增的背景（2026-11-19 会话）

- 看了 AOCI 索引视频：它是给应用层/业务系统做代码认知索引的，
  规模上限约 70 万行，对内核主线移植帮助有限，不建议用。
- 别人"适配天玑1100/8100 容易"的真相：MT6891/6893/6895 是 2021 年后的 A78 芯片，
  有同代项目可 fork（MT6891-Mainline 默认分支就是 `7.3.3-mt6893-xiaomi-chopin`，
  本质是天玑1200 的内核）。不是 AI 变强，是有人把脏活做完了。
- MT6768（比 820 更低端）已有完整主线案例：主线 6.18 + Debian 13 + Phosh，
  用 U-Boot 二阶段引导、从 lk 的 FDT 读内存布局。方法论可借鉴。
- **结论**：820 不是芯片不行，是起点问题 + 当时信息和能力限制。
  现在有同代参考（MT8192）+ 已跑通的 DT 注入流水线，值得继续。
