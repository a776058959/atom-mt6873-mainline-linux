# V196B 实机结果：充电策略写入与 AICR 自动回落

日期：2026-12-03

镜像：`local-build/v6.18.59-20261203-v196b-charger-policy/recovery-mainline-v196b-charger-policy.img`

镜像 SHA-256：`0a54d3c0bd76ff97eb988ccc68305404f40177d0cde4c9783846c12e462c5a15`

日志：`dumps/charger-policy-v196b-20261203/20261203-232447/console-ramoops-2`

## 结论

1. 这次找到了正确的 power_supply 名称：
   `mt6360-chg.3.auto`。脚本的 `power_supply_path` 和所有属性读取都正常。
2. 五项策略写入中，四项被驱动接受并保持：
   - `input_current_limit = 1500000`：写入后立即回读 1500000；
   - `constant_charge_current = 2000000`：回读 2000000，90 秒内保持；
   - `constant_charge_voltage = 4450000`：回读 4450000，保持；
   - `charge_term_current = 200000`：回读 200000，保持；
   - `input_voltage_limit = 4400000`：写入后回读 4500000（未按 4.4 V 生效）。
3. **AICR 在写入后约 40 ms 内从 1.5 A 回落到 200 mA，并在随后
   90 秒内一直保持 200 mA。**
   - `ps_policy_applied`：`aicr=200000`
   - `ps_t0` 到 `ps_final`：全部 `aicr=200000`
   这说明不是驱动拒绝写入，而是芯片/环路主动把 AICR 拉低。
4. ICHG/CV/IEOC 没有被拉回，说明充电电流和 CV 设置本身是有效的；
   问题集中在输入限流 AICR。
5. 高功率充电器确认进入 PD：
   `tcpm-source-psy` 在稳定后显示 `usb=C [PD] PD_PPS`，
   5 V/3 A。当前 DTS 的 sink PDO 只有 5 V/3 A。
6. `usb_type` 仍然是 `Unknown [SDP] DCP CDP`，BC1.2 分类仍未生效。
7. 没有 battery power_supply；电池容量/电压/电流仍不可用。

## 关键日志

```text
power_supply_path=/sys/class/power_supply/mt6360-chg.3.auto
policy_write=input_current_limit value=1500000 rc=0 readback=1500000
policy_write=constant_charge_current value=2000000 rc=0 readback=2000000
policy_write=constant_charge_voltage value=4450000 rc=0 readback=4450000
policy_write=charge_term_current value=200000 rc=0 readback=200000
policy_write=input_voltage_limit value=4400000 rc=0 readback=4500000
ps_policy_applied=... aicr=200000 ... ichg=2000000 cv=4450000 ieoc=200000
ps_t0 ... aicr=200000 ... ichg=2000000 cv=4450000 ieoc=200000
ps_final ... aicr=200000 ... ichg=2000000 cv=4450000 ieoc=200000
tcps_final=online=1 v=5000000 i=3000000 usb=C [PD] PD_PPS
```

## 解释

AICR 从 1.5 A 回落到 200 mA，有两个主要候选：

1. **MIVR 环路**：当前 MIVR 读回 4.5 V。如果高功率充电器在
   1.5 A 时输入电压跌到 4.5 V 以下，MT6360 会主动降低 AICR，
   直到输入电压恢复；200 mA 可能是它找到的稳定点。
2. **AICC**：MT6360 的自动输入电流补偿可能仍在运行，把 AICR
   调到 AICC 测量结果（200 mA）。原厂使用 `aicc_once` +
   `post_aicc`，主线驱动没有实现这套逻辑。

仅凭 V196B 不能区分两者。需要把 MIVR 设为 4.0 V 和 4.5 V，
分别写 1.0 A/1.5 A，观察 AICR 是否仍然回落到 200 mA。

## V197 判别实验

已构建并刷入 V197：

- 不改内核/DTB，只改 initramfs；
- 复用 `mt6360-chg.3.auto` 路径；
- 先写 ICHG 2 A、CV 4.45 V、IEOC 200 mA；
- 依次测试四组：
  1. MIVR 4.0 V + AICR 1.0 A
  2. MIVR 4.5 V + AICR 1.0 A
  3. MIVR 4.0 V + AICR 1.5 A
  4. MIVR 4.5 V + AICR 1.5 A
- 每组写入后立即、1 秒、3 秒各读一次 AICR/MIVR；
- 最后保持最后一组 30 秒，每 5 秒读一次；
- 全程只写 power_supply sysfs，不写寄存器。

镜像：`local-build/v6.18.59-20261203-v197-mivr-aicr/recovery-mainline-v197-mivr-aicr.img`

镜像 SHA-256：`19f041ff2d373f1f59cf54872aa43fd0b160bd1f79375ce0a00e6d781e1bc6df`

写入前 recovery：`5293914dce3c4b75a2789dca7c9b185f194e1631d5d95ec7fbd1edcb734b60cd`

写入后 recovery：`9010a9e31051843f75b5ca7413b6497db621fad203530cf92cd3f75136f33142`

刷入记录：`local-build/v6.18.59-20261203-v197-mivr-aicr/flash-result-v197-20261203-233144.txt`

## V197 操作

- 保持高功率充电器插着；
- 手动进 recovery；
- 不需要拔线，脚本约 45 秒后自动重启；
- 如果 AICR 在 MIVR 4.0 V 下能保持 1.0 A/1.5 A，而在 4.5 V
  下回落到 200 mA，说明是 MIVR 环路；
- 如果四组都回落到 200 mA，说明更可能是 AICC 或芯片内部限流，
  下一步需要内核补丁（禁用 AICC 或实现 AICC-once）。

## 尚未验证

- V197 结果；
- 实际电池充电电流；
- BC1.2 SDP/DCP/CDP；
- PD 9 V/12 V；
- 电池容量/健康。
