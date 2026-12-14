# V204：FT3518 最小主线驱动与 evdev 实机验证

日期：2026-12-04

## 构建

- Build Mainline run `47282757751`：success。
- DT Check run `47282793785`：success。
- 内核：`66006cb7feaef4e385a2de9ac6149468547fc276dacfabaa093f86cd4ddfda77`
  （`Image.gz`）。
- DTB：`faa7c5481c3b1becb0bb7964cce71502b507c5ec1d1a88cb2a5c51f5fb64c122`。
- recovery 镜像：
  `455ee32cf21c63c4c15432eb85b4a362d420b15c82b62534c0b7f5b2c4915b92`。

## 驱动

新增 `drivers/input/touchscreen/focaltech_ft3518.c`：

- I2C 地址 0x38，`focaltech,ft3518`。
- GPIO20 复位（低 20 ms、释放后 100 ms）。
- GPIO21 下降沿中断，threaded IRQ。
- `avdd` 取自 MT6360 LDO2（VTP 3.3 V）。
- 10 点 MT-B，坐标 1080x2400。
- 读取 0xA3/0x9F 校验 chip ID（0x54/0x52）。
- 从 0x00 读取 3 字节状态 + 10×6 字节触点数据。

## 实机日志

```text
input: FocalTech FT3518 Touchscreen as
  /devices/platform/soc/11f00000.i2c/i2c-1/1-0038/input/input1
ft3518 1-0038: FT3518 touchscreen registered, 1080x2400
```

`/proc/bus/input/devices` 显示：

```text
I: Bus=0018 Vendor=000e Product=3518 Version=0001
N: Name="FocalTech FT3518 Touchscreen"
H: Handlers=event1
B: PROP=2
B: EV=b
B: KEY=400 0 0 0 0 0
B: ABS=261800000000003
```

25 秒 evdev 抓取（`/dev/input/event1`）得到完整事件序列：

- `EV_ABS ABS_MT_TRACKING_ID`
- `EV_ABS ABS_MT_POSITION_X/Y`
- `EV_KEY BTN_TOUCH`
- `EV_SYN SYN_REPORT`

驱动侧同时打印，例如：

```text
ft3518 1-0038: touch id=0 x=192 y=1472 event=2
ft3518 1-0038: touch id=0 x=168 y=1417 event=2
ft3518 1-0038: touch id=0 x=219 y=1546 event=2
```

evdev 中的 X 值与驱动日志一致（`0xc0` = 192），说明
input 上报路径和坐标解析都正确。抓取在 25 秒后正常结束，
没有 I2C 错误；随后由 init 触发受控 panic 保存日志。

## 证据

`dumps/touch-driver-v204-20261204/20261204-150831/`

## 已确认与未确认

已确认：

- 主线内核能独立完成 FT3518 上电、复位、chip ID 校验和中断注册。
- evdev 能收到单点的 down/contact/up 和坐标事件。
- 触摸驱动与现有 I2C0、VTP、pinctrl、display 链路共存。

未确认：

- 多点同时触摸和 slot 释放的长时间稳定性。
- 坐标方向/旋转是否与 Weston 输出一致。
- suspend/resume 后触摸是否恢复（驱动已加 sleep/reset 路径，但未实测）。
- 与 Weston seat/libinput 的实际桌面交互。

## 下一步

1. 在 Weston 诊断镜像中确认 libinput 能识别 FT3518 并产生 pointer/touch 事件。
2. 做 5 点/10 点同时触摸和快速抬手测试。
3. 做 s2idle 一轮后触摸是否恢复的测试。
4. 视需要把驱动的 `dev_info_ratelimited` 降为 `dev_dbg`，避免正式镜像刷日志。
