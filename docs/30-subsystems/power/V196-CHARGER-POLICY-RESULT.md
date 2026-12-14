# V196 实机结果：受控充电策略测试（失败）与 V196B 修正

日期：2026-12-03

## V196 结果

镜像：`local-build/v6.18.59-20261203-v196-charger-policy/recovery-mainline-v196-charger-policy.img`

镜像 SHA-256：`52d32870a56aaa6024af607e6adddddbd3dd90da0ef9833999155a2fc1b60b5b`

日志：`dumps/charger-policy-v196-20261203/20261203-231408/console-ramoops-2`

### 失败原因

脚本把 power_supply 路径写成了：

```text
/sys/class/power_supply/mt6360-chg
```

但 V195 日志已经显示实际 class 名称是：

```text
/sys/class/power_supply/mt6360-chg.3.auto
```

因此 V196 的五项策略写入全部失败：

```text
policy_write=input_current_limit value=1500000 rc=1 readback=unavailable
policy_write=constant_charge_current value=2000000 rc=1 readback=unavailable
policy_write=constant_charge_voltage value=4450000 rc=1 readback=unavailable
policy_write=charge_term_current value=200000 rc=1 readback=unavailable
policy_write=input_voltage_limit value=4400000 rc=1 readback=unavailable
```

`ps_boot` 也全部是 `unavailable`，因为同一路径错误。V196 不能用于
判断 2 A/4.45 V 策略是否被硬件接受。

### 仍然有价值的发现

这次使用的是高功率充电器，`tcpm-source-psy` 报告：

```text
tcps_boot=online=1 v=5000000 i=3000000 usb=C [PD] PD_PPS
```

方括号表示当前类型，即 **PD**，不是 V195 那次的 `[C]`。
这说明：

- 高功率充电器确实进入了 USB PD 协商；
- 当前 DTS 的 sink PDO 只有 5 V/3 A，所以 PD 结果是 5 V/3 A；
- `port0-partner` 的 `pd_revision` 仍显示 unavailable，不能只靠
  这个属性判断 PD；`tcpm-source-psy` 的 `usb_type` 更直接。

## V196B 修正

已构建并刷入 V196B：

- 路径改为 `ls -d /sys/class/power_supply/mt6360-chg*`，自动匹配
  `mt6360-chg.3.auto`；
- 日志增加 `power_supply_path=`；
- 插入提示改为 `action=PLUG_USB_C_NOW`；
- 拔出提示改为重复 10 次、每 2 秒一次：
  `action=UNPLUG_USB_C_NOW repeat=0..9`；
- 其余策略值和只写 sysfs 的边界不变。

镜像：`local-build/v6.18.59-20261203-v196b-charger-policy/recovery-mainline-v196b-charger-policy.img`

镜像 SHA-256：`0a54d3c0bd76ff97eb988ccc68305404f40177d0cde4c9783846c12e462c5a15`

写入前 recovery：`78f6d0bac35e8c9113fb72c0e8bb99066516e611f08e10ac897f16a159d88b3d`

写入后 recovery：`5293914dce3c4b75a2789dca7c9b185f194e1631d5d95ec7fbd1edcb734b60cd`

刷入记录：`local-build/v6.18.59-20261203-v196b-charger-policy/flash-result-v196b-20261203-231557.txt`

## V196B 操作

- 最好先插上 5 V/2 A 以上充电器，再手动进 recovery；
- 脚本会立即写入策略并回读；
- 如果已经插着，`online=1`，直接观察 60 秒；
- 60 秒后会重复打印 10 次 `action=UNPLUG_USB_C_NOW`；
  这次即使没看到或没拔，也不影响策略写入和回读结论；
- 之后自动重启回 Android。

## 尚未验证

- V196B 的五项写入是否成功；
- 2 A/4.45 V 策略是否被硬件接受；
- 实际电池充电电流和温升；
- PD 9 V/12 V；
- 电池容量/健康。
