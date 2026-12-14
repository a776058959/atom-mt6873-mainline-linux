# V214：主线 KPD 节点与三键采集

日期：2026-12-04

## 本轮变更

- 在 `mainline/mt6873-atom-usb.dts` 增加独立的
  `keyboard@10010000` 节点：
  - `compatible = "mediatek,mt6873-keypad", "mediatek,mt6779-keypad"`
  - `reg = 0x10010000/0x1000`
  - 厂商 live DTS 对应的 GIC SPI 74、上升沿触发
  - `clk26m`，`clock-names = "kpd"`
  - 8 行 × 9 列矩阵
  - row 0 / col 0 为 `KEY_VOLUMEUP`，row 0 / col 1 为
    `KEY_VOLUMEDOWN`
- 保留 `lk_overlay_targets` 下原有 disabled `keypad` placeholder，
  避免厂商 dtbo fixup 改写真实主线节点。
- 在 `atom-ufs-drivers.config` 打开 `CONFIG_KEYBOARD_MT6779=y`。
- 在 DT 检查 workflow 纳入 `mediatek,mt6779-keypad.yaml`。
- 新增 `tools/keypad-rootfs/init`，启动后同时按设备名采集
  `mtk-pmic-keys` 与 `mt6779-keypad` 的 input event，结束后通过
  `sysrq b` 重启。

## 依据与边界

- 厂商 live DTS 的 `kp@10010000` 使用 `0x10010000`、IRQ
  `<0 0x4a 1>`（`IRQ_TYPE_EDGE_RISING`）、72 项硬件表；`0x73/0x72` 分别是 Linux
  `KEY_VOLUMEUP/KEY_VOLUMEDOWN`。主线节点按现有 GIC 格式加第四单元 `0`。
- 上游 v6.18.59 `mt6779-keypad` 已匹配 `mediatek,mt6873-keypad`，
  并要求 `reg`、IRQ、`kpd` 时钟、矩阵尺寸和 `linux,keymap`。
- 本轮没有设置 `wakeup-source`，也没有改写 PMIC key 的唤醒策略；
  先分离“音量键能否注册/上报”和“按键是否改变 s2idle 唤醒”。
- V214 实机已证明该 KPD 节点在 `clk26m` 下可以注册、产生 IRQ
  并上报三键；`/dev/input` 事件和 IRQ 计数均已验收。尚未做
  引脚复用/长时间按键压力和按键 `wakeup-source` 的 suspend
  唤醒验证。

## 验证状态

仓库 DTS 拓扑检查及采集脚本的 shell 语法检查通过。GitHub Actions run
`47359394514` 已完成 v6.18.59 内核与 DTB 构建；V214 initramfs 已重新打包。
`recovery-mainline-v214-keypad.img` 为 22,632,448 字节，SHA-256 为
`e9ba4885a93b1a27ebb27226bce6166996b8a2afffa09664b03325dadf6681b3`。
镜像结构、DT table、ramdisk 标记和大小限制均通过本地校验。

2026-12-04 已在唯一授权设备 `M2004J7AC` 上执行 recovery-only 刷写：
写入前 recovery 哈希为 `31750d15491bc5eb7ef8b8f30efb00776324fd7e1c1ae1bc9a2930aa761d7ef0`，
写入回读哈希与候选镜像一致，分区尾部哈希保持不变；设备未自动重启。
实机日志已确认 `mt6779-keypad` 成功注册为 `input0`，
`mtk-pmic-keys` 注册为 `input1`；脚本找到
`/dev/input/event0` 与 `/dev/input/event1` 并完成 30 秒采集，
随后通过 `sysrq b` 重启。此前查看的本地 `console.txt` 是较早一次未按键
采集的副本。重新从设备当前 `/sys/fs/pstore/console-ramoops-2` 读取到的
本轮证据文件为：
`D:\820Linux\dumps\v214-keypad-20261204\latest-pstore-20261205\console-ramoops-2.txt`。
其中包含 `source=power`、`source=volume` 事件，IRQ 计数为
`mtk-pmic-keys=1/1`、`mt6779-keypad=4`，并正常到达
`log_complete=yes reboot=sysrq_b`。因此三键事件链已由 pstore 实际证实；
旧副本中的“无事件”结论已更正。

注意：内核诊断输出在 pstore/ramoops console（`console-ramoops-2`），
不在 `expdb`。`expdb` 是独立的 MTK 日志分区，缺少
`ATOM-KEYPAD-V214` 不能否定本轮测试；应以 pstore 中同时出现的
init 标记、`source=power`/`source=volume` 事件和 IRQ 计数为准。

## 预期采集

启动 V214 后，串口/pstore 应出现：

```text
ATOM-KEYPAD-V214: power=/dev/input/eventN volume=/dev/input/eventM
ATOM-KEYPAD-V214: source=power raw=...
ATOM-KEYPAD-V214: source=volume raw=...
```

用户只需各按一次电源、音量上、音量下；不要长按。采集脚本
默认约 30 秒，随后自动 `sysrq b`。若 `volume=missing`，说明
要先看 keypad probe/deferred-probe，而不是修改键值表。
