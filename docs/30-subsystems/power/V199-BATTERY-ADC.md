# V199：MT6360 ADC 电池电压/电流验证

日期：2026-12-04

## 目的

V198 证明 `mainline_battery`、Discharging/Charging 和温度都工作，
但 MT6359 AUXADC 的 VBAT/IBAT 是 impedance 原始寄存器值，电压/
电流数值错误。V199 改用 MT6360 充电器 ADC 的 VBAT（通道 4）和
IBAT（通道 6），温度继续用 MT6359 BAT_TEMP。

## 代码与构建

- 提交 `afb0eb2 arm64: dts: mediatek: atom: use MT6360 ADC for battery voltage/current`
- DTS：
  - `mt6360` 下增加 `mt6360_adc: adc`，compatible
    `mediatek,mt6360-adc`，`#io-channel-cells = <1>`；
  - `mainline_battery` 的 `io-channels` 改为
    `<&mt6360_adc 4>, <&mt6360_adc 6>, <&pmic_adc MT6359_AUXADC_BAT_TEMP>`；
  - DT Check 增加 `mediatek,mt6360-adc.yaml`。
- Config：`CONFIG_MEDIATEK_MT6360_ADC=y`（同时保留
  `CONFIG_MEDIATEK_MT6359_AUXADC=y`、`CONFIG_GENERIC_ADC_BATTERY=y`）。
- Build Mainline：run `47247138766`，success。
- DT Check：run `47243897756`，success。

## 产物

- `Image.gz` SHA-256：
  `43ff16d03f8f6393042d12ba6f512a80865b8b40f33d292ab27af85a21495b5f`
- DTB SHA-256：
  `59fc8a25bafbb894504131120e8fe2535cb8da3cec8697ea4ea4978757fdb298`
- recovery 镜像：
  `local-build/v6.18.59-20261204-v199-battery-adc/recovery-mainline-v199-battery-adc.img`
- 镜像 SHA-256：
  `2c0dfeeff14b28209b55ccb4758e05c2a43a32baf6adb2eda5cdb77a2659aed8`
- recovery 写入前：
  `e369b7f36be29e69c85583b2fc476c361c2336719a87e4f229a501e7567651da`
- recovery 写入后：
  `a36cb528752173afde69d3ba8ef882605c94be14df28e3d6f1139dd52c395bde`
- 刷入记录：
  `local-build/v6.18.59-20261204-v199-battery-adc/flash-result-v199-20261204-115331.txt`

## 实机测试内容（待执行）

1. 保持充电器插着或进入 recovery 后插上高功率充电器；
2. 脚本记录 `mainline_battery` 的 voltage_now/current_now/temp/status；
3. 同时记录 MT6360 ADC 的 `in_voltage4_raw/scale`、
   `in_current6_raw/scale`；
4. 记录 MT6359 AUXADC 的 `in_voltage12_raw/scale`、
   `in_current13_raw/scale` 作为对照；
5. 记录 `mt6360-adc`、`mt6359-auxadc`、`generic-adc-battery` 绑定；
6. 约 60 秒后自动 `sysrq b` 回 Android。

## 判读

- `voltage_now` 应在 3.4–4.5 V 范围；
- `current_now` 在充电时应为正、放电时为负（符号由 MT6360 决定，
  需要实机确认）；
- `temp` 应继续在 39–40 °C 附近；
- 如果 MT6360 ADC 的 scale 仍导致 ×1000 错误，日志会直接给出
  raw/scale，下一版只需修正 consumer 或 driver 的 scale。

## 未验证

- V199 实机结果；
- 实际电池电流方向和大小；
- 容量百分比（`adc-battery` 不提供 capacity）；
- BC1.2、PD 9 V/12 V、OTG source。
