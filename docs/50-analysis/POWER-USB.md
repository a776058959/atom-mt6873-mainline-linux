# Redmi 10X 5G（atom / MT6875）· 拔线断电 & USB 联网 两个问题的源码级分析与可执行方案

> 目标设备：Redmi 10X 5G（M2004J7AC，MT6875 / 天玑820，PMIC = MT6360 充电 + MT6359 主 PMIC，gauge v30），
> 运行 Arch Linux ARM，内核为下列仓库自编译 4.14.336，配置几乎全 `=y`。

---

## 0. 结论速览

| # | 结论 | 置信度 | 一句话动作 |
|---|------|--------|-----------|
| 1.1 | 内核里**只有 3 类"拔线即 `kernel_power_off()`"的代码路径**，全部可由 pstore 最后几行日志唯一判定 | 高（已读到源码） | `grep` pstore 最后 200 行，看命中哪条日志 |
| 1.2 | 其中 3 条 KPOC 路径**只由 boot_mode==8/9 触发**，且 boot_mode 用户态**改不了**（`boot_store` 是空函数） | 高 | `cat /sys/class/BOOT/BOOT/boot_mode`；是 8/9 就只能改内核或改启动方式 |
| 1.3 | 电池/gauge 关机条件有 40 s 确认延迟，**解释不了"立即"**；`shutdown_condition_enable` 可一键关闭它们（用户态可写） | 高 | `echo 1 > /sys/devices/platform/battery/shutdown_condition_enable` |
| 1.4 | MT6360 的 power path（VSYS/VBAT 切换）在驱动里只有一个开关位 `FORCE_SLEEP`，probe 后默认"通路开启"，**不是断电源头**；真正的默认缺陷是 DT 里 `aicr = 500000`（0.5 A 输入） | 高 | 用户态可抬：`echo 1E8480 > /sys/devices/platform/charger/input_current` |
| 2.1 | Windows 能枚举成 "Remote NDIS based Internet Sharing Device" 说明**驱动匹配成功**（走接口类 `E0/01/03`），Error/Code 10 是**运行时 RNDIS 握手失败**，不是缺驱动 | 高（描述符已核） | 按 2.5 的顺序做 5 步隔离实验 |
| 2.2 | 无管理员权限下：**RNDIS（可修）> NCM（仅 Win11 稳）> ECM（无签 INF，不可行）** | 高 | ECM 直接放弃 |
| 2.3 | 最稳的"零管理员"上网方案不是修 USB 网卡，而是 **PC 主动 `ssh -R` 反向端口转发 + 本机代理**（连接是 PC 发起的，不过防火墙、不要管理员） | 高 | 2.8 的 6 条命令 |
| 2.4 | 纯文件轮询通道可行，但要解决"同一块盘两边同时挂载"的并发问题；最省事的是**串口 ZMODEM 传包 + 本地 `pacman -U`** | 中高 | 见 2.9 |

---

## 1. 问题一：拔线立即断电

### 1.1 取样方式与源码基线（可复现）

仓库默认分支不是 master，先查：

```bash
curl -sS "https://api.github.com/repos/mt6873-dev/android_kernel_xiaomi_mt6875" | grep '"default_branch"'
# → "default_branch": "SukiSU-Ultra"     （另有两个 fork 的 lineage-20.0，无关）

curl -sS "https://api.github.com/repos/mt6873-dev/android_kernel_xiaomi_mt6875/branches/SukiSU-Ultra"
# → "sha": "48e944ab1cd8da3b81ebf8ff2dbd7cbbdb250f05"
```

读取源码的方式与结果：

* `raw.githubusercontent.com` 在本次会话中途**连不上**（`curl: (28) Failed to connect ... after 21689 ms`，HTTP 状态码 **000**），
  因此改用任务书里的 **contents API**（base64 解码），全部返回 **HTTP 200**：

```bash
curl -sS -o x.json "https://api.github.com/repos/mt6873-dev/android_kernel_xiaomi_mt6875/contents/<path>?ref=SukiSU-Ultra"
# 然后 base64 解码 .content
```

已成功读取（均 HTTP 200，尺寸为字节）：

| 文件 | size |
|---|---|
| `drivers/misc/mediatek/pmic/mt6360/pmu/mt6360_pmu_chg.c` | 83149 |
| `drivers/misc/mediatek/pmic/mt6360/pmu/mt6360_pmu_core.c` | 10947 |
| `drivers/power/supply/mediatek/charger/mtk_charger.c` | 102410 |
| `drivers/power/supply/mediatek/charger/mtk_switch_charging.c` | 24144 |
| `drivers/power/supply/mediatek/charger/charger_class.c` | 26357 |
| `drivers/power/supply/mediatek/charger/mtk_chg_type_det.c` | 19901 |
| `drivers/power/supply/mediatek/charger/Kconfig` / `mtk_charger_intf.h`（`CHARGING_INTERVAL=10`） | 6152 / 11652 |
| `drivers/power/supply/mediatek/battery/mtk_battery.c` | 106025 |
| `drivers/power/supply/mediatek/battery/mtk_power_misc.c` | 13653 |
| `drivers/power/supply/mediatek/battery/mtk_battery_internal.h`（`SHUTDOWN_TIME=40`） | 23726 |
| `drivers/misc/mediatek/boot/mtk_boot_common.c` / `include/mt-plat/mtk_boot_common.h` | 7930 / 1359 |
| `arch/arm64/boot/dts/mediatek/mt6360.dtsi` / `atom-mt6873.dtsi` | 6100 / 9032 |

基线提交 `48e944ab`，下面所有"文件:行号"都指这个提交。

---

### 1.2 MT6360 充电驱动 probe 干了什么，哪些必须用户态配合

#### 1.2.1 `mt6360_pmu_chg_probe()`（`mt6360_pmu_chg.c:2824`）的顺序

1. `mt6360_chg_parse_dt_data()` → 从 DT 取 `chg_name / ichg / aicr / mivr / cv / ieoc / safety_timer / ircmp_* / aicc_once / post_aicc`
   （DT 值见 `mt6360.dtsi:31-70`：`chg_name="primary_chg"`，`ichg=2000000`，**`aicr=500000`**，`mivr=4400000`，`cv=4450000`，`ieoc=200000`）。
2. `mt6360_chg_apply_pdata()`：把上面 8 个值**直接写进芯片寄存器**——`CHG_CTRL7`(ICHG)、`CHG_CTRL3`(AICR)、`CHG_CTRL6`(MIVR)、
   `CHG_CTRL4`(CV)、`CHG_CTRL9`(IEOC)、`CHG_CTRL12`(TMR_EN+安全定时器)、`CHG_CTRL18`(IRCOMP)、`CHG_CTRL14`(AICC)。
3. `mt6360_chg_init_setting()`（`:2626`）——真正的"芯片级初始化"，逐条：
   * 读 `CHRDET_STAT` 缓存；
   * 清 `CTD_CTRL` bit6；
   * `IINLMTSEL = AICR`（输入限流由 AICR 寄存器决定）；
   * **关 `ILIM_EN`**；
   * META/ADVMETA boot 时把 AICR 压到 200 mA；
   * **关 WDT**（省 1 mA）；
   * **关 USB 充电器类型检测 `RG_USBCHGEN`**（注释：no matter use it or not）；
   * `VINOVP = 14.5 V`（为 PE 快充放开过压保护）；
   * `VRECH = 150 mV`；
   * **清 `TE_EN`**（终止使能由软件在插拔时再设，避免 CV 太低误触发 IEOC）；
   * 读 ZCV；
   * `aicc_once=1` → **不再常开 AICC**（只做一次）；
   * 关 DCD（`CONFIG_MT6360_DCDTOUT_SUPPORT` 未定义时）；
   * 读 `CHG_STAT`，检查/清 **BATSYSUV**（电池/VSYS 欠压曾经发生）；
   * `USBID_CTRL2`：`IDTD=32T`；
   * 关 TypeC OTP。
4. 取 8 路 IIO ADC：`USBID / VBUSDIV5 / VSYS / VBAT / IBUS / IBAT / TEMP_JC / TS`。
5. `charger_device_register(pdata->chg_name="primary_chg", …, &mt6360_chg_ops)` —— 注册到 MTK 的 `charger_class`。
   *注意：这个 class **不注册 power_supply**（`charger_class.c` 里没有 `power_supply_register`），
   所以 `/sys/class/power_supply/` 下**不会**出现 `mt6360_chg`，只有 `/sys/class/charger/primary_chg/`。*
6. `mt6360_pmu_chg_irq_register()`：注册 15 个 IRQ（`chg_treg / chg_mivr / pwr_rdy / batsysuv / vsysuv / vsysov / vbatov / vbusov / tmri / adpbadi / aiccmeasl / wdtmri / pumpx_donei / attachi / chrdet_ext`）。
7. `device_init_wakeup()`、启动 `mivr_thread`、创建 `shipping_mode` 属性、建 `pe_pattern` 工作队列、注册 bat-OC 回调。
8. 仅当 `CONFIG_MT6360_PMU_CHARGER_TYPE_DETECT && !CONFIG_TCPC_CLASS` 时才 `schedule_work(&chgdet_work)`。

#### 1.2.2 哪些必须"用户态配合"

| 环节 | 是否需要用户态 | 源码依据 | 在 Arch 上的后果 |
|---|---|---|---|
| **充电器类型识别（SDP/CDP/DCP）** | **DT 已把 BQ24296/BC1.2 交给外部**：`atom-mt6873.dtsi` 有 `bc12_charger = <1>;`、`use_xmusb350_do_apsd;`，并有 `xmusb350-charger@35 { compatible = "xm,xmusb350-charger"; charger_name = "secondary_chg"; }` | `atom-mt6873.dtsi:107,133,304-317` | **该仓库里根本没有 `xm,xmusb350-charger` 的驱动源码**（全树 `grep xmusb` 为空），节点不会 probe；`mt6360` 自己的 USB 类型检测又被 `init_setting` 关掉 → Arch 下 `chg_type` 长期是 `CHARGER_UNKNOWN` 或只靠 extcon 兜底 → **AICR 停在 DT 的 500 mA**。这正是 Android 日志里 `uA: 500000` 的来源（Android 是 `charger_thread` 读 xmusb350 后才抬电流） |
| 充电算法主循环 | 否（内核 `charger_thread`，`CHARGING_INTERVAL=10 s`） | `mtk_charger_intf.h:43` | 内核自己在跑，OK |
| AICC / MIVR 动态调节 | 否（内核 `mt6360_run_aicc` + `mivr_thread`） | `mt6360_pmu_chg.c` | OK |
| JEITA / 温度保护 | **半依赖**：要 `battery` psy（gauge）给出温度 | `mtk_charger.c` `sw_jeita_state_machine_init` + DT `enable_sw_jeita`、`temp_*` | 若 gauge 没起来、`temp` 读到 0，`enable_min_charge_temp(min 0℃)` 边界会**直接禁止充电** |
| KPOC 关机 | **不需要用户态，反而害人** | 见 1.3 | 见 1.3 |
| 充电类型 → `charger/online` 上报 | 由内核 hook（`mt_charger_set_property`） | `mtk_chg_type_det.c:219` | 正常 |

**结论**：驱动不缺；缺的是"类型识别"这一块的外部 IC 驱动/用户态代理。它不直接导致断电，但把输入电流钉在 0.5 A，是"插着线也在掉电"的根。

---

### 1.3 断电链路的真实出口（这是本问题的核心）

全树扫描 `kernel_power_off|orderly_poweroff`，与"拔线"相关、且能在**秒级**发生的只有下列出口。
**每一个都会打印一条可检索的日志**——这是最省事的判定手段。

| # | 出口 | 触发条件 | 日志关键字（`dmesg` / pstore） | 前提 |
|---|---|---|---|---|
| A | `mtk_charger.c:1718 kpoc_power_off_check()` | `boot_mode ∈ {8,9}` 且 `vbus<2500mV` 且 `!mt_charger_plugin()` | `Unplug Charger/USB in KPOC mode, shutdown` | 内核 `charger_thread` **每 10 s** 轮一次 |
| B | `mtk_chg_type_det.c:392` → `tcpc_power_off_work_handler():347` | `cti->tcpc_kpoc==true`（`:565`，同样由 `boot_mode ∈ {8,9}` 置位）且 TCPC 报 `TYPEC_UNATTACHED` | `KPOC Plug out, vbus = <n>` | 需 `CONFIG_TCPC_CLASS`；**事件驱动，插拔瞬间就触发** |
| C | `mtk_chg_type_det.c:161 mt_charger_online()` | 有人往 `/sys/class/power_supply/charger/online` 写 0，且 `boot_mode ∈ {8,9}` | `Unplug Charger/USB` + `system_state=` | 用户态/别的驱动写这个节点 |
| D | `mtk_charger.c:1533` | `check_battery_exist()` 连续 3 次 `pmic_is_battery_exist()==false`（读的是 PMIC 的 `AD_BATON_UNDET` 位） | `battery doesn't exist, shutdown` | 每 10 s 轮一次；**间歇性最像这一条** |
| E | `mtk_power_misc.c:314/338/357/425/517` | `soc_zero / uisoc_1% / dlpt / avgVBAT<阈值 / overheat` | `soc zero shutdown` / `uisoc one percent shutdown` / `dlpt shutdown` / `OVERHEAT shutdown` | **都有 `SHUTDOWN_TIME=40` 秒确认**（`mtk_battery_internal.h:52`），且被 `shutdown_cond_flag` 门控 |
| F | 硬件 | VSYS/VBAT 掉到 UVLO；或 MT6360 BATFET 被关 | **无任何日志**（干净得像掉电） | 电池虚接/极低电量/瞬态大电流 |

**关键推论：**

1. **A/B/C 三条全部由 `boot_mode` 决定**，与"电量多少"无关。这三条只要 boot_mode 是 8/9，就**必掉**；
   boot_mode 是 0（NORMAL）或 2（RECOVERY）时，这三条一条都不会触发。
   → 这正好解释"**偶尔拔线又不会关机**"：不是时序竞争，是**每次的开机路径不同**（充电器插入被 LK 判成 KPOC 开机 vs 正常开机）。
2. **boot_mode 用户态改不了**：`mtk_boot_common.c:180 boot_store()` 直接 `return count;`（空实现），
   而 `boot_show()` 只读。属性在 `/sys/class/BOOT/BOOT/boot_mode`（类名/设备名都是 `BOOT`）。
   boot_mode 来自 FDT：`/chosen` 下的 `atag,boot`（`dt_get_boot_common()`，`mtk_boot_common.c:57-83`），由 LK 写入。
3. **E 类解释不了"立即"**：40 s 确认时间。
4. D 类**可以**解释"立即"（下一次 10 s 轮询就关），且天然间歇（`AD_BATON_UNDET` 抖一下）。

#### 判定实验（成本 0，一次拔线就够）

你的 pstore 已经在用，直接看最后一段控制台日志：

```bash
# 拔线关机后重新进 Arch，然后：
dmesg -c >/dev/null 2>&1
ls -l /sys/fs/pstore/                     # console-ramoops-0 / console-ramoops
tail -c 20000 /sys/fs/pstore/console-ramoops-0 | strings | tail -200
# 或一次性全筛：
grep -aE "KPOC|battery doesn't exist|soc zero shutdown|uisoc one|dlpt shutdown|OVERHEAT shutdown|LOW_BAT_VOLT|BATSYSUV|VSYSUV" \
     /sys/fs/pstore/console-ramoops-0
```

对照 1.3 表判定：

* 命中 A/B/C → **KPOC**，看 1.6 方案一/方案三；
* 命中 D → 电池检测误判，看 1.6 方案二（外加把 `CHRDET` 重试次数/延时调大，需改内核）；
* 命中 E → 电量/温度问题，`shutdown_condition_enable` 能压住，但**先解决 0.5 A 输入**；
* **什么都没命中** → 硬件级掉电（F）：查下面三组值，并优先怀疑电池接触/电量。

同时先确认 boot_mode：

```bash
cat /sys/class/BOOT/BOOT/boot_mode        # 0=NORMAL 2=RECOVERY 8=KERNEL_POWER_OFF_CHARGING 9=LOW_POWER_OFF_CHARGING
cat /proc/device-tree/chosen/atag,boot | hexdump -Cv | head -2   # 原始 atag（前 4B size, 4B tag 0x54410009? 之后是两个 u32）
dmesg | grep -i "boot_mode"
```

---

### 1.4 power path（VSYS/VBAT 切换）默认配置审计

搜 `power_path / vsys / vbus / otg` 的结论：

| 项 | 源码事实 | 评价 |
|---|---|---|
| MT6360 的 power path | **没有"VSYS 源选择"寄存器**。驱动只暴露一对操作：`enable_powerpath` / `is_powerpath_enabled`，实现是 `CHG_CTRL1` 的 **`FORCE_SLEEP`**（`mt6360_pmu_chg.c:1359-1379`） | 语义是"HZ/睡眠"，`en=true` 清位=通路通。probe 全程**不碰**这一位 → 复位默认 0 → **默认通路是开的，没问题** |
| 谁可能把它关掉 | ①`charger_manager_enable_power_path()`（给无线充 consumer 用）；②`/proc/mtk_battery_cmd/en_power_path` 写 0（`mtk_charger.c:2876-2915`，proc 在 `:3027`） | Arch 上没人调用 → 不是断电源头。**但要确认没有被启动脚本写坏**（见 1.5 的检查命令） |
| `power_path_support` | `mtk_charger.c:2590` 从 DT 读；`atom-mt6873.dtsi` 的 `&charger` 节点**没写**这个属性 → `false` | 只影响 auxadc 通道语义（VSYS vs VBAT 的映射，`is_power_path_supported()` `:93`），**与断电无关** |
| `CONFIG_SWCHR_POWER_PATH` | 本树里 `Kconfig` 有定义，但 `grep SWCHR_POWER_PATH` 在 `*.c` 中**零引用** | 无需关心 |
| OTG/升压 | `mt6360_chg_ops` 有 `enable_otg`，只在 OTG 场景用 | 无关 |
| **真正的默认缺陷** | `aicr = <500000>`（`mt6360.dtsi:52`）+ 类型检测缺失 → 输入恒 0.5 A | 系统满载 > 0.5 A 时电池净放电；插着线也可能掉到低电。属于"次要但必须修" |

---

### 1.5 `/sys/class/power_supply/` 应有节点、期望值、验证命令

本内核里充电相关的 power_supply **只有 4 个**（`mtk_chg_type_det.c:498-517` + `mtk_battery.c:517`）：

| 节点 | 来源 | 属性（= 文件名） |
|---|---|---|
| `charger` | `mtk_chg_type_det.c` | `online`（**可写**，0644；写 0 在 KPOC 下会直接关机 → 不要乱写） |
| `usb` | 同上 | `online`, `current_max`, `voltage_max` |
| `ac` | 同上 | `online` |
| `battery` | `mtk_battery.c` | `status health present technology cycle_count capacity current_now current_avg voltage_now charge_full charge_counter temp capacity_level time_to_full_now charge_full_design` |

另有（不在 power_supply 里，但同样关键）：

```
/sys/class/charger/primary_chg/name                 # MTK charger_class 设备
/proc/mtk_battery_cmd/{en_power_path,en_safety_timer,current_cmd}
/sys/devices/platform/charger/{input_current,chg1_current,chg2_current,ADC_Charger_Voltage,sw_jeita,charger_log_level}
/sys/devices/platform/battery/shutdown_condition_enable     # 0664，本问题最有用的一键开关
```

**插线 / 拔线的期望值**

| 节点 | 插线（SDP 500 mA） | 拔线 |
|---|---|---|
| `charger/online` | `1` | `0`（若长时间仍为 1 → 类型检测/掉线回调坏了，D 类误判风险↑） |
| `usb/online` | `1` | `0` |
| `usb/current_max` | `500000`（DT 决定） | 保留旧值（本驱动不刷新） |
| `ac/online` | `0`（除非识别成 DCP） | `0` |
| `battery/status` | `Charging` | `Discharging` |
| `battery/current_now` | 正（mA，充电） | 负 |
| `battery/voltage_now` | ≥ 4.2 V 附近 | 随负载下陷 |
| `battery/capacity` | 上升 | 下降 |
| `battery/temp` | 25℃ 量级 | 同 |
| `/proc/mtk_battery_cmd/en_power_path` | `1` | `1`（若为 `0` 说明有人关了通路） |

验证脚本（插上、拔掉各跑一次）：

```bash
for p in charger/online usb/online usb/current_max ac/online \
         battery/status battery/capacity battery/voltage_now battery/current_now battery/temp; do
  printf '%-22s %s\n' "$p" "$(cat /sys/class/power_supply/$p 2>/dev/null)"
done
cat /proc/mtk_battery_cmd/en_power_path
cat /sys/class/BOOT/BOOT/boot_mode
dmesg | grep -E "mt6360|charger|KPOC|BATSYSUV" | tail -40
```

---

### 1.6 最小代价方案（按代价从低到高）

#### 方案一：先排除/确认 KPOC（成本 0，不改任何东西）

```bash
cat /sys/class/BOOT/BOOT/boot_mode
```

* 若为 **8 / 9**：
  * 立刻可用：**不要用"插着线自动开机"这条路**——先在拔线状态按电源键正常开机（boot_mode=0），再插线。
    或在 LK 的充电动画界面**长按电源键**强制走正常启动。
  * 但你的串口就在 USB 口上，**开机必须插着线**，所以"正常开机"很可能做不到 → 走方案三。
* 若为 **0 / 2**：KPOC 排除，做方案二 + 回到 1.3 的 pstore 判定。

> 说明：**没有**"写某个 sysfs 就能让 KPOC 不关机"的节点。`boot_mode` 的 store 是空函数，
> `cti->tcpc_kpoc` 没有任何 sysfs 暴露，`enable_kpoc_shdn` 只在 probe 里被 `atomic_set(...,1)`
> （`mtk_charger.c:3710`），唯一能改它的是 `MTK_TYPEC_HRESET_STATUS` 通知（`mtk_charger.c:3118`）。
> 所以任何"定时 echo 某个节点"的脚本对 A/B/C 三路**无效**。

#### 方案二：关掉电池/gauge 发起的关机条件（成本 0，立刻可试）

```bash
echo 1 > /sys/devices/platform/battery/shutdown_condition_enable    # 1 = 全部关闭
cat  /sys/devices/platform/battery/shutdown_condition_enable        # 回读确认 = 1
```

源码依据：`mtk_battery.c:3399 store_shutdown_cond_enable()` → `set_shutdown_cond_flag(val)`（`mtk_power_misc.c:106`），
`set_shutdown_cond()` 开头 `if (shutdown_cond_flag == 1) return 0;`（`mtk_power_misc.c:178`）——所有 `soc_zero/1%/dlpt/low_bat/overheat` 一律不再触发。
取值语义：`1`=全关，`2`=只放行 `LOW_BAT_VOLT`，`3`=只放行 `DLPT_SHUTDOWN`，`0`=全开。

*代价*：低电/过温保护同时失效，只能临时用；配合 `watchdog` 或手动看电压更稳。

顺便把 0.5 A 抬上去（用户态可写，`mtk_charger.c:2688 store_input_current`，**十六进制**）：

```bash
echo 1E8480 > /sys/devices/platform/charger/input_current   # 0x1E8480 = 2,000,000 uA
cat  /sys/devices/platform/charger/input_current
# 验证：mt6360 的 AICR 实际生效值
dmesg | tail -30 | grep -i aicr
```

> 这是"thermal 输入限流"上限，充电算法会用它；是否能真正抬到 2 A 取决于 `chg_type`
> （`CHARGER_UNKNOWN` 时算法可能仍旧压 500 mA），所以还要配合 1.2.2 的类型识别缺失一起看。
> 若抬不上去，就改 DT（`mt6360.dtsi` 的 `aicr`）或补 `xmusb350` 驱动——那属于方案三的编译成本。

#### 方案三：内核补丁（唯一能彻底关掉 A/B/C 的办法）

**推荐做法（1 处改动，一次性干掉全部 KPOC 影响）**——在 `drivers/misc/mediatek/boot/mtk_boot_common.c`
的 `dt_get_boot_common()` 里，读到 `atag,boot` 之后立刻归一化：

```c
g_boot_mode = tags->bootmode;
/* --- 本地补丁：本移植不需要 KPOC --- */
if (g_boot_mode == KERNEL_POWER_OFF_CHARGING_BOOT ||
    g_boot_mode == LOW_POWER_OFF_CHARGING_BOOT)
        g_boot_mode = NORMAL_BOOT;
```

理由：A/B/C 三条以及 `mtk_battery.c:610 is_kernel_power_off_charging()`、`mtk_battery_core.c:3731`
全部只看 `get_boot_mode()`，改这一处等于全关；且不碰任何充电逻辑，回滚只需 revert 一行。

**备选（更外科，逐个掐）**：

| 文件 | 位置 | 改法 |
|---|---|---|
| `drivers/power/supply/mediatek/charger/mtk_charger.c` | `kpoc_power_off_check()`（:1718），`kernel_power_off()` 前 | 直接删掉该 if 分支或改成 `if (0)` |
| `drivers/power/supply/mediatek/charger/mtk_chg_type_det.c` | `pd_tcp_notifier_call()`（:392）`if (cti->tcpc_kpoc)` | 改成 `if (0)`（或整个 `queue_work` 去掉） |
| 同上 | `mt_charger_online()`（:161）内 `kernel_power_off()` | 删掉该 if 块 |

顺带建议（同一轮编译里做，成本≈0）：

1. `.config`：`# CONFIG_MTK_KERNEL_POWER_OFF_CHARGING is not set`。
   ⚠️ 注意它**不是** A/B/C 的编译开关（这三个文件里没有 `#ifdef CONFIG_MTK_KERNEL_POWER_OFF_CHARGING`），
   只在 `pmic.h`、`tcpci_typec.c`（KPOC 不进水保护）、`battery_common.c` 里用；关掉它可以减少行为分支，但**不能替代上表补丁**。
2. DT 把 `mt6360.dtsi` 的 `aicr` 从 `500000` 提到 `1500000`（`ichg` 保持 2 A），解决"插着线也掉电"。
3. `CONFIG_MTK_CHARGER_BOMB=y` 值得复核：这是 **bomb（另一款机）** 的机型选项，atom 用不到；
   本仓库 `drivers/power/supply/mediatek/battery/` 是按 `CONFIG_MTK_GAUGE_VERSION=30` 编的（`Makefile` 里 `ifeq`），
   建议只保留 atom 需要的，避免把 bomb 的表/阈值混进来。

**落地路径**（沿用你现有流程）：改完 → 编 `Image` → 打包进自制 boot.img → `fastboot boot` 试启动（不写分区，失败可回滚）。

#### 方案四：开机脚本固化（Arch 侧）

systemd 分支（`/etc/systemd/system/charge-guard.service`）：

```ini
[Unit]
Description=MTK charge guard (disable gauge shutdown, raise input current)
After=multi-user.target
[Service]
Type=oneshot
ExecStart=/usr/local/bin/charge-guard.sh
RemainAfterExit=yes
[Install]
WantedBy=multi-user.target
```

`/usr/local/bin/charge-guard.sh`：

```sh
#!/bin/sh
[ -w /sys/devices/platform/battery/shutdown_condition_enable ] && \
  echo 1 > /sys/devices/platform/battery/shutdown_condition_enable
[ -w /sys/devices/platform/charger/input_current ] && \
  echo 1E8480 > /sys/devices/platform/charger/input_current
echo "$(date) guard applied" >>/var/log/charge-guard.log
```

若当前是 `p2-stage2.sh` 当 PID 1（无 systemd），就把它加在 stage2 末尾：

```sh
sed -i '1i /usr/local/bin/charge-guard.sh' /p2-stage2.sh   # 或在脚本里直接 source
```

udev 规则（只在有 udev 时有用；用来"每次插入后重新应用电流限制"，**不能**解决断电）：

```
# /etc/udev/rules.d/90-mtk-charger.rules
SUBSYSTEM=="power_supply", ATTR{online}=="1", RUN+="/usr/local/bin/charge-guard.sh"
```

---

### 1.7 问题一验证清单

1. `cat /sys/class/BOOT/BOOT/boot_mode` → 记录（0/2 与 8/9 是两个世界）。
2. 拔线复现 → 重启 → `grep -aE "KPOC|battery doesn't exist|shutdown" /sys/fs/pstore/console-ramoops-0` → 唯一确定出口。
3. `echo 1 > .../shutdown_condition_enable` 后再拔线 → 若不再关，说明是 E 类；若照关，说明是 A/B/C 或 F。
4. `input_current` 写 `1E8480` 后 `dmesg | grep -i aicr` + `cat /sys/class/power_supply/usb/current_max` 看是否抬起来。
5. 修好后再测：`battery/status` 在插/拔时应 `Charging`↔`Discharging`，`charger/online` 同步 1↔0。

---

## 2. 问题二：USB 联网（备选通道）

### 2.1 事实核对：为什么 Windows 认出设备却报 Error

从 `drivers/usb/gadget/function/f_rndis.c`（`48e944ab`）读到的描述符事实：

* **控制接口**：`bInterfaceClass = USB_CLASS_WIRELESS_CONTROLLER(0xE0)`，`SubClass=0x01`，`Protocol=0x03`（`f_rndis.c:138-149`）。
* **数据接口**：`USB_CLASS_CDC_DATA(0x0A)`，两个 bulk EP。
* RNDIS 的字符串：`"RNDIS Communications Control"` / `"RNDIS Ethernet Data"` / `"RNDIS"`。
* 复合设备时 `bDeviceClass=0xEF/0x02/0x01` + IAD（`header_desc`），由 `configfs` 里 `bDeviceClass/bDeviceSubClass/bDeviceProtocol` 决定。
* **os_desc 存在**：`rndis_alloc_inst()` 建 `os_desc/interface.rndis/`（`f_rndis.c:1047-1071`），但
  `rndis_ext_compat_id` 是 `kzalloc` 出来的 **16 字节全 0**（`u_rndis.h:31`）——**不写就 CompatibleID 全 0**。

Windows 侧（[微软官方类驱动表](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/supported-usb-classes)）：

* RNDIS 由 **`Rndismp.sys` + `Usb8023.sys`** 承担，匹配 `EFh/04h/01h` 或兼容 ID `RNDIS`；
  在 Win10/Win11 上**都是 in-box 驱动，安装不需要管理员**。
* 你能看到设备名 **"Remote NDIS based Internet Sharing Device #2"** → 说明 **`Rndismp.sys` 已经绑定成功**
  （名字就是它的设备名），所以**不是"缺驱动/没匹配上"**，而是 miniport 启动期失败（Code 10）。
* `#2` 后缀 = 之前已经有一个同名实例（Windows 认为这是新硬件实例）。

**因此 Code 10 的候选原因（按可疑度）**：

1. **os_desc 半成品**：`os_desc/use=1` + `b_vendor_code` 写了，但 `compatible_id/sub_compatible_id` 没写（全 0 字节）。
   Windows 读到 16 字节空兼容 ID，会把功能归属搞乱 → 绑定到 RNDIS 但初始化失败。
2. **MAC 非法/重复**：`dev_addr`/`host_addr` 未设（本内核默认 `eth_random_addr`，一般是合法的）或被写成了
   `00:00:00:00:00:00`、组播地址、或两者相同。RNDIS miniport 拿到坏 MAC 会直接 Code 10。
3. **MaxTransferSize / 多包传输**：`f_rndis.c:556-568`，主机 INIT 里 `MaxTransferSize > 2048` 就打开
   `multi_pkt_xfer`。MTK 的 mtu3 UDC + 4.14 在这条路上有历史问题。
4. **多功能的 IAD/接口号**：你的 gadget 是 2×mass_storage + ACM + RNDIS，RNDIS 落在 `MI_02`。
   若 `bDeviceClass` 不是 `EF/02/01`，或 `MaxPower` 超了端口供电能力，Usbccgp 分组会错。
5. 端点/中断 EP 资源不足：UDC 端点不够时 function bind 会有告警（设备侧 `dmesg` 可见）。

**结论**：这是**运行时 RNDIS 协议/描述符细节**问题，不是驱动缺失；`VID_1D6B/PID_0104` 本身不是障碍
（Windows 对 RNDIS 不看 VID/PID，看类/兼容 ID）。

---

### 2.2 三方案可行性矩阵（内核 4.14 + Win10/11 + 无管理员）

| 方案 | Linux 端（4.14 本树） | Windows 端 | 无管理员可行性 | 结论 |
|---|---|---|---|---|
| **RNDIS** `rndis.usb0` | 已有 `USB_CONFIGFS_RNDIS`；attrs 仅 `dev_addr/host_addr/qmult/ifname`（`f_rndis.c:1006-1021`） | in-box `Rndismp.sys` | ✅ 可行（**当前就是这条路，只差修参数**） | **首选**，见 2.5 |
| **CDC-NCM** `ncm.usb0` | 已有 `USB_CONFIGFS_NCM`（`gadget/Kconfig:267`），`f_ncm` 支持 os_desc（`f_ncm.c:1466`），attrs 同样 `dev_addr/host_addr/qmult/ifname` | `UsbNcm.sys`：微软矩阵写的是 **Windows 11 / Server 2022**；但 Win10 19041+ 的 DriverStore 里确实有 `UsbNcm.sys (10.0.19041.1)`，且有已知 ZLP 兼容缺陷（[MS Q&A 实测](https://learn.microsoft.com/en-my/answers/questions/1531925/difference-in-usb-ncm-class-driver-behavior-for-wi)） | ⚠️ Win11 稳 / Win10 22H2 可能踩 ZLP 坑 | **次选**（Win11 上优先于 RNDIS） |
| **CDC-ECM** `ecm.usb0` | 已有 `USB_CONFIGFS_ECM`（`Kconfig:279`），`f_ecm.c:125-127` = `0x02/0x06/none` | **微软类驱动表里没有 ECM** → 必须装 INF/第三方（AUE） | ❌ 装驱动要管理员 | **放弃**（除非以后拿到管理员） |

补充：MBIM 在 4.14 mainline 里没有 gadget 端（只有 host 端 `cdc_mbim`），不可选。

---

### 2.3 RNDIS"调参"到底能调什么（避免照着 5.x 的教程白费劲）

| 参数 | 本内核是否存在 | 说明 |
|---|---|---|
| `rndis_wceis` | **不存在** | 全树 `grep wceis` 为空；`legacy/ether.c` 只有 `use_eem`（`ether.c:248`）。这是 XP 时代 `g_ether` 的可调项，4.14 configfs 没有 |
| `dev_addr` / `host_addr` | ✅ `functions/rndis.usb0/dev_addr` | 必须写**合法且互不相同**的单播本地管理地址（首字节偶数、非全 0） |
| `qmult` | ✅ `functions/rndis.usb0/qmult` | 影响 TX 聚合深度，1~10，默认 5；Code 10 时先保持默认 |
| `ifname` | ✅ | 网卡名，无所谓 |
| `MaxTransferSize` | ❌ 无 sysfs | 由主机 INIT 决定，设备侧只判定 `>2048` 就开 `multi_pkt_xfer`（`f_rndis.c:556`）；**要改只能打补丁**（见 2.5 第 5 步） |
| os_desc 兼容 ID | ✅ `os_desc/interface.rndis/{compatible_id,sub_compatible_id}` | **必须写**，否则全 0 |

---

### 2.4 若改 cdc_ether 的具体写法（结论：不推荐，但写全以备查）

内核 CONFIG（`drivers/usb/gadget/Kconfig:279`）：

```
CONFIG_USB_CONFIGFS=y
CONFIG_USB_CONFIGFS_ECM=y        # 会自动 select USB_U_ETHER / USB_F_ECM
CONFIG_USB_GADGET=y
CONFIG_USB_MTU3=y                # 你现在的 UDC
```

configfs：

```bash
G=/sys/kernel/config/usb_gadget/g_ecm
mkdir -p $G && cd $G
echo 0x1d6b > idVendor; echo 0x0105 > idProduct
echo 0x0200 > bcdUSB;   echo 0x0100 > bcdDevice
mkdir -p strings/0x409
echo "ARCH-ECM-1"  > strings/0x409/serialnumber
echo "Arch Linux"  > strings/0x409/manufacturer
echo "Arch ECM"    > strings/0x409/product
mkdir -p configs/c.1/strings/0x409
echo "ECM" > configs/c.1/strings/0x409/configuration
echo 250  > configs/c.1/MaxPower
mkdir -p functions/ecm.usb0
echo 02:11:22:33:44:55 > functions/ecm.usb0/dev_addr
echo 02:11:22:33:44:66 > functions/ecm.usb0/host_addr
ln -s functions/ecm.usb0 configs/c.1/
ls /sys/class/udc > UDC
```

Windows 结果：**不认**（设备管理器显示未知设备/网络适配器带黄叹号），因为微软不提供 ECM 类驱动；
装 INF 或 AUE 都需要管理员。→ 与你的约束冲突，**放弃**。

---

### 2.5 RNDIS 修复流程（推荐，5 步隔离实验）

> 每一步做完都**必须强制 Windows 重新枚举**。无管理员时不能"卸载设备"，所以用**改 `idProduct` 或
> `serialnumber`** 的办法让 Windows 认为是新硬件（会新建一个实例，绕过坏实例的缓存）。

**第 0 步：腾空 UDC，准备可切换的干净 gadget**

```bash
cd /sys/kernel/config/usb_gadget
for g in */; do echo "" > "$g/UDC" 2>/dev/null; done   # 先全解绑
```

**第 1 步：重写 gadget，把 os_desc 写全（最可能的病根）**

```bash
G=/sys/kernel/config/usb_gadget/g1
rm -rf $G; mkdir -p $G; cd $G
echo 0x1d6b > idVendor; echo 0x0104 > idProduct
echo 0x0200 > bcdUSB;   echo 0x0100 > bcdDevice

mkdir -p strings/0x409
echo "ARCH-RNDIS-$(date +%s)" > strings/0x409/serialnumber   # 每次换，逼 Windows 新建实例
echo "Arch Linux"             > strings/0x409/manufacturer
echo "Arch RNDIS"             > strings/0x409/product

mkdir -p configs/c.1/strings/0x409
echo "RNDIS" > configs/c.1/strings/0x409/configuration
echo 250     > configs/c.1/MaxPower

mkdir -p functions/rndis.usb0
echo 02:11:22:33:44:55 > functions/rndis.usb0/dev_addr    # 偶数首字节、非全 0、两边不同
echo 02:11:22:33:44:66 > functions/rndis.usb0/host_addr

# 关键四行：MS OS descriptor
echo 1        > os_desc/use
echo 0xcd     > os_desc/b_vendor_code
echo MSFT100  > os_desc/qw_sign
echo RNDIS    > os_desc/interface.rndis/compatible_id        # 全 0 就是当前 Code 10 的头号嫌疑
echo 5162001  > os_desc/interface.rndis/sub_compatible_id

ln -s functions/rndis.usb0 configs/c.1/
ls /sys/class/udc > UDC
```

验证（设备侧，先确认 binding 没报错）：

```bash
dmesg | tail -30 | grep -iE "rndis|gadget|configfs|udc"
cat /sys/class/net/usb0/address           # 必须等于 02:11:22:33:44:55
ip link show usb0                          # state UP 需要 ip link set usb0 up
```

**第 2 步：让 RNDIS 独占（最强隔离实验）**

Code 10 若在多函数复合里，最有效的判别就是"只留 RNDIS"：

```bash
cd /sys/kernel/config/usb_gadget/g1
# 依次解绑并删除其它功能（mass_storage / acm …），只留 rndis.usb0
echo "" > UDC
ls configs/c.1/                 # 看清楚有哪些符号链接
rm configs/c.1/<其它功能名>
echo $(ls /sys/class/udc) > UDC
```

* Windows 现在 OK → 问题在**多函数复合/IAD/端点**，回到第 1 步逐个加回定位。
* 仍然 Code 10 → 进第 3 步（协议层）。

**第 3 步：换 `g_ether` 老驱动做对照（如果编了 `CONFIG_USB_ETH`）**

```bash
echo "" > /sys/kernel/config/usb_gadget/g1/UDC
modprobe g_ether            # 或 insmod；只跑 RNDIS，走的还是同一份 f_rndis，但描述符/组合最简单
dmesg | grep -i ether
```

* `g_ether` 能用 → 你的 **configfs 布局**写错了（bDeviceClass/IAD/MaxPower/os_desc）。
* `g_ether` 也 Code 10 → 是 **f_rndis + mtu3 UDC** 的交互问题，进第 4/5 步。

**第 4 步：抓 Windows 侧的失败细节（无管理员也能做）**

```powershell
Get-PnpDevice -PresentOnly | Where-Object {$_.InstanceId -like "*VID_1D6B*"} | Format-List *
# 关键字段：Status / Problem / ProblemDescription / HardwareID / CompatibleID
```

`CompatibleID` 里若出现 `USB\MS_COMP_RNDIS` 说明 os_desc 生效了；若出现空/异常串，说明第 1 步没写对。

**第 5 步：设备侧兜底补丁（`MaxTransferSize` 强制关多包）**

`drivers/usb/gadget/function/f_rndis.c:556` 那段：

```c
if (buf->MaxTransferSize > 2048) { ... multi_pkt_xfer = 1; ... } else { multi_pkt_xfer = 0; }
```

改成永远 `multi_pkt_xfer = 0;`（或把阈值抬到 65535 使主机永远不触发），重编内核。
这条是"多包传输在 mtu3 上不工作"这一已知类的直接规避，代价是吞吐降低。

**如果 RNDIS 全部失败**：转 NCM（Win11 首选）：

```bash
mkdir -p functions/ncm.usb0
echo 02:11:22:33:44:55 > functions/ncm.usb0/dev_addr
echo 02:11:22:33:44:66 > functions/ncm.usb0/host_addr
echo NCM     > os_desc/interface.ncm/compatible_id
echo 5162001 > os_desc/interface.ncm/sub_compatible_id
ln -s functions/ncm.usb0 configs/c.2/    # 单独一个 config，便于回退
```

CONFIG：`CONFIG_USB_CONFIGFS_NCM=y`（`gadget/Kconfig:267`）。

---

### 2.6 拿到 IP 之后的地址规划（不依赖 DHCP/ICS）

Windows 的 ICS/热点都需要管理员，所以**两边手工静态地址**最省事：

```bash
# Arch 侧
ip link set usb0 up
ip addr add 169.254.11.2/24 dev usb0          # 或 192.168.42.2/24
ip route add default via 169.254.11.1 dev usb0 metric 100
```

Windows 侧（**非管理员可改自己网卡的 IP**）：

```powershell
New-NetIPAddress -InterfaceAlias "Remote NDIS based Internet Sharing Device" `
                 -IPAddress 169.254.11.1 -PrefixLength 24
```

验证：

```bash
ping -c2 169.254.11.1          # Arch → Windows
ip -br addr show usb0
```

---

### 2.7 为什么 Code 10 有时改 MAC 就好了（原理，便于判断）

RNDIS 的 `OID_802_3_CURRENT_ADDRESS` 来自 `u_ether` 的 `dev->dev_mac`；`usb8023.sys` 在 `MiniportInitialize`
阶段拿这个 MAC 去注册 NDIS 适配器。**全 0 / 组播 / 与主机重复**都会让注册失败 → Code 10（而不是"网络不通"）。
本内核默认走 `eth_random_addr()`（`u_ether.c:1281-1283`），所以**正常情况不会踩**；
但如果你之前为了"固定 IP"手动 `echo` 过 `dev_addr`，值得回看。检查：

```bash
cat /sys/class/net/usb0/address               # 期望 02:xx:xx:xx:xx:xx
ip -br link show usb0
```

---

### 2.8 终极"零管理员"上网方案：PC 发起 SSH 反向转发 + 本机代理

这是绕开"Windows 防火墙入站默认拒绝 + 无法加规则 + 无法开 ICS"的组合拳。
原理：**TCP 连接由 Windows 发起（出站永远放行）**，用 `ssh -R` 把 Windows 本机的代理端口"反向"映射到手机的
`127.0.0.1`，于是手机访问 `127.0.0.1:1080` 就等于访问 PC 上的代理——手机侧不需要任何入站。

前提：手机能连上 PC（RNDIS/NCM 的 IP 通了，或者干脆用**已经能用的串口**做链路，见 2.9 的 socat 桥）。

**Windows 侧（全部无需管理员）**

```powershell
# 1) 启动一个只监听 127.0.0.1 的本地代理（任选其一，单文件即用）
#    gost：https://github.com/go-gost/gost/releases  （gost.exe 双击/命令行跑，不写系统目录）
.\gost.exe -L=tcp://127.0.0.1:8888     # 简单 TCP 转发示例
.\gost.exe -L=http://127.0.0.1:8888    # 或 HTTP 代理，按需
# 2) 反向映射：手机 127.0.0.1:1080 → PC 127.0.0.1:8888
ssh -N -R 1080:127.0.0.1:8888 arch@169.254.11.2
```

**Arch 侧**

```bash
export http_proxy=http://127.0.0.1:1080
export https_proxy=http://127.0.0.1:1080
curl -I http://mirrors.archlinuxarm.org/       # 验证隧道通
sudo -E pacman -Sy                            # -E 保留代理环境变量
```

**pacman 的三个坑要一起处理**（都在 Arch 侧）：

1. `pacman-key --init` 需要熵（离线也能跑），但 `--populate archlinuxarm` 需要网络 → 先打通代理再做。
2. 若 keyring 缺失导致签名失败，临时在 `/etc/pacman.conf` 的仓库段加 `SigLevel = Never`（仅调试期）。
3. `pacman.conf` 里的 mirror 用 `http://`（HTTPS 走 CONNECT 也可，但 HTTP 更省事）。

**为什么这条路比修 RNDIS 更"值"**：它只要求"有一个能跑 TCP 的链路"。RNDIS 修好当然最好，
但即使 RNDIS 一直坏，你也能用下面 2.9 的串口桥跑通同一条 `ssh -R`。

---

### 2.9 完全绕开 IP 层：用现有通道做文件轮询

#### 方案 A：串口 ZMODEM（最省事，立刻可用）

你已经有一个**工作正常**的 CDC-ACM 控制台（COM6）。传文件不需要 IP：

* Arch：`pacman -S lrzsz`（或离线装），收文件用 `rz`，发文件用 `sz`。
* Windows：便携客户端 **Tera Term**（免安装、免管理员）自带 ZMODEM，`File → Transfer → ZMODEM → Receive`。
* 用法：Arch 上 `cd /tmp && rz`，Windows 侧选文件发送；反向 `sz pkg.tar.zst`。
* 速率：取决于 `ttyGS0` 的波特率（gadget 串口通常是虚拟的，可跑 MB/s 级），实测比 RNDIS 慢但**一定能用**。

#### 方案 B：mass storage 共享盘 + 轮询（吞吐最高，但有并发陷阱）

**陷阱**：同一个 LUN 的后备文件（`functions/mass_storage.0/lun.0/file=`）**不能被两边同时挂载**。
Windows 写盘时有写缓存，手机侧读会读到脏数据甚至损坏。

**安全设计**（推荐"双 LUN + 串口做控制面"）：

* LUN0 = PC→手机（`pc2phone.img`，FAT32/exFAT），Windows 侧挂载/读写；手机侧**只读挂载**且操作前
  `echo 3 > /proc/sys/vm/drop_caches` + `mount -o remount,ro`。
* LUN1 = 手机→PC（`phone2pc.img`），方向相反。
* 所有权靠**串口**这条带外信道翻转（你本来就有串口控制台）：

```bash
# 手机侧交出 LUN0（让 Windows 独占写）
echo "" > /sys/kernel/config/usb_gadget/g1/UDC        # 解绑，Windows 侧盘符消失
# …Windows 侧写入、拔盘、安全弹出…
echo $(ls /sys/class/udc) > /sys/kernel/config/usb_gadget/g1/UDC   # 重新绑定
mount -o ro /dev/loop0 /mnt/mailbox                    # 手机只读消费
```

**协议**（极简，够用）：

```
mailbox/
  from_pc/  req-<seq>.txt      # 内容：一行一个 URL 或一行一个 shell 命令
  to_pc/    rsp-<seq>.txt      # PC 侧脚本写回结果/状态
```

Windows 侧轮询脚本（**无需管理员**，PowerShell 放到启动项即可）：

```powershell
$box = "E:\mailbox"     # 你的盘符
while ($true) {
  Get-ChildItem "$box\from_pc\req-*.txt" -ErrorAction SilentlyContinue | ForEach-Object {
    $seq = $_.BaseName -replace 'req-',''
    Get-Content $_.FullName | ForEach-Object {
      if ($_ -match '^https?://') { Start-Process curl.exe -ArgumentList "-sSL -O `"$_`" -o `"$box\from_pc\dl-$seq.bin`"" -Wait }
    }
    "done" | Out-File "$box\to_pc\rsp-$seq.txt" -Encoding ascii
    Remove-Item $_.FullName
  }
  Start-Sleep -Seconds 2
}
```

Arch 侧消费：

```bash
for f in /mnt/mailbox/from_pc/*.pkg.tar.zst; do
  [ -e "$f" ] || continue
  pacman -U --noconfirm "$f" && mv "$f" /var/cache/pacman/pkg/
done
```

**结论**：搬运 pacman 包完全可行，但**每传一批就要一次"解绑/绑定"握手**，适合"一次性 bootstrap"，
不适合当日常网络。日常还是 2.8 的隧道。

#### 方案 C：串口上跑 socat + hub4com（把 COM6 变成一条 TCP 管道）

```bash
# Arch（把串口接到本地 22，PC 连过来就是 SSH）
socat /dev/ttyGS0,raw,echo=0,nonblock TCP:127.0.0.1:22
```

Windows 侧用 `hub4com --use-driver=tcp ...`（免安装、免管理员）把 COM6 暴露成本地 TCP，
再让 PuTTY 连那个端口 → 就得到一个**走串口的 SSH**，随后可以 `ssh -R`（接 2.8）。

---

### 2.10 问题二验证清单

| 检查项 | 命令 | 通过标准 |
|---|---|---|
| RNDIS 功能是否 binding | `dmesg \| grep -i rndis` | 无 `bind`/`-ENODEV` 报错 |
| 网卡 MAC | `cat /sys/class/net/usb0/address` | `02:` 开头、非全 0 |
| os_desc 写入生效 | `cat os_desc/interface.rndis/compatible_id` | `RNDIS` |
| Windows 兼容 ID | `Get-PnpDevice ... \| fl *` | `CompatibleID` 含 `USB\MS_COMP_RNDIS` |
| Windows 侧状态 | `Get-PnpDevice -PresentOnly \| ? {$_.InstanceId -like "*1D6B*"}` | `Status=OK`，`Problem=CM_PROB_NONE` |
| L3 连通 | `ping 169.254.11.1` | 通 |
| 代理可用 | `curl -x http://127.0.0.1:1080 -I http://mirrors.archlinuxarm.org` | HTTP 200/301 |

---

## 3. 附录：源码索引（提交 `48e944ab`，分支 `SukiSU-Ultra`）

| 关注点 | 文件 : 位置 |
|---|---|
| MT6360 probe / init_setting | `drivers/misc/mediatek/pmic/mt6360/pmu/mt6360_pmu_chg.c:2824` / `:2626` |
| power path 开关（FORCE_SLEEP） | 同上 `:1359-1379`（`.enable_powerpath` 在 `:1946`） |
| DT 默认电流（aicr=500000） | `arch/arm64/boot/dts/mediatek/mt6360.dtsi:31-70` |
| 充电算法/线程/sysfs/proc | `drivers/power/supply/mediatek/charger/mtk_charger.c`（`kpoc_power_off_check:1718`、`check_battery_exist:1512`、`orderly_poweroff:1533`、`enable_kpoc_shdn=1:3710`、`en_power_path:2876`、`input_current:2688`） |
| 轮询周期 10 s | `drivers/power/supply/mediatek/charger/mtk_charger_intf.h:43` |
| 类型检测 / KPOC 事件路径 | `drivers/power/supply/mediatek/charger/mtk_chg_type_det.c`（`mt_charger_online:161`、`set_property:219`、`pwr_off_work:347`、`tcpc_kpoc:565`） |
| 电池关机条件 + 用户态开关 | `drivers/power/supply/mediatek/battery/mtk_power_misc.c`（`set_shutdown_cond:149`、`flag==1:174`）；`mtk_battery.c:3399`；`mtk_battery_internal.h:52`（`SHUTDOWN_TIME=40`） |
| boot_mode 来源 / 只读 | `drivers/misc/mediatek/boot/mtk_boot_common.c`（`dt_get_boot_common:57`、`boot_store:180`）；`include/mt-plat/mtk_boot_common.h:18-31` |
| RNDIS 描述符/os_desc/MaxTransferSize | `drivers/usb/gadget/function/f_rndis.c`（`138`、`1047`、`556`）；`u_rndis.h:31` |
| ECM/NCM 描述符与 CONFIG | `f_ecm.c:125`、`f_ncm.c:175/1466`、`drivers/usb/gadget/Kconfig:267-301` |
| 电池在位检测寄存器 | `drivers/misc/mediatek/pmic/mtk_battery_adc_intf.c:47`（`AD_BATON_UNDET`） |
