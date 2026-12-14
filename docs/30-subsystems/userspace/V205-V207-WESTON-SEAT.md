# V205-V207：Weston/libinput 识别 FT3518

日期：2026-12-04

## 结论

FT3518 已经能被 Weston 的 libinput 识别并关联到 DSI-1 输出。
阻塞点不在触摸驱动，而在测试 rootfs 的 udev 环境：

- V205：直接复用 V129 Weston initramfs。Weston 报
  `warning: no input devices found`，但 FT3518 驱动本身在正常上报
  （含 id=0/1/2/3 多点）。
- V206：尝试在 Arch rootfs 内启动 `systemd-udevd`/`udevadm`，结果
  `udevd=absent`。V89 日志也显示该 rootfs 缺少
  `/usr/lib/systemd/systemd-udevd` 和 `udevadm`。
- V207：不依赖 udevd，直接为 `event1`（`13:65`）生成
  `/run/udev/data/c13:65`：

```text
E:ID_INPUT=1
E:ID_INPUT_TOUCHSCREEN=1
E:ID_INPUT_WIDTH_MM=68
E:ID_INPUT_HEIGHT_MM=151
```

## V207 Weston 日志

```text
event1  - FocalTech FT3518 Touchscreen: is tagged by udev as: Touchscreen
event1  - FocalTech FT3518 Touchscreen: device is a touch device
Touchscreen - FocalTech FT3518 Touchscreen -
  /sys/devices/platform/soc/11f00000.i2c/i2c-1/1-0038/input/input1/event1
libinput: configuring device "FocalTech FT3518 Touchscreen".
input device event1 has no enabled output associated (none named),
  skipping calibration for now.
associating input device event1 with output DSI-1 (none by udev)
```

最后一行表明 libinput 已把触摸设备关联到 DSI-1。`skipping
calibration` 是首次关联前的正常提示，不是失败。

## 证据

- V205：`dumps/weston-touch-v205-20261204/20261204-151633/`
- V206：`dumps/weston-udev-v206-20261204/20261204-152401/`
- V207：`dumps/weston-udevdb-v207-20261204/20261204-161522/`

## 尚未确认

- Wayland 客户端是否实际收到 touch down/motion/up（本轮没有运行
  `weston-simple-touch`）。
- 触摸坐标方向、旋转、边角是否与显示一致。
- 多点同时触摸在 Weston 下是否保持 slot 正确。
- suspend/resume 后 libinput/触摸是否恢复。

## 下一步

1. 在 Weston 启动后运行 `weston-simple-touch`，目视确认触点位置。
2. 对比四角/中心的驱动坐标与屏幕实际位置，确定是否需要旋转或
   `LIBINPUT_CALIBRATION_MATRIX`。
3. 做一轮 s2idle 后触摸恢复测试。
4. 之后再进入物理按键和完整发行版。
