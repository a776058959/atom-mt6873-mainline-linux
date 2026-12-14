# V191：S6E8FC01 Panel 电源生命周期审计

日期：2026-12-03  
状态：静态审计完成；V192 实机电源循环已通过

## 结论

atom 的厂商源码支持以下面板电源模型：

- 面板主供电：MT6359 `VIBR` LDO，厂商设置为 `PMIC_RG_VIBR_VOSEL = 0xB`；
- 面板 `pm-enable`：GPIO29，高有效；
- 面板 `reset`：GPIO42，高有效；
- 厂商 `s6e8fc01` 驱动没有使用 `bias-gpios`，atom DTS 也没有定义
  `lcd_bias_enp0_gpio`/`lcd_bias_enn0_gpio`；
- `atom_user_defconfig` 没有启用 `CONFIG_RT5081_PMU_DSV` 或
  `CONFIG_MT6370_PMU_DSV`，因此厂商驱动中的 `dsv_pos`/`dsv_neg`
  regulator 分支对 atom 不生效。

因此，V190 看到的 GPIO28 不能作为“已确认的 ENP”。LK 中的
`lcd_bias_enp0_gpio`/`lcd_bias_enn0_gpio` 是通用属性名；atom 的内嵌 LK
DTB 和厂商 atom DTS 都没有提供这些属性。下一步不应强制切换 GPIO28。

## 证据来源

### 厂商 atom 面板 DTS

`git -C kernelsrc show HEAD:arch/arm64/boot/dts/mediatek/xiaomi-mt6873-common.dtsi`

| 行 | 内容 |
|---|---|
| 269-274 | GPIO42 reset 高电平 pinctrl |
| 277-282 | GPIO42 reset 低电平 pinctrl |
| 284-288 | GPIO41 用作 DSI TE，不是面板电源 |
| 320-325 | `panel@0`：`s6e8fc01,lcm`，`pm-enable-gpios = <&pio 29 0>`，`reset-gpios = <&pio 42 0>` |

该节点没有 `bias-gpios`，也没有 GPIO28 引用。

### 厂商 atom defconfig

`git -C kernelsrc show HEAD:arch/arm64/configs/vendor/atom_user_defconfig`

| 行 | 内容 |
|---|---|
| 108 | `CONFIG_CUSTOM_KERNEL_LCM="s6e8fc01_fhdp_vdo"` |
| 327 | `CONFIG_DRM_PANEL_SAMSUNG_S6E8FC01=y` |

未找到 `CONFIG_RT5081_PMU_DSV` 或 `CONFIG_MT6370_PMU_DSV`。

### 厂商 s6e8fc01 驱动

`git -C kernelsrc show HEAD:drivers/gpu/drm/panel/panel-samsung-s6e8fc01.c`

| 行 | 内容 |
|---|---|
| 216-274 | `lcm_panel_init()`：reset 低 1 ms、拉高 10 ms，随后发送完整初始化表，最后 0x29 |
| 276-296 | `lcm_disable()`：0x28、10 ms、0x10、150 ms，然后关闭背光 |
| 298-320 | `lcm_unprepare()`：reset 低、`pm_enable` 低、VIBR 关闭 |
| 322-353 | `lcm_prepare()`：`pm_enable` 高、10 ms、VIBR 3.0 V、完整初始化 |
| 355-370 | `lcm_enable()`：背光 unblank |
| 1205-1216 | `reset_gpio` 和 `pm_enable_gpio` 的 `devm_gpiod_get()` |

厂商初始化表的关键点：

```text
reset low (1 ms) -> reset high (10 ms)
0x11 -> 20 ms
0x35 0x00
0xFC 0x5A 0x5A
0xB0 0x03 0xED
0xED 0x40 0x04 0x08 0xA8 0x84 0x4A 0x73 0x02 0x0A
0xED 0x01 0xCD 0x00
0xE1 0x93
0xDF 09 30 95 43 34 05 00 27 00 2E 4F 7A 77 10 3D 73 00 FF 01 8B 08
0xFC 0xA5 0xA5
0xF0 0x5A 0x5A
0xB3 0x11 0x4B
0xB0 0x03
0xCD 0x04
... 其余 gamma/CRC/ELVSS 设置 ...
0x53 0x20
0x51 <brightness>
60 ms
0x29
```

## 当前主线实现

当前主线在 `mainline/patches/0089-drm-panel-s6e8fc01-full-power-cycle-v6.18.patch`
中把驱动改成与厂商生命周期一致：

| 阶段 | 当前主线 0089 |
|---|---|
| power on | GPIO29 高、10 ms、VIBR 3.0 V 使能 |
| reset | GPIO42 低 1 ms、拉高 10 ms |
| init | 厂商完整初始化表，最后 0x29 |
| power off | 0x28、10 ms、0x10、150 ms，reset 低、GPIO29 低、VIBR 关闭 |
| prepare/unprepare | 每次 suspend/resume 都真实断电并重新初始化 |

0089 之前的 0067/0068 组合存在三个差异：

1. 使用 LK 的短初始化表，而不是厂商完整表；
2. reset 被拉低/拉高两次，且每次等待约 10 ms；
3. `unprepare` 保留 VIBR 和 GPIO29，只发送 0x28/0x10。

这些差异使 V188 的 20 轮成功只能证明“保留供电的 suspend/resume
路径”稳定，不能证明 panel 能从断电状态被 Linux 独立重新初始化。

## GPIO28 与 bias 审计

V190 的 GPIO28 状态是：

```text
GPIO28: MUX UNCLAIMED, GPIO UNCLAIMED, output high
GPIO29: claimed, output high
GPIO42: claimed, output high
```

这只能说明 GPIO28 没有被 Linux 驱动 claim，不能说明它连接 ENP。

LK 的 `lcd_bias_enp0_gpio`/`lcd_bias_enn0_gpio` 字符串位于
`lk.img` 偏移 `0x82c74`/`0x82c88`；对应代码在 `0x10620` 和
`0x10734` 附近通过 FDT 属性读取 GPIO 编号，而不是硬编码 GPIO28/29。
LK 内嵌 DTB 的 `/mtkfb@0` 只有 `compatible` 和 `phandle`，没有
`lcd_bias` pinctrl 属性；atom 厂商 DTS 也没有这些属性。因此不能从
LK 字符串推出 GPIO28 = ENP。

`i2c_lcd_bias@3e` 节点确实存在于 `k6873v1_64/cust.dtsi`，但：

- `atom_user_defconfig` 没有启用 RT5081/MT6370 DSV；
- s6e8fc01 驱动的 bias regulator 分支在 atom 上被编译掉；
- V189 在 I2C6 的 `0x3e/0x3f/0x39` 全部 NACK。

这不能证明 bias 芯片不存在，只能证明当前没有可访问的 bias consumer。
在拿到 atom 专用板图或原厂 I2C bias 驱动证据前，不应继续扫描地址或
强制切换 GPIO28。

## V192 受控实验

目标：证明 Linux 能从自己关闭的面板电源状态重新完成上电、reset 和
完整初始化，同时保留 V159 的 DSI PHY 修复。

实验步骤：

1. 使用带 0089 的内核，启动 Weston 和 3 个 dmabuf 客户端；
2. 记录 VIBR、GPIO29、GPIO42、DSI/panel DCS 和实际显示；
3. 通过 DRM connector 的 `dpms` 执行 off/on，重复 3 次；
4. 每次检查 dmesg 是否出现 `unprepare`/`prepare`、VIBR 是否真的
   disable/enable、GPIO29/42 是否按顺序变化、0x0A/0x04 DCS 是否成功；
5. 再执行 3 轮 s2idle + RTC 唤醒，确认 suspend/resume 路径同样完成
   真实断电和重新初始化；
6. 任何一步出现黑屏、DCS 超时或 regulator/GPIO 未变化，都停止并保留
   pstore，不继续叠加命令表修改。

限制：这证明的是“Linux 在 LK 已完成首次启动后能重新初始化 panel”，
不是“没有 LK 的完全冷启动”。真正的无 LK 冷启动还需要 fastboot、
recovery、kexec 或 UEFI 路径的独立验证。

## V192 构建与镜像

0089 已由公开 Build Mainline run `47106585664` 完整编译成功：

```text
kernel_sha256=fe7509512281a135cc6ac01c3d137d902a4571f8118734a6c60b7c3352f65c8b
dtb_sha256=54c190274736d2f6d5b075ab479a1010260d674e7e53c043cfb00f08568cfff4
initramfs_sha256=3cb71e2d5a25a0e6ddb881b7189ba3086a87f58a73cd2d2a7d8fe5cfe8a6f624
recovery_image_sha256=7d9067f2bcb6ab403b9dc33cb019df824c371d8f1e882352487eeda88e3d18cb
recovery_partition_after_sha256=fd0a8b325ab747e1bff0f40fc8f7548f5c639d197d4ed08dd35a6fc63fddf1ee
```

构建日志没有 compiler warning/error；recovery-only 写入和回读已通过，
`boot`、`misc`、`dtbo` 未修改，设备没有重启。

测试入口：

```text
关机后按住音量上 + 电源进入 recovery
```

不要使用 `adb reboot recovery`。启动后 initramfs 会：

1. 启动 Weston 和 3 个 dmabuf 客户端；
2. 通过 DRM DPMS 执行 3 次 off/on；
3. 执行 3 轮 s2idle + RTC 唤醒；
4. 记录 `ATOM-PANEL-POWER-V192` 标记、VIBR、GPIO29/42、panel DCS
   和 `unprepare`/`prepare` 日志；
5. 结束后自动 `sysrq b`。

如果屏幕在第一次 DPMS off 后不亮，或出现 DCS 超时，不要继续反复按键；
长按电源回到 Android，保留 pstore 供下一轮分析。

## V192 实机结果

2026-12-03 21:03 的 `console-ramoops-2` 已确认测试完整跑完：

```text
[   81.178904] ATOM-PANEL-POWER-V192: test_complete=yes
[   81.187457] ATOM-PANEL-POWER-V192: rebooting=sysrq_b
[   81.196741] sysrq: Resetting
```

设备自动回 Android 是测试结束后的受控重启，不是异常复位。

三轮 s2idle 都返回 0，且每轮都有：

```text
unprepare: enter prepared=1
unprepare: exit ret=0 prepared=0 power_retained=0
prepare: enter prepared=0
panel read 0x0a ret=1 value=0x9d
panel read 0x04 ret=1 value=06 00 00
prepare: exit ret=0 prepared=1
post-enable read 0x0a ret=1 value=0x9d
post-enable read 0x04 ret=1 value=06 00 00
```

这证明 Linux 完成了 3 次真实 panel 断电/重新初始化和 DSI 命令恢复。
用户已目视确认：每轮 resume 后动画都重新出现，因此 V192 的视觉项
也通过。

需要保留的限制：

- 日志中没有捕获到 DPMS off/on 对应的 `unprepare`/`prepare`，因此
  DPMS 不能算作已验证的面板电源切断；真正的电源循环来自 s2idle。
- 仍未证明无 LK 的完全冷启动。

完整结果：
`D:\820Linux\dumps\display-panel-power-v192-20261203\20261203-210342\V192-RESULT.md`

