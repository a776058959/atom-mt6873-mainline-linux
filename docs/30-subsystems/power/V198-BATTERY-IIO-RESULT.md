# V198 实机结果：battery power_supply 出现，但 MT6359 VBAT/IBAT 单位不对

日期：2026-12-04

镜像：`local-build/v6.18.59-20261204-v198-battery-iio/recovery-mainline-v198-battery-iio.img`

镜像 SHA-256：`08366f89b44fe3d788d8b778cc3c275bf95f59fb9cd5228b2745019687457ba1`

日志：`dumps/battery-iio-v198-20261204/20261204-092324/console-ramoops-2`

## 成功部分

1. `/sys/class/power_supply/mainline_battery` 出现。
2. 未插充电器时 `status=Discharging`；插入高功率充电器后变为
   `status=Charging`。
3. `mt6359-auxadc` 驱动已绑定：
   `/sys/bus/platform/drivers/mt6359-auxadc` 下有 `mt6359-auxadc`。
4. `adc-battery` 驱动实际绑定的是平台驱动名
   `generic-adc-battery`（V198 脚本检查的是 `adc-battery`，所以日志
   显示 absent，但 `mainline_battery` 已经注册，说明驱动工作）。
5. `temp` 读数合理：约 39.3–39.8 °C。
6. `mt6360-chg` 策略写入成功并保持：
   `aicr=1500000`、`ichg=2000000`、`cv=4450000`、`ieoc=200000`；
   `tcpm-source-psy` 5 V/3 A `[PD]`。

## 失败部分

`mainline_battery` 的电压/电流值完全不合理：

```text
bat_boot  voltage_now=1544850912 current_now=-1090660416 temp=39780
bat_t0    voltage_now=1064649024 current_now=345098112  temp=39825
bat_t5    voltage_now=-237818272 current_now=-1559134592 temp=39600
bat_t10   voltage_now=-231518272 current_now=-1804834592 temp=39510
bat_final voltage_now=-218918272 current_now=1847532704 temp=39060
```

`1544850912 µV` 相当于 1544 V；负电压和 ±1000 A 级电流更不可能。

## 原因

V198 的 `adc-battery` 使用的是 MT6359 AUXADC 的 `VBAT`/`IBAT`
通道。主线上游 `mt6359-auxadc.c` 的这两个通道走
`mt6359_read_imp()`，返回的是 `PMIC_AUXADC_IMP3` /
`PMIC_FGADC_R_CON0` 的原始寄存器值，而不是已经换算好的 mV/mA。
IIO scale 又是 `r_ratio * vref_mV / denominator`（VBAT 为
7 * 1800 / 2 = 6300），`adc-battery` 再乘 1000，于是得到
1.5e9 µV 量级的错误值。

这不是 `adc-battery` 的问题，而是 MT6359 impedance 通道不适合直接
给 `adc-battery` 当电压/电流源。温度通道 BAT_TEMP 的换算正常，
所以温度合理。

## 修正方向

改用 MT6360 充电器自己的 ADC：

- MT6360 ADC 有 VBAT/IBAT/VSYS/IBUS/TEMP_JC/TS 等通道，
  驱动 `mt6360-adc.c` 自带 scale；
- MT6360 是实际充电器，VBAT/IBAT 更接近电池端；
- MT6359 BAT_TEMP 继续用于温度。

## V199

已修改：

- 在 `mt6360` 节点下增加
  `mt6360_adc: adc { compatible = "mediatek,mt6360-adc"; #io-channel-cells = <1>; };`
- `CONFIG_MEDIATEK_MT6360_ADC=y`
- `mainline_battery` 改为：
  - `io-channels = <&mt6360_adc 4>, <&mt6360_adc 6>, <&pmic_adc MT6359_AUXADC_BAT_TEMP>`
  - 通道 4 = VBAT，6 = IBAT
- DT Check 增加 `mediatek,mt6360-adc.yaml`

V199 initramfs 会同时记录：

- `mainline_battery` 的 voltage/current/temp/status；
- MT6360 ADC 的 `in_voltage4_raw/scale`、`in_current6_raw/scale`；
- MT6359 AUXADC 的 `in_voltage12_raw/scale`、`in_current13_raw/scale`；
- `mt6360-adc` / `mt6359-auxadc` / `generic-adc-battery` 绑定；
- dmesg。

## 尚未验证

- V199 构建和实机结果；
- MT6360 ADC 的 scale 是否给出合理 3.4–4.5 V；
- 实际电池电流方向/大小；
- 容量百分比（`adc-battery` 不提供 capacity）。
