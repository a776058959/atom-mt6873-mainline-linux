# V198 计划：MT6359 AUXADC + adc-battery 电池 IIO

日期：2026-12-03

状态：**未实施**。需要修改正式 DTS/config，并提交/推送触发 CI；
提交前需要用户确认。

## 目标

让主线系统出现一个 `battery` power_supply，至少提供：

- `voltage_now`
- `current_now`
- `temp`
- `status`（Charging/Discharging，依赖 `power-supplies` 链接）

不承诺容量百分比；`adc-battery` 驱动本身不计算 capacity。

## 现有证据

- `mt6359-auxadc` 驱动支持 `mediatek,mt6359-auxadc`，通道包括
  `MT6359_AUXADC_VBAT`（12）、`MT6359_AUXADC_IBAT`（13）、
  `MT6359_AUXADC_BAT_TEMP`（1）。
- 当前 V192 内核中 `CONFIG_MEDIATEK_MT6359_AUXADC=m`，initramfs
  没有加载模块；V195/V196B/V197 日志中该设备显示 `absent`。
- 当前 atom DTS 的 PMIC 节点没有 `adc` 子节点；启动日志出现
  `mt6359-auxadc: Failed to locate of_node [id: -1]`。
- `adc-battery` 驱动 compatible 为 `adc-battery`，通过
  `io-channel-names = "voltage", "current", "temperature"` 获取通道，
  并通过 `power-supplies` 判断充电状态。
- `adc-battery` binding 要求 `monitored-battery` 指向一个
  `simple-battery` 节点。

## DTS 修改

文件：`atom-mainline-linux/mainline/mt6873-atom-usb.dts`

### 1. 增加 include

```dts
#include <dt-bindings/iio/adc/mediatek,mt6359-auxadc.h>
```

### 2. 给 charger 节点加 label

```dts
mt6360_charger: charger {
    compatible = "mediatek,mt6360-chg";
    ...
};
```

### 3. PMIC 下增加 ADC 节点

```dts
pmic: pmic {
    compatible = "mediatek,mt6359";
    ...

    pmic_adc: adc {
        compatible = "mediatek,mt6359-auxadc";
        #io-channel-cells = <1>;
    };

    regulators { ... };
    rtc { ... };
    keys { ... };
};
```

### 4. 根节点增加 battery profile 和 adc-battery

```dts
battery_profile: battery-profile {
    compatible = "simple-battery";
    device-chemistry = "lithium-ion";
    voltage-min-design-microvolt = <3400000>;
    voltage-max-design-microvolt = <4450000>;
    charge-full-design-microamp-hours = <4520000>;
    constant-charge-current-max-microamp = <2000000>;
    constant-charge-voltage-max-microvolt = <4450000>;
};

battery: battery {
    compatible = "adc-battery";
    io-channels = <&pmic_adc MT6359_AUXADC_VBAT>,
                  <&pmic_adc MT6359_AUXADC_IBAT>,
                  <&pmic_adc MT6359_AUXADC_BAT_TEMP>;
    io-channel-names = "voltage", "current", "temperature";
    monitored-battery = <&battery_profile>;
    power-supplies = <&mt6360_charger>;
};
```

说明：

- `voltage-min/max-design` 和 `charge-full-design` 使用该机
  4520 mAh 电池的通用值；不用于精确容量。
- `constant-charge-*` 与 V197 验证的策略一致。
- `power-supplies` 让 `adc-battery` 能看到 `mt6360-chg` 作为供电源，
  从而在插入时报告 Charging。

## Config 修改

文件：`atom-mainline-linux/mainline/configs/atom-ufs-drivers.config`

```text
CONFIG_MEDIATEK_MT6359_AUXADC=y
CONFIG_GENERIC_ADC_BATTERY=y
```

`CONFIG_IIO=y` 和 `CONFIG_POWER_SUPPLY=y` 已由 defconfig 提供。

## 验证

1. CI Build Mainline：`Image.gz`、`mt6873-atom-usb.dtb` 编译成功；
2. CI DT Check：`adc-battery.yaml`、`battery.yaml` schema 通过；
3. 实机 recovery：
   - `mt6359-auxadc` 驱动绑定，出现 IIO device；
   - `/sys/class/power_supply/battery` 出现；
   - `voltage_now` 在 3.4–4.45 V 范围；
   - `current_now` 在充电/放电时符号合理；
   - `temp` 在室温附近；
   - 插入/拔出时 `status` 在 Charging/Discharging 之间变化；
4. 同时运行 `tools/charger-policy.sh`，确认 AICR 1.5 A 保持。

## 风险

- 厂商 dtbo 可能已经添加了另一个 `mt635x-auxadc` 节点；需要在
  合并后的 DTB 上确认没有重复/冲突。
- `adc-battery` 只报告电压/电流/温度，不提供精确 capacity；
  电量百分比需要后续 OCV 表或专用 gauge 驱动。
- `IBAT` 的符号和比例需要实机校准；如果符号相反，`current_now`
  可能显示充电为正/放电为负，需要调整。
- `BAT_TEMP` 的换算由 IIO 驱动提供；需要用室温交叉验证。

## 需要用户确认

该计划需要修改公开仓库的 DTS/config 并提交/推送触发 CI。
在用户明确同意前不执行 commit/push。

## 构建与刷入结果（2026-12-04）

用户已同意 commit/push。

- 公开提交：
  - `58aa2e1 tools: add MT6360 charger policy helper`
  - `9bb0eae arm64: dts: mediatek: atom: add MT6359 ADC battery`
  - `93a80df arm64: dts: mediatek: atom: use underscore battery node names`
  - `1716591 arm64: dts: mediatek: atom: add battery nodes under root reference`
  - `e8d8ba7 ci: validate atom battery bindings`
- Build Mainline：run `47145269930`，commit `1716591`，success。
- DT Check：run `47147003395`，commit `e8d8ba7`，success；
  已把 `mediatek,mt6359-auxadc.yaml`、`adc-battery.yaml`、
  `battery.yaml` 加入 DT Check 的 schema 列表。
- `Image.gz` SHA-256：
  `61488320624396e1f5cac04ed268a21b849c9bbd372591d636053f504bfec94f`
- DTB SHA-256：
  `c5b9fcfbd6d0513d59927c1c02ea4d7d2dfe74604fe5fdde827a6dbc69675a53`
- V198 recovery 镜像：
  `local-build/v6.18.59-20261204-v198-battery-iio/recovery-mainline-v198-battery-iio.img`
- 镜像 SHA-256：
  `08366f89b44fe3d788d8b778cc3c275bf95f59fb9cd5228b2745019687457ba1`
- recovery 写入前：
  `9010a9e31051843f75b5ca7413b6497db621fad203530cf92cd3f75136f33142`
- recovery 写入后：
  `e369b7f36be29e69c85583b2fc476c361c2336719a87e4f229a501e7567651da`
- 刷入记录：
  `local-build/v6.18.59-20261204-v198-battery-iio/flash-result-v198-20261204-002844.txt`

构建和刷入已完成；实机电池 IIO 测试尚未执行。下次测试时：

1. 先拔掉充电器，关机，音量上 + 电源进入 recovery；
2. 脚本等待 `mainline_battery` 出现并记录 Discharging；
3. 看到重复的 `action=PLUG_USB_C_NOW` 后插入高功率充电器；
4. 观察 `battery` 的 voltage_now/current_now/temp/status 和
   `mt6359-auxadc`/`adc-battery` 绑定；
5. 约 60 秒后自动 `sysrq b` 回 Android。
