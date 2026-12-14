# V195：MT6360 充电 / USB Type-C / PD / 电池只读审计

日期：2026-12-03

设备：Redmi 10X 5G（M2004J7AC / atom / 平台命名 MT6873，硬件变体 MT6875）

内核：Linux v6.18.59，V192 内核（`fe750951...`）

## 结论摘要

1. 主线已经具备 MT6360 MFD、充电器、Type-C TCPC 和 OTG VBUS regulator 驱动；
   V192 实机日志证明 `mt6360` 位于 Linux `i2c-0`、地址 `0x34`，
   `mt6360-chg`、`mt6360-tcpc`、`mt6360-regulator` 三个子设备均已完成 probe。
2. 主线没有 MT6359 电量计（gauge）驱动，也没有任何 battery power_supply；
   因此当前不能报告电池容量、电压、电流、温度或健康状态。
3. 主线充电器驱动只做芯片级初始化，不设置 ICHG、CV、IEOC、MIVR、AICR；
   这些值当前继承 LK/芯片默认值。VINOVP 由驱动默认设为 6.5 V，
   而原厂为 PE/PD 快充设置为 14.5 V。
4. 主线 DTS 的 Type-C sink PDO 只有 5 V/3 A，source PDO 只有 5 V/1.5 A；
   没有 9 V/12 V PDO，也没有给 TCPM 提供 `vbus-supply`，因此 OTG source
   角色目前没有完整供电链。
5. 原厂使用外部 `xm,xmusb350-charger`（I2C9，0x35）做 BC1.2 类型识别；
   主线没有该驱动，改用 MT6360 自己的 BC1.2。该差异是否在本板可用，
   需要 V195 实机只读测试确认。

## 一、主线当前实现

### 1.1 DTS

文件：`atom-mainline-linux/mainline/mt6873-atom-usb.dts`

| 位置 | 内容 |
|---|---|
| `i2c@11e00000`（416 行） | MT6873 I2C5 控制器，`clock-div = <3>`，pinctrl `atom_i2c5_pins` |
| `mt6360: pmic@34`（433 行） | `mediatek,mt6360`，IRQB GPIO24，`interrupt-controller`，`#interrupt-cells = <1>` |
| `regulator`（450 行） | 仅定义 `ldo2`（`vtp`，3.3 V，always-on/boot-on） |
| `charger`（461 行） | `mediatek,mt6360-chg`，仅定义 `usb-otg-vbus-regulator` 4.425–5.825 V |
| `tcpc`（471 行） | `mediatek,mt6360-tcpc`，PD_IRQB GPIO25 |
| `connector`（477 行） | `usb-c-connector`，data-role dual，power-role dual，try-power-role sink，source PDO `0x19096`（5 V/1.5 A），sink PDO `0x1912c`（5 V/3 A），op-sink 15 W |
| `pmic: pmic`（963 行） | `mediatek,mt6359`，regulators/rtc/keys；**没有 `adc` 子节点** |

关键缺失：

- `charger` 没有 `richtek,vinovp-microvolt`，驱动使用默认 6.5 V。
- `charger` 没有 `monitored-battery`，上游驱动也不支持该属性。
- `tcpc`/`connector` 没有 `vbus-supply`、`vconn-supply`、`ports`/`endpoint`。
- PMIC 节点没有显式 `adc` 子节点；`mt6359-auxadc` 只能依赖厂商 dtbo
  是否额外提供节点。

### 1.2 配置

`atom-mainline-linux/mainline/configs/atom-ufs-drivers.config`：

| 配置 | 值 | 说明 |
|---|---|---|
| `CONFIG_MFD_MT6360` | `y` | MT6360 MFD |
| `CONFIG_CHARGER_MT6360` | `y` | 充电器 + OTG VBUS regulator |
| `CONFIG_TYPEC` / `CONFIG_TYPEC_TCPM` / `CONFIG_TYPEC_TCPCI` | `y` | Type-C/PD 框架 |
| `CONFIG_TYPEC_MT6360` | `y` | MT6360 TCPC |
| `CONFIG_POWER_SUPPLY` | `y`（defconfig） | power_supply class |
| `CONFIG_MEDIATEK_MT6359_AUXADC` | `m`（V192 内核实际配置） | 未编入内核，initramfs 也没有加载模块 |
| `CONFIG_MEDIATEK_MT6360_ADC` | 未设置 | MT6360 ADC 子设备存在但无驱动 |
| `CONFIG_GENERIC_ADC_BATTERY` | 未设置 | 没有通用 ADC 电池 |
| `CONFIG_BATTERY_*` | 只有 BQ27xxx 等无关驱动 | 没有 MT6359/MT6360 电池 |

### 1.3 上游驱动行为

`drivers/power/supply/mt6360_charger.c`（v6.18.59）：

- `mt6360_chg_init_setting()`：
  - 写 `VINOVP`（默认 6.5 V，可由 `richtek,vinovp-microvolt` 覆盖）；
  - 关闭 BC1.2（`USBCHGEN=0`）；
  - `IINLMTSEL=AICR`，关闭 `ILIM`；
  - OTG 过流限制 3 A。
- `mt6360_charger_probe()`：
  - 注册名为 `mt6360-chg` 的 power_supply；
  - 注册 `attach_i`、`chrdet_ext_evt` 两个 IRQ；
  - 注册 `usb-otg-vbus` regulator；
  - 调度 `chrdet_work`。
- `chrdet_work` 在检测到 VBUS 后重新打开 BC1.2；`attach_i` 根据
  `USB_STATUS1` 更新 `usb_type`。
- 可读属性：`online`、`status`、`charge_type`、`constant_charge_current`、
  `constant_charge_current_max`、`constant_charge_voltage`、
  `constant_charge_voltage_max`、`input_current_limit`、
  `input_voltage_limit`、`precharge_current`、`charge_term_current`、
  `usb_type`。
- 可写属性：`online`、`constant_charge_current`、`constant_charge_voltage`、
  `input_current_limit`、`input_voltage_limit`、`precharge_current`、
  `charge_term_current`。
- 驱动**不设置** ICHG/CV/IEOC/MIVR/AICR；这些值从芯片寄存器读回。
- 驱动**不支持** `monitored-battery`，也不注册 battery power_supply。

`drivers/usb/typec/tcpm/tcpci_mt6360.c`：

- 用父 MFD regmap 注册 TCPCI port；
- `PD_IRQB` 由 `tcpc` 节点的 GPIO25 中断提供；
- 不解析 `vbus-supply`/`vconn-supply`；source 角色的 VBUS 由 TCPM 核心
  通过 connector/port 的 supply 控制，当前 DTS 没有提供。

`drivers/iio/adc/mt6359-auxadc.c`：

- 支持 `mediatek,mt6359-auxadc`；
- 通道包括 `batt_v`（VBAT）、`batt_i`（IBAT）、`bat_adc`（BATADC）、
  `batt_temp`、`chip_temp` 等；
- 当前为模块且没有显式 DT 节点，不能保证 probe。

`drivers/iio/adc/mt6360-adc.c`：

- 支持 `mediatek,mt6360-adc`；
- 通道包括 USBID、VBUSDIV5、VBUSDIV2、VSYS、VBAT、IBUS、IBAT、
  CHG_VDDP、TEMP_JC、VREF_TS、TS；
- 当前配置未启用。

## 二、原厂参考

证据：`dumps/20261027-adb-baseline/current-live.dts`

| 项目 | 原厂值/节点 |
|---|---|
| I2C5 子设备 | `subpmic@34`、`usb_type_c@4e`、`subpmic_pmic@1a`、`subpmc_ldo@64` |
| 充电器 DT | `aicr=500000`、`ichg=2000000`、`cv=4450000`、`ieoc=200000`、`mivr=4400000`、`safety_timer=12` |
| VINOVP | 原厂 `mt6360_chg_init_setting()` 写 14.5 V（见 `analysis-power-usb.md`） |
| BC1.2 | 外部 `xm,xmusb350-charger@35`（I2C9），`bc12_charger=<1>` |
| 电池 | `mt6359_gauge`（`mediatek,mt6359_gauge`）+ `battery` 节点 + 大量电池 profile |
| PD | `usbpd_pm`（`xiaomi,usbpd-pm`）、`tcpc_pd`、`pd_adapter` 等厂商节点 |

原厂充电栈的关键事实：

- LK/原厂驱动把 ICHG/CV/IEOC/MIVR/AICR 写入芯片；
- 原厂默认 AICR 只有 500 mA，类型识别后由 `xmusb350`/充电线程抬高；
- 原厂 VINOVP 为 14.5 V，以支持 PE/PD 高压；
- 原厂电池容量/温度/健康来自 `mt6359_gauge`，主线没有对应驱动。

## 三、V192 日志已经证明的事实

日志：`dumps/display-panel-power-v192-20261203/20261203-210342/console-ramoops-2`

| 日志 | 结论 |
|---|---|
| `mt6360 0-0034: PM: ... parent: i2c-0` | MT6360 MFD 在 Linux `i2c-0`、地址 0x34 |
| `mt6360-chg mt6360-chg.3.auto: PM: ...` | 充电器驱动已绑定 |
| `mt6360-tcpc mt6360-tcpc.6.auto: PM: ...` | TCPC 驱动已绑定 |
| `mt6360-regulator mt6360-regulator.5.auto: PM: ...` | MT6360 regulator 子驱动已绑定 |
| `platform mt6360-adc.2.auto: PM: ...` | ADC 平台设备存在，但没有驱动前缀，未绑定 |
| `platform mt6359-auxadc: PM: ...` | AUXADC 平台设备存在，但没有驱动前缀，未绑定 |

这些日志证明 MFD/充电器/TCPC 的 probe 链已打通；不证明充电、
PD 协商、BC1.2 或电池计量已经正常工作。

## 四、当前差距与风险

### 4.1 电池/电量计缺失

- 没有 `battery` power_supply；`/sys/class/power_supply` 只会有
  `mt6360-chg`（如果 probe 成功）。
- 没有 capacity/voltage_now/current_now/temp/health。
- 这会影响需要电池状态的上层策略（充电终止、JEITA、低电关机、
  桌面环境电量显示）。

### 4.2 AICR/输入限流

- 主线不设置 AICR；当前值取决于 LK/芯片默认。
- 原厂默认 500 mA，系统负载较高时可能“插着线也掉电”。
- 主线没有充电策略线程/用户态代理来根据 `usb_type` 抬高 AICR。

### 4.3 VINOVP 与 PD 电压

- 主线默认 6.5 V；原厂 14.5 V。
- 当前 sink PDO 只有 5 V/3 A，所以 6.5 V 对现有 PDO 足够；
  但要支持 9 V/12 V PD，需要同时提高 VINOVP 并增加 sink PDO。

### 4.4 ICHG/CV/IEOC/MIVR 依赖引导器

- 主线驱动不写这些值；当前从 LK 继承 2 A/4.45 V/200 mA/4.4 V。
- 在无 LK 的冷启动或 LK 配置变化时，芯片默认值可能不同。
- 这不是当前故障，但属于可重复启动的缺口。

### 4.5 OTG source 角色

- `usb-otg-vbus` regulator 已注册，但 TCPM connector 没有
  `vbus-supply` 引用它。
- 当前 `try-power-role = "sink"`，source 角色未验证。

### 4.6 BC1.2 路径差异

- 原厂使用外部 `xmusb350`；主线使用 MT6360 内部 BC1.2。
- 需要实机确认 `usb_type` 是否能识别 SDP/CDP/DCP；
  若不能，可能需要补外部芯片驱动或接受 PD-only。

## 五、V195 只读实验

### 5.1 镜像

- 复用 V192 内核：`fe7509512281a135cc6ac01c3d137d902a4571f8118734a6c60b7c3352f65c8b`
- 复用 V192 DTB：`54c190274736d2f6d5b075ab479a1010260d674e7e53c043cfb00f08568cfff4`
- 新 initramfs：只替换 `/init`，不加载 Weston，不挂载 UFS/Arch。
- 镜像：`local-build/v6.18.59-20261203-v195-charger-audit/recovery-mainline-v195-charger-audit.img`
- 镜像 SHA-256：`945389fa8b2b27f82f71c22cc63ae48cfdd148e069ff10416e292655519d1d14`
- recovery 写入前分区 SHA-256：`fd0a8b325ab747e1bff0f40fc8f7548f5c639d197d4ed08dd35a6fc63fddf1ee`
- recovery 写入后分区 SHA-256：`03b4d06429a902bf06125916bf3ed233093ccb0b3c5cffa51997c9367e88449a`
- 刷入记录：`local-build/v6.18.59-20261203-v195-charger-audit/flash-result-v195-20261203-222454.txt`
- 实机结果：`mainline/V195-CHARGER-PD-BATTERY-RESULT.md`

### 5.2 采集内容

- `/sys/class/power_supply/*` 全部属性；
- `/sys/class/typec/*`（port/partner/cable/altmode）；
- `/sys/class/regulator/*`（vusb、usb-otg-vbus、vibr、vtp 等）；
- `/sys/bus/i2c/devices/0-0034`、`0-004e`、`0-001a`、`0-0064`；
- `/sys/bus/platform/drivers/{mt6360-chg,mt6360-tcpc,mt6360-adc,mt6359-auxadc}`；
- `/sys/class/iio/*`、`/sys/class/usb_role/*`；
- `/proc/interrupts` 中的 MT6360/TCPC/MT6359/MTU3 行；
- `/sys/kernel/debug/gpio` 的 GPIO24/25/29/42；
- `/sys/kernel/debug/regulator/regulator_summary`；
- `dmesg` 中 mt6360/tcpci/tcpm/typec/charger/power_supply/battery/auxadc 行。

### 5.3 操作时间线

- 0–30 s：保持 USB-C 不插；
- 30–90 s：插入 USB-C（建议接 PC USB 口或普通 5 V 充电器）；
- 90–120 s：拔出；
- 120–180 s：再次插入；
- 180–240 s：拔出；
- 240 s：自动 `sysrq b` 重启回 Android。

整个测试只读，不写任何 charger/typec/regulator 属性，不写块设备。

## 六、V195 结果判读

| 观测 | 结论 |
|---|---|
| `mt6360-chg` 存在且 `online` 随插拔 0/1 变化 | 充电器检测链工作 |
| `status` 在 `Discharging`/`Charging` 之间变化 | 充电状态上报工作 |
| `usb_type` 能显示 SDP/CDP/DCP | MT6360 BC1.2 可用 |
| `usb_type` 一直 `Unknown` | BC1.2 路径需要外部 xmusb350 或 PD-only |
| `input_current_limit` 约 500000 | 需要 AICR 策略 |
| `constant_charge_current` 约 2000000、`constant_charge_voltage` 约 4450000 | LK 默认值已继承 |
| `typec/port0` 出现且插拔时 `power_role`/`data_role` 变化 | TCPM/TCPC 工作 |
| 有 `port0-partner` 且 `pd_revision` 非空 | PD 协商进入 partner 状态 |
| 没有任何 battery power_supply | 电池计量仍缺失 |
| `mt6359-auxadc`/`mt6360-adc` 仍未绑定 | IIO 电池路径未启用 |

### 6.1 V195 实机结果（2026-12-03）

完整记录见 `mainline/V195-CHARGER-PD-BATTERY-RESULT.md`。摘要：

- `mt6360-chg` 插入时 `online=1`、`status=Charging`、
  `charge_type=Fast`；拔出后 `online=0`、`status=Discharging`。
- `tcpm-source-psy` 插入时 `online=1`、5 V/3 A；
  `port0` 为 `device`/`sink`，`port0-partner` 为 `not_dfp`；
  没有观察到 `pd_revision`，本次只证明 Type-C 5 V/3 A，不证明 PD。
- `mt6360-chg` 的 `usb_type` 始终是 `Unknown`，BC1.2 没有完成
  SDP/DCP/CDP 分类。
- AICR 500 mA、ICHG 500 mA、CV 4.35 V、MIVR 4.5 V、IEOC 250 mA；
  原厂值 500 mA（检测前）/2 A/4.45 V/4.4 V/200 mA 没有生效。
- 没有 battery power_supply；`mt6360-adc`/`mt6359-auxadc` 未绑定。
- `usb-otg-vbus` 存在但 disabled、users=0。
- 启动日志确认 `Failed to parse vinovp in DT, keep default 6.5v`。

## 七、后续最小改动候选（尚未实施）

1. **AICR 策略**：在确认 `input_current_limit` 后，优先用用户态/最小驱动
   把默认输入限流提高到安全值（例如 1.5 A），不要直接照搬原厂 500 mA。
2. **VINOVP/PD PDO**：若要 9 V/12 V PD，给 charger 加
   `richtek,vinovp-microvolt = <14500000>`，并扩展 sink PDO；两者必须一起改。
3. **电池计量**：显式给 PMIC 加 `adc` 子节点，启用
   `CONFIG_MEDIATEK_MT6359_AUXADC=y`，再用 `GENERIC_ADC_BATTERY` 或
   简单 battery 驱动暴露 VBAT/IBAT；容量曲线需要单独审计。
4. **OTG source**：给 TCPM 提供 `vbus-supply = <&usb_otg_vbus>`，
   并确认 MT6360 OTG 与 MTU3 role switch 的时序。
5. **BC1.2**：如果 V195 证明 MT6360 内部 BC1.2 不可用，再评估
   `xmusb350` 驱动或 PD-only 策略。

## 八、未验证

- V195 已实机启动并完成两次插拔；基本充电、Type-C sink 已验证。
- PD 协商未观察到（`pd_revision` 为空）；PD 9 V/12 V 未验证。
- BC1.2 分类未生效（`usb_type=Unknown`）。
- 2 A/4.45 V 策略未验证（V196 目标）。
- 电池电压/电流/容量未验证（V197 目标）。
- OTG source 未验证。
- 带线 suspend/resume 未验证。
