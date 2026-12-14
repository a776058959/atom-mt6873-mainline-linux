# V200：adc-battery 微单位修正

日期：2026-12-04

## 根因确认

Android 厂商 MT6360 ADC 的 IIO `input` 值：

```text
in_voltage4_input = 4417500   (µV, 4.4175 V)
in_current6_input = 285000    (µA, 285 mA)
```

这证明 MT6360 ADC 的 processed 值已经是 µV/µA。主线上游
`generic-adc-battery.c` 仍按 mV/mA 处理，又乘了 1000，所以 V199
看到 145 V / 685 A 量级。

## 修正

- 新增 `mainline/patches/0090-power-supply-adc-battery-add-micro-unit-property-v6.18.patch`
  - `drivers/power/supply/generic-adc-battery.c` 增加
    `values_are_micro`；
  - 新 DT 属性 `iio-values-are-micro`；设置后不再对 voltage/current
    乘 1000；
  - `adc-battery.yaml` 增加该 boolean 属性。
- `mainline_battery` 节点设置 `iio-values-are-micro;`。
- 其他 `adc-battery` 用户不设置该属性，行为不变。

## 构建与刷入

- Build Mainline：run `47266651484`，success。
- DT Check：run `47266699728`，状态见 CI（构建时 DTS 已编译通过）。
- `Image.gz` SHA-256：
  `df205506ffcdea6b604e37bf0058f54f9b456f21f746da5210084c789526ab29`
- DTB SHA-256：
  `c26e4bc989e4e5fc7c1634d1c27ecdd259a13c2b593a17c8b98bd151ddb76049`
- V200 recovery 镜像：
  `local-build/v6.18.59-20261204-v200-battery-units/recovery-mainline-v200-battery-units.img`
- 镜像 SHA-256：
  `2cf94decb6ac0102332e06be3296c2788bb1a0d5946d2833e3f1630609c94d0b`
- recovery 写入前：
  `a36cb528752173afde69d3ba8ef882605c94be14df28e3d6f1139dd52c395bde`
- recovery 写入后：
  `58917e3152b1e173601e4735a9888a0425e81f07882fa6e45cdf6877da044c55`
- 刷入记录：
  `local-build/v6.18.59-20261204-v200-battery-units/flash-result-v200-20261204-124518.txt`

## 预期

`mainline_battery` 应报告：

- `voltage_now` 约 3.4–4.5 V；
- `current_now` 约几百 mA 到 2 A；
- `temp` 继续来自 MT6359 BAT_TEMP，约 35–40 °C；
- Charging/Discharging 与插拔一致。

## 实机结果（2026-12-04）

V200 实机通过，单位修正生效：

```text
bat_boot  voltage_now=4295000  current_now=2500     temp=37215 status=Charging
bat_t0    voltage_now=4243750  current_now=1162500  temp=37530 status=Charging
bat_t5    voltage_now=4443750  current_now=317500   temp=37350 status=Charging
bat_t10   voltage_now=4443750  current_now=310000   temp=37350 status=Charging
bat_final voltage_now=4443750  current_now=287500   temp=37305 status=Charging
```

换算：

- 4,443,750 µV = 4.44375 V；
- 287,500 µA = 287.5 mA；
- 37.3 °C。

同时 `mt6360-chg` 保持：

```text
online=1 status=Charging ctype=Fast
aicr=1500000 ichg=2000000 cv=4450000 ieoc=200000
tcpm-source-psy: 5 V / 3 A [PD]
```

这组数据符合 90% 电量下的 CV 收敛：电压接近 4.44 V，电流从
1.16 A 快速降到约 0.29 A。V200 的电池 IIO 单位问题已解决。

日志：`dumps/battery-units-v200-20261204/20261204-125245/console-ramoops-2`

## 尚未验证

- V200 实机 battery 数值（已验证，4.44 V / 0.29 A / 37.3 °C）；
- 实际电流方向和大小；
- DT Check 最终结果；
- BC1.2、PD 9 V/12 V、OTG source。
