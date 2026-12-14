# V201-V203：FT3518 触摸总线定位与寄存器确认

日期：2026-12-04

## 结论

FT3518 自 V83 起持续在 `0x38` NACK，根因不是复位时序，也不是
`/dev/i2c-0` 的 I2C 控制器故障，而是探针一直打开了错误的适配器：

- `11e00000.i2c`（I2C5，MT6360 所在总线）注册为 `i2c-0`。
- `11f00000.i2c`（I2C0，触摸所在总线）注册为 `i2c-1`。
- `11f01000.i2c`（I2C6，显示 bias）注册为 `i2c-2`。

## V201：先排除复位等待

V201 使用 V87 的 initramfs（复位后等待 300 ms，再每 200 ms 轮询
`0xA3`，最多 2 秒），仍全部返回 ENXIO。内核日志显示 ACK 错误来自
`11e00000.i2c`，证明探针打开的是 I2C5，不是 I2C0。

## V202：按 OF 节点选择触摸适配器

V202 在 init 中枚举 `/sys/bus/i2c/devices/i2c-*` 的 `of_node`：

```text
adapter=i2c-0 of=/sys/firmware/devicetree/base/soc/i2c@11e00000
adapter=i2c-1 of=/sys/firmware/devicetree/base/soc/i2c@11f00000
adapter=i2c-2 of=/sys/firmware/devicetree/base/soc/i2c@11f01000
touch_adapter=i2c-1
```

通过 bind mount 把 `/dev/i2c-1` 覆盖到 `/dev/i2c-0` 后，`I2C_RDWR`
返回 `2`（两条消息都成功），说明触摸已经 ACK。探针当时把“成功”
错误地判断为返回值 0，因此没有打印寄存器值。

## V203：读取芯片寄存器

V203 在本地把探针 `0x400af0` 的“返回值非零即失败”分支临时改为
NOP（仅这一轮诊断使用），然后读取到：

| 寄存器 | 值 | 说明 |
| --- | --- | --- |
| `0xA3` CHIP_ID | `0x54` | FT3518 厂商映射表中的高字节 |
| `0x9F` CHIP_ID2 | `0x52` | FT3518 厂商映射表中的低字节 |
| `0xA6` FW_VER | `0x0a` | 与 Android 下读取一致 |
| `0xA5` POWER_MODE | `0x00` | 正常工作模式 |
| `0xA8` VENDOR_ID | `0x48` | 与 Android 下读取一致 |
| `0xE3` MODULE_ID | `0xff` | 未配置/保留 |

6 次寄存器读取全部成功。VTP 3.3 V enabled、VIO18 1.8 V enabled，
GPIO20 复位释放后 GPIO21 保持高电平（空闲态）。

## 证据

- V201：`dumps/touch-settle-v201-20261204/20261204-132300/`
- V202：`dumps/touch-adapter-v202-20261204/20261204-134624/`
- V203：`dumps/touch-read-v203-20261204/20261204-140609/`

## 后续

1. 修正 `tools/i2cprobe.c` 的成功判断（`I2C_RDWR` 返回消息数，
   2 条消息成功应视为成功），不再依赖二进制补丁。
2. 在正式 DTS 中加入 `i2c@11f00000` 的 FT3518 子节点：
   `reg = <0x38>`、GPIO20 reset、GPIO21 IRQ、VTP `avdd`、
   1080x2400 坐标。
3. 加入最小主线 FT3518 驱动（MT-B、10 点），先验证 probe 和
   evdev 事件，再考虑 suspend/resume 与 Weston seat。
4. 上游 `edt-ft5x06` 不包含 FT3518 compatible，不能只加 alias。
