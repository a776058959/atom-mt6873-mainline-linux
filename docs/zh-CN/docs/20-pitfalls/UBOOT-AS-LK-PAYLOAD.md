> 本文对应英文原文：[docs/20-pitfalls/UBOOT-AS-LK-PAYLOAD.md](../../../../docs/20-pitfalls/UBOOT-AS-LK-PAYLOAD.md)

# U-Boot 作为 LK 载荷：什么行、什么不行

本板 LK 是 ARM32，载荷可以是 AArch64，所以注入在机械上是成功的：U-Boot 跑起来了、
走完初始化序列、重定位到 `0xBF787000`，还能通过手写的帧缓冲探针驱动面板
（`ATOM_FB_ADDR=0x7AE10000`、`ATOM_FB_PITCH=4352`）。屏幕上的文本诊断是可读的。

始终没成的是从 U-Boot 拿到 **USB 串口控制台**，原因值得记下来。

## 根因一 —— U-Boot 不用 boot header 里的 DTB

`CONFIG_OF_SEPARATE=y`，所以扁平设备树来自 `fdt_find_separate()`，它读的是
**附加在 `u-boot.bin` 文件末尾**的那份 DTB。替换 Android boot header 里的 DTB 毫无作用。
在发现这点之前，有十一次构建都在改错的副本；一直不变的诊断数字就是线索。

修法：改生成 U-Boot 内嵌 DTB 的那份 DTS，然后用解析产物尾部的方式确认：

```
u-boot.bin = <代码> + <内嵌 dtb>       # 某次构建里 magic 在 0x6dad0
```

## 根因二 —— 内嵌 DTB 的 USB 节点缺 `clocks`

内嵌的 `usb@11201000` 节点有 `compatible`、`reg`、`reg-names`、`phys`、`dr_mode`、`status`
—— 但**没有 `clocks`**。于是 U-Boot 在这里失败：

```
fdtdec_parse_phandle_with_args()  -> -ENOENT   (lib/fdtdec.c:808)
clk_get_bulk()                    -> 往上传播
mtu3_probe()                      -> 失败
UDC 从未 bind，ACM 从未枚举
```

补上 `clocks = <&clk26m>, <&clk26m>` 与 `clock-names = "sys_ck", "ref_ck"` 才能过解析这一步。

## 根因三 —— 真正的 PHY 和时钟模块是厂商私有的

即使 clocks 解析过了，硬件也不是通用绑定描述的那样：

- USB PHY 是 `mediatek,mt6873-phy`（厂商私有），不是 `generic-tphy-v2`；
  主线只带 `generic-tphy-v1/v2`，U-Boot 的联发科 PHY 支持也不匹配这个 IP；
- IPPC 时钟状态位（`STS1`、`STS2`）读出来是 **0** —— 它们需要厂商的
  `infracfg_ao` / `iocfg_lt` 时钟控制器，而 **U-Boot 和主线都没有 MT6873 的这两个时钟驱动**。

所以这颗 SoC 上 U-Boot 侧的 ACM 控制台够不到。要做 gadget 得先把厂商的时钟和 PHY 栈移植过来。

## 根因四 —— 而且就算成了也没用

即便控制台能用，把 U-Boot 插在 LK **之后**也解决不了这里唯一要紧的事
（见 `DVFS-26MHZ-SECURE-WORLD.md`）：LK 已经把 DVFS 表写进 `0x11bc00` 却从不据此设频，
核心时钟在安全世界决定。放在 LK 之后的载荷同样够不到。

## 结论

- 目前把 U-Boot 从启动链里拿掉；LK handoff 是能走的路。
- `uboot/` 下的 overlay 保留，是因为它记录了这些实验，而不是因为它是个能用的控制台。
- `uboot/overlay/board/mediatek/mt6873/blobs.S` 是个引用树里并不存在的 kernel blob 的桩文件，
  故意不提交。
