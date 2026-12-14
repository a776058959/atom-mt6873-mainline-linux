# V195 实机结果：MT6360 充电 / Type-C / PD / 电池只读审计

日期：2026-12-03

镜像：`local-build/v6.18.59-20261203-v195-charger-audit/recovery-mainline-v195-charger-audit.img`

镜像 SHA-256：`945389fa8b2b27f82f71c22cc63ae48cfdd148e069ff10416e292655519d1d14`

写入后 recovery 分区 SHA-256：`03b4d06429a902bf06125916bf3ed233093ccb0b3c5cffa51997c9367e88449a`

日志：`dumps/charger-pd-v195-20261203/20261203-223550/console-ramoops-2`

## 结论

1. **基本充电链路已工作**：`mt6360-chg` 在插入时 `online=1`、
   `status=Charging`、`charge_type=Fast`；拔出后回到 `online=0`、
   `status=Discharging`。`attach_i` 和 `chrdet_ext_evt` IRQ 都随插拔增长。
2. **Type-C sink 已工作**：`port0` 当前角色为 `device`/`sink`，
   `port0-partner` 出现，`tcpm-source-psy` 在插入时报告
   5 V / 3 A。没有观察到 PD partner（`pd_revision` 为空），
   因此这次只证明 Type-C 5 V/3 A，不证明 USB PD 协商成功。
3. **BC1.2 类型识别没有生效**：`mt6360-chg` 的 `usb_type` 始终是
   `Unknown [SDP] DCP CDP`，插入后没有变成 SDP/DCP/CDP。
4. **充电电流仍是芯片默认值**：
   - `input_current_limit = 500000`（AICR 500 mA）
   - `constant_charge_current = 500000`（ICHG 500 mA）
   - `constant_charge_voltage = 4350000`（CV 4.35 V）
   - `input_voltage_limit = 4500000`（MIVR 4.5 V）
   - `charge_term_current = 250000`（IEOC 250 mA）
   - `precharge_current = 150000`
   这些都不是原厂的 2 A / 4.45 V / 4.4 V / 200 mA。
5. **没有电池 power_supply**：`/sys/class/power_supply` 只有
   `mt6360-chg` 和 `tcpm-source-psy-*`，没有 `battery`；
   capacity/voltage_now/current_now/temp/health 都不可用。
6. **ADC 电池路径未启用**：`mt6360-adc` 和 `mt6359-auxadc` 驱动均
   absent；启动日志有 `Failed to locate of_node`。
7. **OTG source 未启用**：`usb-otg-vbus` regulator 存在但
   `state=disabled`、`users=0`；connector 没有 `vbus-supply` 引用它。
8. **VINOVP 仍是 6.5 V**：启动日志明确打印
   `Failed to parse vinovp in DT, keep default 6.5v`。

## 插拔时间线

用户按 heartbeat 操作，实际时间与脚本提示有偏移，但仍覆盖了两次插入和两次拔出。

| 事件 | 时间（内核秒） | 证据 |
|---|---:|---|
| 第一次插入 | ~111 s | `ps_t75` 开始 `online=1` |
| 第一次拔出 | ~138 s | `ps_t100` 回到 `online=0` |
| 第二次插入 | ~164 s | `ps_t125` 开始 `online=1` |
| 第二次拔出 | ~227 s | `ps_t185` 回到 `online=0` |
| 测试结束 | ~288 s | `test_complete=yes`、`sysrq: Resetting` |

IRQ 计数：

- `attach_i`：1（启动）→ 2（第一次插入）→ 2（拔出）→ 3（第二次插入）→ 3（最终）
- `chrdet_ext_evt`：1 → 2（第一次插入）→ 3（第一次拔出）→ 4（第二次插入）→ 5（第二次拔出）
- `mt6360-tcpc`：10 → 17（第一次插入）→ 20（拔出）→ 27（第二次插入）→ 30（最终）

这说明插拔中断和 TCPC 中断都在工作。

## 关键属性快照

### 未插入

```text
mt6360-chg: online=0 status=Discharging charge_type=N/A
            usb_type=Unknown [SDP] DCP CDP
            input_current_limit=500000
            constant_charge_current=500000
            constant_charge_voltage=4350000
            input_voltage_limit=4500000
            charge_term_current=250000
tcpm-source-psy: online=0 voltage_now=0 current_now=0
port0: data_role=device power_role=sink
```

### 插入后

```text
mt6360-chg: online=1 status=Charging charge_type=Fast
            usb_type=Unknown [SDP] DCP CDP
            input_current_limit=500000
            constant_charge_current=500000
            constant_charge_voltage=4350000
tcpm-source-psy: online=1 voltage_now=5000000 current_now=3000000
port0: data_role=device power_role=sink
port0-partner: type=not_dfp accessory_mode=none
```

## 解释

### 为什么 `usb_type` 一直是 Unknown

主线上游 `mt6360_charger.c` 的 `attach_i` 处理函数会立即读取
`USB_STATUS1`，但只有在 `mci->bc12_en` 为真时才处理。`bc12_en`
由 `chrdet_ext_evt` 处理函数在检测到 VBUS 后设置。插拔时两个 IRQ
的先后顺序不固定；如果 `attach_i` 先到，就会看到 `bc12_en=0` 并忽略，
之后 `chrdet_ext_evt` 才打开 BC1.2，但没有再安排一次延迟读取。
这与“IRQ 计数增长、充电状态正确、但 usb_type 不更新”的现象一致。
本次日志没有出现 `bc12 disabled` 的 `dev_warn`，说明更可能是
`USB_STATUS1` 当时仍处于 `NOVBUS`/`UNDER_GOING`，属于检测时序问题，
而不是完全没进 handler。

### 为什么 AICR/ICHG/CV 是默认值

主线上游 `mt6360_charger.c` 的 `mt6360_chg_init_setting()` 不写
ICHG/CV/IEOC/MIVR/AICR。V195 没有写任何 charger 属性，所以读到的是
芯片默认值（或 LK 没有覆盖到的值）：

- 500 mA 输入限流；
- 500 mA 充电电流；
- 4.35 V CV；
- 4.5 V MIVR；
- 250 mA 终止电流。

这解释了为什么“显示 Charging，但充得很慢”。`tcpm-source-psy`
虽然报告 5 V/3 A，但没有任何策略把 3 A 转成 AICR。

### 为什么没有 PD

`port0-partner` 没有 `pd_revision`、`id`、`plug_orientation`，
`tcpm-source-psy` 的 `usb_type` 是 `[C]` 而不是 `[PD]`。
本次插入的源没有进入 PD 协商，或者不是 PD 充电器。当前 DTS 的
sink PDO 也只有 5 V/3 A，所以即使有 PD，也只会请求 5 V。

## 下一步建议

### V196：受控 charger 策略测试（不需要重新编译内核）

复用 V195 内核/DTB，只改 initramfs：

1. 启动后读取 `mt6360-chg` 当前值；
2. 通过 power_supply sysfs 写入原厂安全值：
   - `input_current_limit = 1500000`
   - `constant_charge_current = 2000000`
   - `constant_charge_voltage = 4450000`
   - `charge_term_current = 200000`
3. 回读确认写入生效；
4. 提示用户插入 USB-C，观察 `status`、`charge_type` 和回读值；
5. 不写任何 charger 寄存器，不碰 DTS/内核。

这一步能直接回答：主线上游驱动 + 硬件是否接受 2 A/4.45 V 策略。
如果接受，后续把同样的策略做成最小用户态服务或驱动默认值。

### V197：电池 IIO（需要内核/DTS 修改）

1. 在 PMIC 节点下显式增加
   `adc { compatible = "mediatek,mt6359-auxadc"; #io-channel-cells = <1>; }`；
2. 打开 `CONFIG_MEDIATEK_MT6359_AUXADC=y`；
3. 用 `GENERIC_ADC_BATTERY`（`compatible = "adc-battery"`）消费
   `batt_v`/`batt_i`，先只报告电压/电流/状态；
4. 容量曲线和温度策略后续再做。

### 后续

- PD 9 V/12 V：增加 sink PDO 并把 VINOVP 提到 14.5 V；
- OTG source：给 TCPM 提供 `vbus-supply`；
- BC1.2：如果 V196 仍无法识别 SDP/DCP，考虑在 `chrdet_ext_evt`
  后补一次延迟读取，或评估外部 xmusb350 驱动。

## 未验证

- 2 A/4.45 V 策略是否被硬件接受（V196 目标）；
- PD 9 V/12 V；
- 电池容量/温度；
- OTG source；
- 带线 suspend/resume。
