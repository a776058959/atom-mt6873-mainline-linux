# atom（红米10X 5G / MT6875）· 功能分析与行动清单

> 2026-11-30 状态提示：本文是 2026-10-20 的厂商 4.14/Arch 历史分析，
> 不是当前主线移植状态。当前事实、里程碑和下一步以
> `mainline/PROJECT-STATUS.md` 为准；主线已完成 UFS、USB、显示和 V89
> 用户态基础验证，并正在验证 MT6875T GPU 前置电源/时钟拓扑。

> 写于 2026-10-20。基于本机实测日志与厂商内核源码。标注了哪些是**实测确认**、哪些是**推断待验证**。

---

## 一、总览：要成为"完整的 Arch"还缺什么

| 能力 | 状态 | 卡点 |
|---|---|---|
| 启动进 Arch | 已完成 | — |
| 串口控制台 | 已完成 | — |
| 屏幕出字（fbcon） | 已完成 | — |
| 图形界面（软件渲染） | 可行未做 | DRM atomic 已确认可用 |
| WiFi 联网 | 卡住 | connsys MCU 唤醒失败 |
| pacman 装软件 | 未通 | 依赖网络（可走离线包） |
| systemd | 未验证 | statx 补丁已编好，运行时未测 |
| 拔线续航 | 不可用 | 用户态缺充电管理 |
| 音频、摄像头、传感器 | 未涉及 | 本轮不处理 |

**优先级建议**：pacman 可用（离线先通）→ WiFi → systemd → 电池续航。

---

## 二、WiFi（当前主攻方向）

### 已经确认的事实（实测）

- 驱动**编进内核**了：`/proc/kallsyms` 有 596 个 wlan/wifi 符号
- 三个设备节点都已创建：`/dev/wmtdetect`(154)、`/dev/stpwmt`(190)、`/dev/wmtWifi`(479)
- 固件已就位：`/lib/firmware/` 下有 `WIFI_RAM_CODE_soc2_0_3b_1.bin`、`soc2_0_ram_wifi_3b_1_hdr.bin`、`soc2_0_patch_mcu_3b_1_hdr.bin`、`wifi.cfg`、`mt6635_fm_v1_patch.bin`（从手机 `/vendor/firmware` 拷来）
- rom patch 三份下载成功（`soc2_0_ram_bt/wifi/mcu`，EmiOffset 分别 0x110000 / 0x1d0000 / 0x0），日志有 `CONSYS-HW-PWR-ON finish(0)`
- 平台设备存在但**无驱动绑定**：`/sys/bus/platform/devices/18000000.wifi/driver` 不存在，`uevent` 里 `OF_COMPATIBLE_0=mediatek,wifi`
- `mtk_wmtd` 每 2 秒轮询 `stp_dbg_poll_cpupcr`，读回 `CONNSYS cpu:0x0/bus:0x0/dbg_cr1:0x0/dbg_cr2:0x0/EMIaddr:0xbf00`
- 预留内存 `consys-reserve-memory` base `0xbf000000` size `0x400000`（EMIaddr 0xbf00 与之对应，地址映射正确）

### 源码定位结果（实测，读的是厂商树）

文件 `drivers/misc/mediatek/connectivity/common/common_main/core/wmt_core.c`：

- 第 299-306 行是 OPID 表：`WMT_OPID_PWR_ON = opfunc_pwr_on`（即日志里的 OPID(1)）
- 第 1161 行 `opfunc_pwr_on`，**只有三个失败出口**：

```
① 开头检查 gMtkWmtCtx.eDrvStatus[WMTDRV_TYPE_WMT] != DRV_STS_POWER_OFF
   → 打印 "WMT-CORE: already powered on, WMT DRV_STS_[0x%x]"
   → return -1
② iRet = wmt_core_ctrl(WMT_CTRL_HW_PWR_ON, &ctrlPa1, &ctrlPa2) 失败
   → 打印 "WMT-CORE: WMT_CTRL_HW_PWR_ON fail iRet(%d)"
   → return -2
③ iRet = wmt_core_stp_init() 失败
   → 打印 "WMT-CORE: wmt_core_stp_init fail (%d)"
   → 先 stp_deinit、再 opfunc_pwr_off、再重试，最终 return -3
```

**关键**：调用方（`wmt_func.c` 侧）只打笼统的 `OPID(%d) type(%d) fail`，**不含返回码**。所以必须看被调函数自己打的 `WMT-CORE:` 日志才能确定是哪一支。

### 下一步第一件事（手机回来后立刻做）

```sh
dmesg | grep -iE "WMT-CORE|WMT_CTRL|stp_init|HW_PWR_ON" | tail -20
```

三种输出对应三条完全不同的排查路径：

- **看到 "already powered on"** → 状态机残留。查 `wmt_wifi_up` 工具是否重复调用了 pwr_on，或上次异常退出没清 `eDrvStatus`。这条最好修。
- **看到 "WMT_CTRL_HW_PWR_ON fail"** → 硬件上电这步失败。需要读 `wmt_ctrl.c` 里 `WMT_CTRL_HW_PWR_ON` 的实现，看它最终调到 `wmt_ic_soc.c` 的哪个函数、在哪一步返回错误。
- **看到 "wmt_core_stp_init fail"** → 上电成功但 STP 通道没通。查 BTIF 模式的前置条件：`/dev/stpwmt` 打开方式、srh 应答流程、STP 复位握手、`--hif 0x23` 配置是否与固件匹配。

### 待验证的假设

- **【推断】modem 依赖**：dmesg 反复出现 `port ccci_0_200 read data fail when md_state = 0`，说明 modem 从未启动。部分 MTK 设计里 connsys 的时钟/电源由 modem 侧提供。需要在 `wmt_ic_soc.c` 或 `consys` 电源相关代码里找证据。若成立，就要么先拉 modem（复杂），要么找到绕过点。
- **【推断】MCU 启动方式**：rom patch 下载到 EMI 后是否自动执行，还是需要额外写寄存器唤醒。`stp_dbg_poll_cpupcr` 读的寄存器地址在源码里有定义，读到全 0 意味着 MCU 的 PC 没有指向有效代码。

### 已知可用的调试工具

`local-build/wmt_wifi_up`（源码在 CI 仓库 `p2/wmt_wifi_up.c`，当前 v6，`--hif` 默认 0x23）
它按顺序做：打开 `/dev/wmtdetect` → 三步 ioctl（GET_CHIP_ID 0x80047700 → MODULE_CLEANUP 0x80047705 → DO_MODULE_INIT 0x80047704）→ 配置 rom patch 表 → 设 STP 模式 → 打开 `/dev/wmtWifi` → 注册 wlan。

---

## 三、pacman 可用（不依赖 WiFi 的路径）

### 方案：离线包装

**步骤**：
1. 在 PC 上从 `http://mirror.archlinuxarm.org/aarch64/core/` 下载需要的 `.pkg.tar.xz`
2. 用 Python `lzma` 解成 `.tar`（**Android 的 toybox tar 不支持 xz，会报 `tar: exec xz: No such file or directory`**）
3. 推到手机 `/data/local/tmp/`
4. 挂 cust，`tar -xf x.tar -C <挂载点> usr/...`（**tar 内路径没有 `./` 前缀，写 `./usr/bin` 会解不出来**）
5. 或在 Arch 里用 `pacman -U` 装（需要包里带 `.PKGINFO`，tar 解出来就有）

**已下好备用的包**：`tmp/wifi-pkgs/` 下有 `iw`、`wpa_supplicant`（都已在手机上 `/usr/bin`）

**建议下一步下载**：`pacman-mirrorlist`、`archlinuxarm-keyring`、`base-devel` 的核心部分、`dhcpcd`、`nano`、`git`、`python`。

### 更彻底的方案：本地仓库

把下载好的包放在 U 盘盘符对应目录，在 Arch 里配一个 `file://` 本地仓库，`pacman -Sy` 就能用依赖解析。这样后续装软件不用一个个手动 `-U`。

---

## 四、拔线立刻断电

### 现象与性质

插线正常，一拔线直接断电关机（不是重启）。偶尔又不关，像时序竞争。

**这不是驱动缺失**：`CONFIG_MT6360_PMU_CHARGER=y`、`CONFIG_MTK_CHARGER=y`、`CONFIG_MTK_CHARGER_BOMB=y`、`CONFIG_MTK_EXTERNAL_CHARGER_TYPE_DETECT=y`、`CONFIG_MTK_GAUGE_VERSION=30` 全都在。

**Android 侧的关键证据**（pstore 日志）：
```
[charger_thread]get real type by xmusb350.
[xmusb350] xmusb350_get_charger_type: charger type is [0x03]
[charger_thread]pval.intval = 3, val->intval = 4
[charger_thread]mt6360_pmu_chg mt6360_pmu_chg.2.auto: mt6360_run_aicc: mivr stat not act
[charger_thread]uA: 500000
[charger_thread]mt6360_pmu_chg mt6360_pmu_chg.2.auto: mt6360_set_cv: cv = 4450000
```

**`charger_thread` 是个用户态守护进程**，Android 靠它做：识别充电器类型（xmusb350 是外部充电器检测芯片）、设置输入限流（500mA）、设置充电电压（4.45V）、跑 AICR/AICC 算法。我们的 Arch 里没有这个进程。

### 排查步骤

```sh
ls /sys/class/power_supply/                      # 应该有 battery / usb / charger / ac 之类
cat /sys/class/power_supply/*/uevent             # 看各节点的 capacity/status/voltage_now/current_now
```
- 插线时拔线时各读一次，对比 `status` 是否从 `Charging` 变 `Discharging`
- 如果 `battery/status` 一直是 `Unknown` 或 `Not charging`，说明 VBAT 检测路径没走通
- 如果根本没有 `battery` 节点，说明 gauge 驱动没 probe 成功，去看 `dmesg | grep -i gauge`

### 可能的解法（按代价排序）

1. **写个最小 shell 守护**：周期读 `/sys/class/power_supply/battery/capacity`，必要时往 `/sys/class/power_supply/battery/...` 写值。前提是内核暴露了可写的 power path 节点。
2. **查 MT6360 驱动的 probe**：`drivers/power/supply/mt6360_pmu_chg.c`（或厂商树对应路径），看 power path 初始化是否依赖某个 DT 属性或用户态触发。
3. **参考 Android 的 chargeonly 模式**：Android 有个 `charger` 可执行程序（在 `/system/bin/charger`），它只做充电管理。理论上可以把那个二进制拿来跑（需要 bionic 兼容层，不现实）。

---

## 五、USB 联网（备选通道）

### 现状

手机端 USB gadget 用 configfs + `rndis.usb0`，Windows 能枚举到 `Remote NDIS based Internet Sharing Device #2`（`USB\VID_1D6B&PID_0104&MI_02`），但状态是 Error（ProblemCode 10）。同一台机器上大容量存储和串口都正常。

### 方案对比

| 方案 | 内核 4.14 可行性 | Windows 侧 | 评价 |
|---|---|---|---|
| RNDIS（当前） | 已实现 | 需正确驱动，复合设备常失败 | 已证实失败 |
| cdc_ether (ECM) | 内核需 `CONFIG_USB_CONFIGFS_ECM=y` | Win10/11 有原生 ECM 驱动 | **推荐尝试** |
| CDC-NCM | 4.14 可能没有 gadget 端 NCM | Win10 1809+ 支持 | 备选 |
| RNDIS 调参 | 已实现 | 改 `rndis_wceis=1`、设 MAC、调 MaxTransferSize | 值得一试 |

**ecm 的 configfs 写法**（推测，需实测）：
```sh
mkdir /sys/kernel/config/usb_gadget/g/function/ecm.usb0
echo "02:00:00:00:00:01" > /sys/kernel/config/usb_gadget/g/function/ecm.usb0/dev_addr
echo "02:00:00:00:00:02" > /sys/kernel/config/usb_gadget/g/function/ecm.usb0/host_addr
```

Windows 侧无管理员权限是个约束，但 **ECM 驱动是系统自带的 `usb8023.sys` / `nic_e1000e` 之类，通常不需要额外安装**，插上就能认成"以太网适配器"。

### 兜底：文件轮询通道

现有 USB 大容量存储通道（E: 盘）已经能用，理论上可以做双向数据传输：PC 写命令块 → 手机轮询执行 → 写结果回去。之前实现过（`#P2CMD-BEGIN#` / `#P2JOB` / `#P2CMD-END#` 协议），但当前的最小化脚本没有包含它。**如果 WiFi 彻底走不通，这是最可靠的退路**——虽然不是真正的网络，但足以做包搬运。

---

## 六、systemd

statx 回移补丁已编译成功（`ci-repo/p2/backport-mountroot.py`，四档开关 `P2_FSSTATC_MODE`，CI 现为 `all`）。补的是 `STATX_MNT_ID` 与 `STATX_ATTR_MOUNT_ROOT`，这是 systemd `fd_is_mount_point()` 走快速路径的必要条件。

**验证方式**：把带补丁的内核 + v22 initramfs 打成镜像，cust 里的 `p2-stage2.sh` 换成会 `exec systemd` 的版本（备份在 `cust/p2-stage2.sh.bak-subagent`），启动后看 `systemctl is-system-running` 是否返回 `running`。

**风险提示**：systemd 启动失败会留下不完整的系统状态。建议在 `p2-stage2.sh` 里加超时保护——比如 exec systemd 前先起一个 90 秒后强制切回救援 shell 的看门狗，避免重演之前"进 Linux 就重启"的循环。

---

## 七、操作纪律（血泪教训）

1. **改文件前先确认哪个文件真正被执行**。init 走的是 `exec chroot /newroot /p2-stage2.sh`，不是 `p2-nosys.sh`。在这个坑上浪费了四五轮、用户重启数十次。
2. **厂商配置几乎全是 `=y`**。不要假设"驱动做成模块所以缺"。实测与 LineageOS 的 `atom_user_defconfig` 仅差 4 行（全是 KernelSU）。
3. **Android 的 toybox tar 不支持 xz**，tar 内路径无 `./` 前缀。
4. **两个 shell 抢同一个 tty 会把命令打散**，initramfs 的救援 shell 必须在 chroot 前清掉。
5. **CI 只回显构建日志最后 80 行**，真正的 C 错误会被 LLVM 噪声淹没——失败时上传 `/tmp/build.log` 当产物。
6. **不要让工具调用长时间阻塞**（用户为此重启过一次 DSH），用短查询。
7. **不要频繁要求用户拔插数据线**。
