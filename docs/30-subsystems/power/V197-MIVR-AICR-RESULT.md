# V197 实机结果：AICR 1.5 A 可以保持，关键是写入顺序

日期：2026-12-03

镜像：`local-build/v6.18.59-20261203-v197-mivr-aicr/recovery-mainline-v197-mivr-aicr.img`

镜像 SHA-256：`19f041ff2d373f1f59cf54872aa43fd0b160bd1f79375ce0a00e6d781e1bc6df`

日志：`dumps/charger-mivr-v197-20261203/20261203-233835/console-ramoops-2`

## 结论

1. **AICR 1.0 A 和 1.5 A 都能保持**，在四组测试中都没有回落到
   200 mA：
   - MIVR 4.0 V + AICR 1.0 A：1.0 A 保持到 3 s；
   - MIVR 4.5 V + AICR 1.0 A：1.0 A 保持到 3 s；
   - MIVR 4.0 V + AICR 1.5 A：1.5 A 保持到 3 s；
   - MIVR 4.5 V + AICR 1.5 A：1.5 A 保持到 3 s。
2. 最后一组继续保持了 30 秒：
   - `ps_hold0` 到 `ps_final` 全部 `aicr=1500000`；
   - `ichg=2000000`、`cv=4450000`、`ieoc=200000` 同时保持；
   - `status=Charging`、`charge_type=Fast`；
   - `tcpm-source-psy` 全程 5 V/3 A、`[PD]`。
3. `input_voltage_limit` 写 4.0 V 后回读仍是 4.5 V，说明当前驱动/
   硬件没有把 MIVR 改到 4.0 V；但 AICR 仍能保持，所以这次不需要
   依赖 MIVR 4.0 V。
4. V196B 中 AICR 从 1.5 A 掉到 200 mA，和 V197 的差别主要是
   **写入顺序**：
   - V196B：先写 AICR，再写 ICHG/CV/IEOC/MIVR；MIVR 写入后
     AICR 变成 200 mA；
   - V197：先写 ICHG/CV/IEOC，再写 MIVR，最后写 AICR；
     AICR 保持 1.5 A。
   目前最合理的解释是：MIVR 写入会触发一次输入电流/AICC 重新评估，
   如果 AICR 已经先写好，就会被这次评估覆盖；把 AICR 放到最后写，
   就能避开这次覆盖。
5. 高功率充电器确认 PD 5 V/3 A（`tcpm-source-psy` 为 `[PD]`）。
6. `usb_type` 仍是 Unknown，BC1.2 分类仍未生效。
7. 没有 battery power_supply；实际电池电流/容量仍不可测。

## 关键日志

```text
write=constant_charge_current value=2000000 rc=0 readback=2000000
write=constant_charge_voltage value=4450000 rc=0 readback=4450000
write=charge_term_current value=200000 rc=0 readback=200000
case_mivr400_aicr1000_begin mivr=4000000 aicr=1000000
write=input_voltage_limit value=4000000 rc=0 readback=4500000
write=input_current_limit value=1000000 rc=0 readback=1000000
ps_input_current_limit_now ... aicr=1000000 ...
ps_input_current_limit_1s ... aicr=1000000 ...
ps_input_current_limit_3s ... aicr=1000000 ...
...
case_mivr450_aicr1500_begin mivr=4500000 aicr=1500000
write=input_voltage_limit value=4500000 rc=0 readback=4500000
write=input_current_limit value=1500000 rc=0 readback=1500000
ps_input_current_limit_now ... aicr=1500000 ...
ps_input_current_limit_1s ... aicr=1500000 ...
ps_input_current_limit_3s ... aicr=1500000 ...
ps_hold0 ... aicr=1500000 ...
ps_hold5 ... aicr=1500000 ...
...
ps_final ... aicr=1500000 ... status=Charging ctype=Fast
tcps_final=online=1 v=5000000 i=3000000 usb=C [PD] PD_PPS
test_complete=yes
rebooting=sysrq_b
```

## 实用策略

不需要内核补丁就能让 AICR 1.5 A 生效，只要按以下顺序写：

1. `constant_charge_current = 2000000`
2. `constant_charge_voltage = 4450000`
3. `charge_term_current = 200000`
4. 最后写 `input_current_limit = 1500000`

并且每次插入/重新插入后重新应用一次。建议做成一个小的
power_supply 监控脚本/服务：检测 `mt6360-chg.3.auto/online` 变为 1，
按上述顺序写入，然后每 5 秒复查一次 AICR；如果被改写就重写。

已新增用户态脚本：

- `atom-mainline-linux/tools/charger-policy.sh`
- 已用 `bash -n` 做语法检查；
- 只写 power_supply sysfs，AICR 最后写，插入后重应用；
- 尚未在完整系统/initramfs 中实机运行。

## 下一步

1. 把上述顺序固化成 `tools/charger-policy.sh`（用户态，不写寄存器）；
2. 电池 IIO：给 PMIC 增加 `adc` 子节点，启用
   `CONFIG_MEDIATEK_MT6359_AUXADC=y`，用 `adc-battery` 暴露
   VBAT/IBAT；
3. BC1.2 分类仍未生效，后续再评估 MT6360 BC1.2 时序或外部
   xmusb350；
4. PD 9 V/12 V 需要增加 sink PDO 并提高 VINOVP。

## 尚未验证

- 重新插拔后 AICR 是否会被重置；
- 实际电池充电电流和温升；
- 长期充电稳定性；
- 电池容量/健康；
- BC1.2；
- PD 9 V/12 V。
