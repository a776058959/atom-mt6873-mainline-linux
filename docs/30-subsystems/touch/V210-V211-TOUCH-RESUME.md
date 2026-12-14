# V210-V211：FT3518 suspend/resume 触摸恢复

日期：2026-12-04

## 结论

FT3518 在 s2idle 进入/退出后能恢复触摸。两次测试的 post-capture
都收到大量 evdev 事件：

- V210：post 531 条，IRQ 92→556。
- V211：post 568 条，`sysrq b` 自动重启成功。

但两次 s2idle 窗口都只有约 1.18 秒，没有达到 15 秒。原因是
唤醒源提前触发，不是触摸驱动失败：

- V210：`rtc rtc0: alarm IRQ fired` 在 suspend 后约 0.3 秒触发，
  属于已知的 RTC alarm 提前触发问题。
- V211：去掉 RTC alarm，改用电源键；`pm_wakeup_irq=241`，
  `wakeup_count` 8→9。241 是 PMIC 父中断，具体子中断（电源键/
  PMIC 其他事件）仍待确认。

## V210 关键日志

```text
irq_before=0
pre_capture=end
irq_after_pre=91
suspend=enter   12.092
suspend=resume  13.271
irq_after_resume=92
ev_post=...     14.207 起
irq_after_post=556
```

RTC：

```text
12.389904 rtc rtc0: alarm IRQ fired
12.395619 rtc rtc0: resume irqen=000c ...
```

## V211 关键日志

```text
irq_after_pre=51
suspend=enter   12.075
suspend=resume  13.259
pm_wakeup_irq=241
wakeup_count_before=8
wakeup_count_after=9
irq_after_resume=52
post_capture=start
ev_post=...     14.838 起，共 568 条
log_complete=yes reboot=sysrq_b
```

## 已确认

- 触摸驱动的 `SYSTEM_SLEEP_PM_OPS` suspend/resume 路径执行后，
  FT3518 仍能产生中断和 evdev 事件。
- 屏幕在 resume 后能重新亮起。
- `sysrq b` 可以直接重启且保留 console-ramoops 日志。

## 未确认

- 真正的 15 秒以上 s2idle 后触摸是否仍恢复。
- IRQ 241 对应的具体 PMIC 子中断。
- 多次连续 s2idle 后触摸是否稳定。

## 证据

- V210：`dumps/touch-resume-v210-20261204/20261204-182411/`
- V211：`dumps/touch-resume-key-v211-20261204/20261204-183406/`
- V212：`dumps/key-diag-v212-20261204/20261204-184715/`

## V212：唤醒源定位

V212 在 suspend 前抓了 15 秒 `event0`，并打印 IRQ 映射和
`suspend_stats`：

```text
irq_map=241: 0 mt-eint 214 Level mt6358-irq
irq_map=253: 0 mt6358-irq 64 Edge mt6397-rtc
irq_map=254: 0 mt6358-irq 48 Edge mtk-pmic-keys
irq_map=256: 0 mt6358-irq 50 Edge mtk-pmic-keys
```

15 秒 `key_capture` 内没有任何 `key_ev=` 事件。suspend 后
0.3 秒仍出现：

```text
27.562 mt6397 ... pmic: irq top_status=0004
27.562 mt6397 ... pmic: sp top=2 sta_reg=091c status=0001
27.765 ... sp top=2 status=0004
```

即 IRQ 241 是 PMIC 父中断，`top=2` 是 PMIC 按键组；但按键
采集窗口内没有输入事件。剩余可能是：

- 用户在 15 秒采集窗口之后的 10 秒 touch pre-capture 内按过
  电源键（这段时间没有抓 event0）。
- PMIC 按键 IRQ/状态位在 suspend 时被错误置位。

触摸 resume 本身仍然正常；该问题归入物理按键/PMIC 按键线。

## 下一步

1. 查 IRQ 241 的 `/proc/interrupts` 名称和 PMIC 子中断。
2. 用“等待 15 秒后再按电源键”的方式复测，确认不是按键提前触发。
3. 触摸线可以转入物理按键/完整发行版；RTC 提前唤醒单独跟踪。
