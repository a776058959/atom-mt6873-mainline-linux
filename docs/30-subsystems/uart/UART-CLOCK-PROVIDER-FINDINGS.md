# MT6873 / atom UART 时钟依赖调查

> 日期：2026-10-27
>
> 状态：源码与历史日志分析完成；未重新编译，未上机验证。
>
> 范围：只分析 Linux v6.12 在原厂设备树下出现的 UART `-EPROBE_DEFER`，不修改
> DTS、驱动、Kconfig 或构建配置。

## 结论摘要

历史串口日志直接证明 UART0、UART1 的 platform probe 都返回 `-517`，即
`-EPROBE_DEFER`。原厂设备树直接证明这两个节点分别依赖固定 26 MHz 时钟和
`infracfg_ao` 的 UART gate。源码又证明 Linux v6.12 没有匹配该原厂
`mediatek,infracfg_ao` 节点的 MT6873 CCF provider。

因此，当前最合理的首要假设是：`infracfg_ao` 的 UART `bus` clock provider 或其
`topckgen` 父时钟链未就绪，导致 8250 MTK probe 延迟。日志本身没有打印失败的是
`baud` 还是 `bus`，所以不能把这一点写成已经证实；UART 引脚最终复用状态也仍未确定。

## 证据来源

- `dumps/20261021-mainline-injdt.log`
- `dumps/20261018-device/vendor-tree.txt`
- `linux-mainline/drivers/clk/clk.c`
- `linux-mainline/drivers/tty/serial/8250/8250_mtk.c`
- `linux-mainline/include/linux/errno.h`
- `kernelsrc` 的 Git 对象 `HEAD:drivers/clk/mediatek/clk-mt6873.c`
- `kernelsrc` 的 Git 对象 `HEAD:include/dt-bindings/clock/mt6873-clk.h`
- `kernelsrc` 的 Git 对象 `HEAD:include/dt-bindings/pinctrl/mt6873-pinfunc.h`
- `内核移植踩坑总表.md` 中已有的引导链、DT 注入和串口实验记录

## 已证实

### 1. 两个 UART 的 probe 都返回 `-EPROBE_DEFER`

历史日志直接记录：

```text
D:\820Linux\dumps\20261021-mainline-injdt.log:168:
probe of 11002000.serial returned -517 after 12 usecs

D:\820Linux\dumps\20261021-mainline-injdt.log:169:
probe of 11003000.serial returned -517 after 9 usecs
```

相同现象还出现在同文件第 179、180 行和第 2810、2811 行。Linux v6.12 的
`include/linux/errno.h:19` 定义 `EPROBE_DEFER` 为 517，所以这里的 `-517` 是驱动请求
稍后重试，不是“驱动没有匹配”或“MMIO 已初始化成功”。

日志在第 2809 行进入 `mtk8250_platform_driver_init`，随后第 2810、2811 行出现上述
probe 返回，主线 `8250_mtk.c:644-656` 也确实匹配
`compatible = "mediatek,mt6577-uart"`。这组证据表明 8250 MTK 驱动已经尝试 probe。

### 2. 原厂设备树明确给出 UART 时钟 consumer 关系

`dumps/20261018-device/vendor-tree.txt` 中：

- 第 1128-1133 行：`serial@11002000`
  - compatible：`mediatek,mt6577-uart`
  - IRQ：109
  - `clocks = <&clk26m>, <&infracfg_ao 22>`
  - `clock-names = "baud", "bus"`
- 第 1135-1140 行：`serial@11003000`
  - compatible：`mediatek,mt6577-uart`
  - IRQ：110
  - `clocks = <&clk26m>, <&infracfg_ao 23>`
  - `clock-names = "baud", "bus"`

对应 provider：

- 第 251-255 行：`clk26m` 是 `fixed-clock`，frequency `0x018cba80`，值为
  26,000,000 Hz，phandle `0x30`。
- 第 269-273 行：`topckgen@10000000`，compatible
  `"mediatek,topckgen", "syscon"`，phandle `0x2f`。
- 第 274-278 行：`infracfg_ao@10001000`，compatible
  `"mediatek,infracfg_ao", "syscon"`，phandle `0x4a`。

这两个 UART 节点没有 `dmas` / `dma-names`，也没有板级 `pinctrl-0`。

### 3. 主线 8250 MTK probe 会同步获取两个时钟

`linux-mainline/drivers/tty/serial/8250/8250_mtk.c`：

- 第 478 行：`devm_clk_get(&pdev->dev, "baud")`
- 第 493 行：`devm_clk_get_enabled(&pdev->dev, "bus")`
- 第 499-510 行：只有 `dma-names` 有两个条目时才初始化 DMA

因此，缺少 `dmas` / `dma-names` 不解释本次 `-EPROBE_DEFER`；该配置会走非 DMA
路径。两个 clock 中任意一个返回 `-EPROBE_DEFER`，probe 都会向上返回同一个错误。

`linux-mainline/drivers/clk/clk.c:5262` 在还没有匹配的 OF clock provider 时，把
查找结果初始化为 `ERR_PTR(-EPROBE_DEFER)`；第 5268-5271 行按 provider 的 device
node 和 phandle 匹配。因而，缺失预期 provider 会把 consumer probe 推迟。

### 4. Linux v6.12 没有 MT6873 CCF provider

本地 Linux v6.12 源码中没有 `drivers/clk/mediatek/clk-mt6873.c`，也没有匹配
上述原厂通用 compatible 的 MT6873 CCF 驱动。全树检索显示：

- 没有字符串 `"mediatek,infracfg_ao"`。
- `"mediatek,topckgen"` 只作为其他驱动读取 syscon 的属性名出现，不是匹配这些节点的
  MT6873 clock provider。
- `drivers/clk/mediatek/` 中没有 MT6873 clock 驱动。
- 出现的 MT6873 字符串只是 `mt8192.dtsi` 中的
  `"mediatek,mt6873-pwrap"` 和 `"mediatek,mt6873-spmi"`，不能推出 clock 兼容。

MT8192 CCF 只匹配：

- `"mediatek,mt8192-infracfg"`
- `"mediatek,mt8192-pericfg"`
- `"mediatek,mt8192-topckgen"`

它不匹配原厂树中的 `"mediatek,infracfg_ao"` 或
`"mediatek,topckgen"`。

### 5. MT6873 与 MT8192 的 UART 时钟编号不同

厂商 MT6873 头文件：

- `TOP_MUX_UART = 29`
- `INFRACFG_AO_UART0_CG = 22`
- `INFRACFG_AO_UART1_CG = 23`

主线 MT8192 头文件：

- `CLK_TOP_UART_SEL = 21`
- `CLK_INFRA_UART0 = 20`
- `CLK_INFRA_UART1 = 21`

所以不能只给 MT8192 CCF 驱动增加一个原厂 compatible 别名就声称支持 MT6873。
那样即使 provider 绑定成功，消费者 ID 和内部时钟表也可能对应错误时钟。

### 6. 厂商 CCF 已经提供可核对的 UART 时钟描述

以下行号指 `kernelsrc` 提交
`HEAD:drivers/clk/mediatek/clk-mt6873.c`：

- 第 29 行：`MT_CCF_BRINGUP` 为 `0`。
- 第 921-924 行：`uart_sel` 的父时钟为 `clk26m` 和 `univpll_d6_d8`。
- 第 1342 行：UART mux 的 update bit 为 25。
- 第 1392 行：`top_muxes[]` 当前使用 `#if 1//MT_CCF_BRINGUP` 分支。
- 第 1499-1501 行：`uart_sel` 使用 `CLK_CFG_6`，shift 8、width 1，活动分支的
  mux gate 参数为 `INV_MUX_GATE`。
- 第 1655-1763 行：带 gate bit 15 的 UART mux 位于不可达 `#else` 分支，不能把它
  当作当前厂商构建实际使用的寄存器定义。

`HEAD:drivers/clk/mediatek/clk-mt6873.c` 的 Infra AO 部分：

- 第 3034-3037 行：gate set、clear、status 偏移分别为 `0x80`、`0x84`、`0x90`。
- 第 3119-3122 行：UART0 bit 22、UART1 bit 23，父时钟均为 `uart_sel`。
- 第 3401-3405 行：注册 `infracfg_ao` gate provider。
- 第 3419-3420 行：`CLK_OF_DECLARE_DRIVER(..., "mediatek,infracfg_ao", ...)`。
- 第 3802-3901 行：初始化 topckgen 并注册
  `"mediatek,topckgen"`。

这些是移植 MT6873 CCF 所需的事实依据，但不代表 Linux v6.12 已经具有等价 provider，
也不代表厂商 4.14 的 API、依赖和初始化顺序可以原样搬到主线。

### 7. UART 引脚存在候选复用，但板级选择未证实

`HEAD:include/dt-bindings/pinctrl/mt6873-pinfunc.h` 定义了多组可能相关引脚：

- GPIO92 function 1：`URXD0`
- GPIO93 function 1：`UTXD0`
- GPIO38 function 5：`URXD0`
- GPIO39 function 5：`UTXD0`
- GPIO137/138 function 6：`CONN_UART0_RXD/TXD`

原厂 UART 节点没有 `pinctrl-0`，所以从当前 DTB 和这些宏不能确定 atom 实际使用
GPIO92/93、GPIO38/39，还是已经由 Preloader/LK 设置。`CONN_UART0` 是另一个命名，
不能因字符串部分相同而当作 AP UART0。

## 合理推测

1. 第一优先级阻塞点是 `infracfg_ao` UART `bus` provider 缺失：consumer phandle
   存在，但 Linux v6.12 没有匹配其 compatible 的 MT6873 CCF 驱动。
2. 即使增加 `infracfg_ao` provider，UART gate 的父时钟 `uart_sel` 仍依赖
   `topckgen` 的正确描述；只点亮 gate 而缺少父链，不等于串口时钟可用。
3. `clk26m` 是通用 `fixed-clock`，比 `infracfg_ao` 更可能已经注册；不过当前日志
   没有单独打印两个 `devm_clk_get*` 的结果，因此不能据此断言 `baud` 一定成功。
4. deferred-probe 队列的后续进展未知。`-EPROBE_DEFER` 只说明设备会被重试；如果
   没有后续 provider 注册或 deferred-probe 事件，设备可能一直停留在 deferred 状态。

## 待验证

- 本次两个 UART probe 的 `-517` 具体来自 `"baud"` 还是 `"bus"`。
- 原厂 DTB 中的 `clk26m` provider 在主线启动时是否完成注册。
- `infracfg_ao`、`topckgen` 是否在 deferred probe 列表中，以及失败发生在 provider
  注册、consumer lookup 还是父时钟解析阶段。
- MT6873 CCF 与厂商源码的 gate、mux、PLL、电源域和 reset 依赖是否一致；不能把
  MT8192 的常量直接复制过来。
- atom 的 AP UART0 实际引脚组合，以及 Preloader/LK 是否已经把时钟和 pinmux 留在可用
  状态。当前没有连接手机，无法核对。
- 即使 UART probe 成功，早期控制台、运行时 8250 控制台和硬件收发仍是不同层级的
  验证，必须分别记录。

## 验证方法

设备重新连接后，优先使用不修改源码的观测：

1. 读取 `/sys/kernel/debug/devices_deferred`，确认 UART、`infracfg_ao`、
   `topckgen` 是否仍在列表。
2. 读取 `/sys/kernel/debug/clk/clk_summary`，核对 `clk26m`、`uart_sel`、
   `infracfg_ao_uart0_cg`、`infracfg_ao_uart1_cg` 是否存在以及 rate/prepare/enable
   状态。
3. 保存完整 `dmesg`；只有出现新的 clock provider 注册、clock lookup 成功或
   `ttyS0` 注册记录，才能说明依赖已经前进。
4. 对照原厂 LK/Preloader 板级配置和设备寄存器确认 pinmux；不能只凭 pinfunc 宏猜测。
5. 在引入 MT6873 CCF 时，先做最小 topckgen + Infra AO UART 时钟路径，再检查
   compile、DT binding、deferred probe 和串口收发。

## 2026-10-28 上机验证结果

最小 MT6873 UART 时钟链路已经通过无 earlycon 诊断镜像上机验证。直接日志证据：

```text
ATOM-DIAG: platform=10000000.topckgen driver=clk-mt6873
ATOM-DIAG: platform=10001000.infracfg_ao driver=clk-mt6873
ATOM-DIAG: platform=1000c000.apmixed driver=clk-mt6873-apmixed
ATOM-DIAG: platform=11002000.serial driver=mt6577-uart
ATOM-DIAG: platform=11003000.serial driver=mt6577-uart
ATOM-DIAG: uart_result=both_bound
```

`clk_summary` 同时显示 `uart_sel` 选择 `clk26m`，UART0 bus gate 已启用，
`univpll` 和 `univpll_d6_d8` 已注册。`ttyS0` 控制台也已注册。因此前文关于
provider 缺失和 UART deferred probe 的首要假设已由实际启动结果证实并解除。

仍需区分验证层级：本次没有连接物理 UART，不能据此宣称 UART TX/RX 引脚和收发
功能正常；UART1 也不是控制台，未做数据收发测试。

原始记录：

```text
dumps/20261028-mainline-diagnostic/20261028-182114/console-ramoops-2
SHA-256: FBEE74314368A87C4098800E21ECABFC4D3879D2419C2870762B6ECAE68635CA
```
