# V196：受控充电策略测试

日期：2026-12-03

> 实机结果：V196 因 power_supply 路径写成 `mt6360-chg` 而不是
> `mt6360-chg.3.auto`，五项写入全部失败；详见
> `mainline/V196-CHARGER-POLICY-RESULT.md`。已修正为 V196B，
> 使用 `mt6360-chg*` 自动匹配，并重复打印拔出提示。

## 目的

V195 证明主线 MT6360 充电器能检测插入并进入 `Charging`，但
AICR/ICHG/CV/IEOC 仍是芯片默认值（500 mA / 500 mA / 4.35 V /
250 mA）。V196 只通过 power_supply sysfs 写入原厂安全值，验证
上游驱动和硬件是否接受更高充电策略；不修改内核、DTS 或 charger
寄存器。

## 写入值

| 属性 | 写入值 | 原厂参考 |
|---|---:|---:|
| `input_current_limit`（AICR） | 1,500,000 µA | 检测后抬高，默认 500 mA |
| `constant_charge_current`（ICHG） | 2,000,000 µA | 2,000,000 µA |
| `constant_charge_voltage`（CV） | 4,450,000 µV | 4,450,000 µV |
| `charge_term_current`（IEOC） | 200,000 µA | 200,000 µA |
| `input_voltage_limit`（MIVR） | 4,400,000 µV | 4,400,000 µV |

目标设备：`/sys/class/power_supply/mt6360-chg`。

## 流程

1. 启动后读取初始值；
2. 写入上表五项并逐项回读；
3. 最多等待 60 秒，提示插入 USB-C（建议 5 V/2 A 以上充电器，
   不要用 PC USB 口）；
4. 插入后观察 60 秒的 `online`、`status`、`charge_type`、
   `usb_type`、AICR/ICHG/CV/IEOC，以及 `tcpm-source-psy` 的
   电压/电流；
5. 提示拔出，最终快照后 `sysrq b` 回 Android。

## 安全边界

- 只写 power_supply sysfs，不写 I2C/寄存器；
- 写入值全部来自原厂 DT（2 A/4.45 V/200 mA/4.4 V）和保守的
  1.5 A 输入限流；
- 电池当前约 88%，测试只持续约 1–2 分钟；
- 重启后芯片和驱动重新初始化，写入值不会持久化；
- 如果写入被驱动拒绝，脚本记录 `rc` 和回读值，不重试。

## 镜像

- 复用 V192 内核/DTB；
- 镜像：`local-build/v6.18.59-20261203-v196-charger-policy/recovery-mainline-v196-charger-policy.img`
- 镜像 SHA-256：`52d32870a56aaa6024af607e6adddddbd3dd90da0ef9833999155a2fc1b60b5b`
- 写入前 recovery：`03b4d06429a902bf06125916bf3ed233093ccb0b3c5cffa51997c9367e88449a`
- 写入后 recovery：`78f6d0bac35e8c9113fb72c0e8bb99066516e611f08e10ac897f16a159d88b3d`
- 刷入记录：`local-build/v6.18.59-20261203-v196-charger-policy/flash-result-v196-20261203-224432.txt`

V196B 修正镜像：

- 镜像：`local-build/v6.18.59-20261203-v196b-charger-policy/recovery-mainline-v196b-charger-policy.img`
- 镜像 SHA-256：`0a54d3c0bd76ff97eb988ccc68305404f40177d0cde4c9783846c12e462c5a15`
- 写入前 recovery：`78f6d0bac35e8c9113fb72c0e8bb99066516e611f08e10ac897f16a159d88b3d`
- 写入后 recovery：`5293914dce3c4b75a2789dca7c9b185f194e1631d5d95ec7fbd1edcb734b60cd`
- 刷入记录：`local-build/v6.18.59-20261203-v196b-charger-policy/flash-result-v196b-20261203-231557.txt`

## 结果判读

| 观测 | 结论 |
|---|---|
| 五项写入 `rc=0` 且回读等于目标 | 驱动接受策略 |
| `input_current_limit` 回读 1500000 | AICR 写入生效 |
| `constant_charge_current` 回读 2000000 | ICHG 写入生效 |
| `constant_charge_voltage` 回读 4450000 | CV 写入生效 |
| 插入后 `status=Charging` 且 `charge_type=Fast` | 充电状态正常 |
| `tcpm-source-psy` 5 V/3 A | Type-C 源能力可见 |
| `usb_type` 仍 Unknown | BC1.2 分类问题仍在，与本测试独立 |

## 未验证

- 实际电池充电电流是否达到 2 A（没有电池电流计）；
- 充电温升和长期稳定性；
- PD 9 V/12 V；
- 电池容量/健康；
- 带线 suspend/resume。
