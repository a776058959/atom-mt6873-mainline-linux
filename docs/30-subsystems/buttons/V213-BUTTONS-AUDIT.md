# V213：物理按键静态审计

日期：2026-12-04

## 结论

- **电源键**：主线已经有 `mtk-pmic-keys`，对应 `input0`，键码
  `KEY_POWER`，并且 DTS 标了 `wakeup-source`。V6.18.59 的驱动
  已包含 `mt6359_regs` 和 `key_release_irq = true`。
- **音量键**：厂商使用 KPD 控制器 `kp@10010000`，硬件映射
  `0x73 0x72`（`KEY_VOLUMEUP`/`KEY_VOLUMEDOWN`），72 键表。
  主线 `mt6779-keypad` 已支持 `mediatek,mt6873-keypad`，但当前
  DTS 只有 disabled 的 `keypad-placeholder`，没有真实节点、键表
  和 `CONFIG_KEYBOARD_MT6779`。

## 电源键现状

DTS：

```dts
keys {
	compatible = "mediatek,mt6359-keys";

	power {
		linux,keycodes = <KEY_POWER>;
		wakeup-source;
	};
};
```

驱动：

- `drivers/input/keyboard/mtk-pmic-keys.c`，v6.18.59 包含
  `mt6359_regs`。
- MT6359 的 `key_release_irq = true`，按下和释放 IRQ 都会被
  注册；`wakeup-source` 会让两个 IRQ 都参与唤醒。

IRQ 映射（V212）：

```text
241: mt-eint 214 Level mt6358-irq       ← PMIC 父中断
253: mt6358-irq 64 Edge mt6397-rtc
254: mt6358-irq 48 Edge mtk-pmic-keys
256: mt6358-irq 50 Edge mtk-pmic-keys
```

V212 的 s2idle 仍然是约 1.18 秒，`pm_wakeup_irq=241`，PMIC
`top=2 status=0001`，0.3 秒后又有 `status=0004`。15 秒
`event0` 采集内没有按键事件；但采集窗口之后的 10 秒触摸
准备阶段没有抓 event0，因此仍可能是电源键按下/释放，或者
PMIC key/release IRQ 的 pending 状态。

待确认：

- `top=2 status=0001/0004` 分别对应 pwrkey、pwrkey_r、
  homekey、homekey_r 的哪一位。
- suspend 前是否需要清 key IRQ 状态，或者只让按下 IRQ 参与
  唤醒、不让释放 IRQ 参与。
- 完整 pre-suspend 窗口抓 event0，确认是否有按键事件。

## 音量键现状

厂商 live DTS：

```dts
kp@10010000 {
	compatible = "mediatek,kp";
	reg = <0 0x10010000 0 0x1000>;
	interrupts = <0 0x4a 1>;
	mediatek,kpd-hw-init-map = <0x73 0x72 ...>;
	mediatek,kpd-hw-map-num = <0x48>;
	mediatek,kpd-hw-pwrkey = <0x08>;
	mediatek,kpd-sw-pwrkey = <0x74>;
	...
};
```

主线驱动：

- `drivers/input/keyboard/mt6779-keypad.c` 已支持
  `mediatek,mt6873-keypad`。
- probe 需要：`reg`、`interrupts`、`clocks`/`clock-names = "kpd"`、
  `keypad,num-rows`、`keypad,num-columns`、`linux,keymap`。
- MT8183 参考使用 `clocks = <&clk26m>`、`clock-names = "kpd"`，
  可先按同样方式给 MT6873 提供 26 MHz 时钟。
- 厂商 `kpd-hw-map-num = 0x48`（72）与 8×9 矩阵吻合；硬件键 0/1
  对应 `KEY_VOLUMEUP`/`KEY_VOLUMEDOWN`，即 row0 col0/col1。

主线 DTS 当前：

```dts
keypad: keypad-placeholder { status = "disabled"; };
```

这个 placeholder 必须保留给厂商 dtbo fixup；真实节点应使用不同
label 或不带 label，避免厂商数据挂到真实 KPD 上。

## 下一步

V214 已完成节点、配置与采集脚本的源码准备，尚未构建、打包或
实机验证。见 `atom-mainline-linux/mainline/V214-BUTTONS-DTS.md`。
以下保留 V213 审计时列出的计划。

1. 增加真实 `keyboard@10010000` 节点：
   `compatible = "mediatek,mt6873-keypad"`、`GIC_SPI 74`、
   `clocks = <&clk26m>`、8×9 矩阵、音量键 keymap。
2. 打开 `CONFIG_KEYBOARD_MT6779=y`。
3. 构建按键采集镜像：同时抓 `event0`（PMIC 键）和 `event2`
   （KPD 音量键），让用户按电源/音量上/音量下。
4. 用完整 pre-suspend 窗口抓 event0，确认电源键提前唤醒是
   真实按键还是 PMIC key/release pending。
5. 按键闭环后再进入完整发行版。
