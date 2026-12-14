# Arch rootfs 与输入硬件只读调查

日期：2026-11-29  
设备当前状态：原厂 Android，`sys.boot_completed=1`

## 调查方法

- 通过 Android root shell 把 `/dev/block/by-name/cust`（`/dev/block/sdc58`）
  临时挂载为 ext4 只读、`noload`，检查后立即卸载。
- 输入设备信息来自 Android 当前 sysfs、`getevent -pl`、
  `/proc/bus/input/devices` 和 `/proc/device-tree`。
- 驱动型号来自当前设备的 `atom_user_defconfig`、原厂 4.14 Git 对象和
  `focaltech_config.h`，不是根据屏幕或市场名称推断。

## Arch rootfs

```text
partition       /dev/block/sdc58 (cust)
size            1,080,033,280 bytes
filesystem      ext4
distribution    Arch Linux ARM
systemd binary  /usr/lib/systemd/systemd
systemd version 257 (257.13-1~deb13u1)
```

systemd 二进制在原厂 Android 内核上通过只读 chroot 执行
`/usr/lib/systemd/systemd --version` 成功，证明文件本身及其 loader/共享库
可加载。

当前 rootfs 不能直接通过普通 `/sbin/init` 启动：

```text
/sbin -> usr/bin
/sbin/init -> /usr/bin/init
/usr/bin/init 不存在
```

rootfs 中保留了先前厂商 4.14 的 P2 bring-up 文件：

```text
/p2-stage2.sh
/p2-nosys.sh
/p2-gui.sh
/p2-screen.service
/p2-log-early.service
/p2-log-multi.service
```

`p2-stage2.sh` 是可作为 PID 1 运行的自定义 shell。它包含 systemd 分支，但只有
`/p2-use-systemd` 存在时才执行 `/usr/lib/systemd/systemd`。本次只读挂载时该标记
不存在，因此当前实际设计不是直接 systemd 启动。

`p2-gui.sh` 引用了 `/usr/bin/seatd`、`/usr/bin/weston` 和
`/usr/bin/weston-terminal`，但这些文件不在当前 rootfs 中。V79-V82 的 Weston
来自 initramfs 中独立的 `/weston-pkg` bind mount，不等于 Arch rootfs 已安装
Weston。

现有 systemd 配置启用了 `systemd-networkd`、`sshd`、`p2-screen.service` 和
USB serial-getty。是否能在主线内核上完成 multi-user boot 仍需专用镜像验证。

## 触摸和按键

Android 当前活动输入设备：

```text
event0  ACCDET
event1  mtk-kpd
event2  aw8624_haptic
event3  fts_ts
```

FocalTech 触摸设备：

```text
driver              fts_ts
OF compatible       focaltech,focal
I2C bus/address     I2C0 / 0x38
OF path             /i2c0@11f00000/focaltech@38
status              okay
coordinate range    0..1079 x 0..2399
interrupt parent    pio
interrupt           GPIO21, IRQ_TYPE_EDGE_FALLING
reset               GPIO20
power supply        mt_pmic_vtp_ldo_reg
display coordinates (0, 0, 1080, 2400)
```

Goodix `gt9886@5d` 在同一个 I2C0 总线上存在，但原厂 DT 状态为 `disabled`；
Android 当前也没有 Goodix 输入节点。

原厂配置选择：

```text
CONFIG_TOUCHSCREEN_FTS=y
CONFIG_TOUCHSCREEN_FTS_FOD=y
```

`drivers/input/touchscreen/focaltech_touch/focaltech_config.h` 明确设置：

```c
#define FTS_CHIP_TYPE _FT3518
```

因此当前面板对应的是 FocalTech FT3518 私有驱动路径。上游
`edt-ft5x06` binding 支持的 FocalTech compatible 只包括
`ft5426/ft5452/ft6236/ft8201/ft8719`，没有 FT3518；不能只添加
`focaltech,focal` alias 后假定 upstream driver 兼容。

I2C0 原厂资源：

```text
reg             0x11f00000 / 0x1000
DMA reg         0x10217080 / 0x80
interrupt       GIC SPI 112, level high
clock-frequency 400000
clock-div       3
SCL/SDA         GPIO204 / GPIO205, function SCL0/SDA0
main clock      imp_iic_wrap_n AP I2C0 gate
DMA clock       infracfg_ao AP_DMA gate
```

原厂时钟驱动定义：

```text
IMP_IIC_WRAP_N_AP_I2C0_CG_RO = 1
gate register offsets       set=0xe08, clear=0xe04, status=0xe00
parent                      infracfg_ao_i2c0_cg
```

主线当前 formal DTS：

- I2C0 继承 MT8192 节点并保持 disabled；
- 没有 MT6873 `imp_iic_wrap_n` provider；
- 没有 GPIO20/21 和 GPIO204/205 touch pinctrl 状态；
- MT6359 upstream regulator 驱动没有 VTP regulator 条目；
- 没有 FT3518 mainline driver。

## 结论与边界

已确认：rootfs 是可用 AArch64 Arch 用户态，systemd 可执行；实际触摸是 I2C0
上的 FocalTech FT3518，Goodix 已禁用。

未验证：主线 I2C0 控制器、IMP_N gate、AP_DMA clock、GPIO20/21、GPIO204/205、
VTP 供电或 FT3518 firmware/protocol。

下一步应先建立只针对 I2C0 和只读 chip-ID 探测的最小诊断，不应直接合入大型
Android 私有 touch driver，也不应把设备树 compatible 改成 `edt-ft5x06` 系列。
