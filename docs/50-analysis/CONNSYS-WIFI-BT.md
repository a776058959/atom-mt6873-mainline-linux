# CONSYS（MT6873 / MT6635）唤醒失败 —— 源码级分析与排查方案

设备：Redmi 10X 5G（MT6875 / 天玑 820），Arch Linux ARM，内核 4.14.336（厂商树自编，几乎全 `=y`）
驱动来源：`mt6873-dev/android_kernel_xiaomi_mt6875`，默认分支 **`SukiSU-Ultra`**
（`api.github.com/repos/...` 返回 `"default_branch": "SukiSU-Ultra"`，仓库是 fork，父仓库 `LivShiJiu/android_kernel_xiaomi_mt6885`；`/branches` 只有这一个分支）

> **复核状态（2026-10-20 第二次独立取源）**：本报告已用 `api.github.com` 重新拉取全部源码逐条核对，结论不变；另有 **2 处勘误 + 1 条新增可执行判据**，见 §10。其中一条直接影响排查效率：**`pwr_on` 的返回码其实一直在 dmesg 里**（`func(%d) pwr_on fail(%d)`），"只剩笼统一句、没有返回码"是 grep 漏了。

---

## 0. 结论先行

1. **失败点在 `wmt_core_stp_init()`，不是上电。** `opfunc_pwr_on()`（`wmt_core.c:1161`）的三个出口里，`-2`（HW_PWR_ON 失败）已经被现有日志排除：`CONSYS-HW-PWR-ON, finish(0)` 说明 `mtk_wcn_consys_hw_pwr_on()` 的返回值就是 0。剩下的 `-3`（stp_init）是唯一与"上电日志正常但整体失败"自洽的出口。
2. **`finish(0)` 不能证明 MCU 在运行。** 这个函数里唯一能判 MCU 死活的 `polling_consys_ic_chipid()` 失败会返回 `-1`；而复位释放后对 `0x18002600 == 0x1D1E`（MCU 进入 cos_idle_loop）的轮询**失败也只是 `break`，不影响返回值**。也就是说 MCU 完全不跑，照样打印 `finish(0)`。
3. **`CONNSYS cpu:0x0/bus:0x0/dbg_cr1:0x0/dbg_cr2:0x0` 是源码写死的 0，不是观测值。** `stp_dbg_soc_read_debug_crs()` 对 chip id `0x6873` 直接 `return 0`（`stp_dbg_soc.c:555-559`）。这条日志对判断 MCU 状态**没有任何信息量**，之前的推断方向要作废。同一行的 `EMIaddr:0xbf00` 才是真读数，且它证明 EMI 重映射寄存器已被正确写成 `0xbf000000 >> 16`。
4. **`md_state = 0` 不是 CONSYS 上电的硬依赖。** 三条源码证据（co_clock 硬编码 0、MD 直连路径 `#if` 可选且显式容忍缺失、CCCI 仅通过直连日志路径参与）见第 5 节。
5. 真正该查的是：**MCU 有没有起来**、**BTIF 这条链接通没通**。这两件事各有一个可靠的日志判据（`0x18002600` 轮询打印、`get hwcode (chip id)`），见第 3 节与第 6 节。

---

## 1. 抓取记录（真的读了哪些文件）

用 `raw.githubusercontent.com/<repo>/SukiSU-Ultra/<path>` 逐个下载，全部 HTTP 200，大小与任务描述一致：

| 文件 | 大小(B) | HTTP |
|---|---|---|
| `core/wmt_core.c` | 116709 | 200 |
| `core/wmt_ctrl.c` | 34962 | 200 |
| `core/wmt_func.c` | 22991 | 200 |
| `core/wmt_ic_soc.c` | 135946 | 200 |
| `core/wmt_lib.c`（任务清单里没列，但关键） | 85946 | 200 |
| `core/stp_core.c` | 108888 | 200 |
| `core/psm_core.c` | 62070 | 200 |
| `linux/stp_btif.c` / `stp_dbg.c` / `stp_dbg_soc.c` / `wmt_dev.c` | 8520 / 82292 / 16561 / 50127 | 200 |
| `platform/mt6873.c` / `mt6873.h` / `mtk_wcn_consys_hw.c` / `mtk_wcn_consys_hw.h` / `wmt_plat_alps.c` | 88721 / 17453 / 36424 / 18319 / 56530 | 200 |
| 头文件 `wmt_exp.h` `stp_exp.h` `wmt_plat.h` `wmt_core.h` `stp_core.h` `wmt_dev.h` | 见附件目录 | 200 |

> 说明：`wmt_lib.c`（核心 API 层）不在你给的清单里，但 `--hif` 解析、`co_clock_flag`、`OPID fail` 相关都在这里，是本次分析必须补的一块。

本地副本：`D:\820Linux\_src\`（含 `mt6873.h`、`mtk_wcn_consys_hw.h` 等，可复查）。

---

## 2. 问题 1：`wmt_core_ctrl(WMT_CTRL_HW_PWR_ON)` 最终调到哪

### 2.1 调用链（每一跳都有源码依据）

```
opfunc_pwr_on()                              wmt_core.c:1161
  └─ wmt_core_ctrl(WMT_CTRL_HW_PWR_ON, …)    wmt_core.c:1180
       └─ wmt_ctrl(&ctrlData)                wmt_core.c:574 → wmt_ctrl.c:177（分发表 wmt_ctrl.c:200）
            └─ wmt_ctrl_func[WMT_CTRL_HW_PWR_ON]
               = wmt_ctrl_hw_pwr_on()        wmt_ctrl.c:416（表在 wmt_ctrl.c:128）
                 └─ wmt_plat_pwr_ctrl(FUNC_ON)   wmt_ctrl.c:427
                      └─ wmt_plat_pwr_ctrl()     wmt_plat_alps.c:552
                           chip_type == WMT_CHIP_TYPE_SOC
                           └─ mtk_wcn_consys_hw_pwr_on(gCoClockFlag)   wmt_plat_alps.c:560
                                ├─ mtk_wcn_consys_hw_reg_ctrl(1, co_clock)  mtk_wcn_consys_hw.c:859
                                ├─ mtk_wcn_consys_hw_gpio_ctrl(1)           mtk_wcn_consys_hw.c:860
                                └─ mtk_wcn_consys_jtag_set_for_mcu()        mtk_wcn_consys_hw.c:861
```

SOC 类型判定：`wmt_detect_get_chip_type() == WMT_CHIP_TYPE_SOC`（`wmt_plat_alps.c:559`）。本机 chip id 由 `consys_soc_chipid_get()` 返回 `PLATFORM_SOC_CHIP = 0x6873`（`mt6873.c:1878`、`mt6873.h:46`），走 SOC 分支。

### 2.2 `mtk_wcn_consys_hw_reg_ctrl(1, …)` 里的两步"真判据"

`mtk_wcn_consys_hw_reg_ctrl()`（`mtk_wcn_consys_hw.c:587`）按顺序做：
VCN18 → pinmux → (co_clock 时开 clk_buf) → VCN28 → efuse paldo → **assert CONNSYS CPU 复位** → SPM 时钟门控 → `consys_ic_hw_power_ctrl(ENABLE)` → AHB 时钟 → **`polling_consys_ic_chipid()`** → EMI 硬件模式 / ROM entry 地址 / XO / A-DIE / wifi ctrl / bus timeout → **deassert CONNSYS CPU 复位 + 轮询 `0x18002600`** → `msleep(20)`。

其中只有两处会改变返回值：

| 位置 | 判据 | 失败时 |
|---|---|---|
| `mtk_wcn_consys_hw.c:644-646` | `polling_consys_ic_chipid() < 0` | `reg_ctrl` 返回 `-1` → 上层 `finish(-1)` |
| `mtk_wcn_consys_hw.c:855-858` | `gConEmiPhyBase == 0` | 直接 `return -1`，日志 `EMI base address is invalid` |

而 `consys_ic_hw_power_ctrl(ENABLE)`（`mtk_wcn_consys_hw.c:652`）的返回值**被丢弃**（没有 `iRet +=`），所以 PMIC/时钟拿不到也只是打日志，不报错。

`polling_consys_chipid()`（`mt6873.c:1035`）读的是 `conn_reg.mcu_top_misc_off_base + CONSYS_IP_VER_OFFSET(0x10)`，期望值 `CONSYS_IP_VER_ID = 0x10070000`（`mt6873.h:113`），失败重试 10 次、每次 20ms，失败就 `return -1`。成功后会顺手打印 HW/FW version 并调用 `consys_dl_rom_patch()`（`mt6873.c:1075`）——**你日志里那三份 rom patch 的 `EmiOffset` 就是在这里打出来的**，不是 `sw_init` 阶段。

### 2.3 结论：`finish(0)` 意味着什么

`mtk_wcn_consys_hw_pwr_on()` 只返回 `reg_ctrl + gpio_ctrl` 的和（`mtk_wcn_consys_hw.c:859-863`）。`finish(0)` 只能证明：

- EMI base 有效、CONNSYS IP version 读到了 `0x10070000`（芯片内部寄存器总线通）
- rom patch 三份已 memcpy 进 EMI
- **CPU 复位释放后的 `0x18002600 == 0x1D1E` 检查没通过也照样返回 0**（见 3.3）

所以"上电成功"和"MCU 起来了"是两件事，现有日志只能证明前者。

---

## 3. 问题 2：`wmt_core_stp_init()` 在 BTIF 模式下做什么

`wmt_core_stp_init()` 全文在 `wmt_core.c:779-931`。BTIF 路径（`wmtHifConf.hifType == WMT_HIF_BTIF`）的步骤与**每个失败码**：

| # | 动作 | 行号 | 失败返回 | 对应日志串 |
|---|---|---|---|---|
| 0 | `wmtInfoBit & WMT_OP_HIF_BIT` 检查 | 792-796 | **-1** | `WMT-CORE: no hif info!` |
| 1 | SDIO 时才做（本机跳过） | 800-820 | -2 / -3 | `turn on SLOT_SDIO2 fail` |
| 2 | `WMT_CTRL_STP_OPEN` → `wmt_ctrl_stp_open()` | 828 | **-4** | `WMT-CORE: wmt open stp`；内层 `mtk_wcn_stp_open_btif fail(%d)`、`[STP-BTIF] STP open btif fail(%d)`、`stp_reg cb fail` |
| 3 | UART 才做（跳过） | 835 | -5 | `change host baudrate(%d) fails` |
| 4 | 先关 EN/RDY，再把 host 设成 **`MTKSTP_BTIF_MAND_MODE`** 并 EN=1 | 838-880 | **-7** | `WMT-CORE: stp_init <1><2> fail:%d` |
| 5 | `wmt_core_hw_check()` —— **第一次真正跟 MCU 说话** | 886 | **-8** | `hw_check fail:%d`（内层 `get hwcode (chip id) fail (%d)`） |
| 6 | co_clock_ctrl（本机 co_clock=0 → DIS） | 892-899 | 不影响 | `pctx->p_ic_ops->co_clock_ctrl(...)` |
| 7 | `p_ic_ops->sw_init(&wmtHifConf)` | 902 | **-10**（或 -9 若 ops 为 NULL） | `gMtkWmtCtx.p_ic_ops->sw_init fail:%d` |
| 8 | UTC 时间同步 + `WMT_STP_CONF_RDY=1` | 914-922 | 返回该步结果 | — |

### 3.1 前置条件（缺一个就在上表某个码上退出）

1. **`--hif` 必须先成功下发成 `WMT_OPID_HIF_CONF` op**（否则第 0 步 `-1`）。
   `wmt_dev.c:832` 的 `WMT_IOCTL_SET_STP_MODE` → `wmt_lib_set_hif(arg)` → `wmt_lib.c:641`。
   `arg = 0x23` 的解析（已逐位核对，**你的参数是对的**）：
   - `hifconf & 0xF = 0x3` = `STP_BTIF_FULL`（`wmt_dev.h:21`）→ `hifType = WMT_HIF_BTIF`，`mtk_wcn_stp_set_if_tx_type(STP_BTIF_IF_TX)`
   - `(hifconf & 0xF0) >> 4 = 0x2` = `WMT_FM_COMM`（`wmt_core.h:115`），合法
   - 若 FM 位不合法会 `return -2`，**HIF op 根本不会入队**，最终表现为第 0 步的 `no hif info`。这是一个容易踩的坑，值得在日志里确认一次。
2. **`/dev/stpwmt` 只是用户态入口，`stp_open` 并不检查它有没有被 open**。`wmt_ctrl_stp_open()`（`wmt_ctrl.c:532`）在 BTIF 下做的是：`wmt_ctrl_ul_cmd()`（可能需要 srh）→ `mtk_wcn_stp_open_btif()`（`stp_core.c:3302` → `stp_btif.c:66` → `mtk_wcn_btif_open("CONSYS_STP", &id)`）→ `mtk_wcn_stp_rxcb_register()` → `mtk_wcn_stp_register_event_cb(WMT_TASK_INDX, …)` → 置 `WMT_STAT_STP_OPEN`。真正的前提是 **BTIF 平台驱动已 probe 成功**（`drivers/misc/mediatek/btif/`，`mtk_btif.c`），不是文件节点。
3. **srh 应答（`srh_patch` / `srh_rom_patch`）是必需前置**，但**只在需要时**：
   - `wmt_ctrl_get_rom_patch_info()`（`wmt_ctrl.c:649`）在 `pDev->pWmtRomPatchInfo[WMTDRV_TYPE_WMT]` 为空时发 `srh_rom_patch`；
   - `wmt_ctrl_patch_search()`（`wmt_ctrl.c:583`）发 `srh_patch`；
   - 两者都走 `wmt_ctrl_ul_cmd()`（`wmt_ctrl.c:433`），`timeoutValue = 6000`（`wmt_ctrl.c:455`），超时打印 `wait signal timeout` 并返回 `-2`。
   你的日志里三份 patch 已经刷出 `EmiOffset`，说明 **`srh_rom_patch` 这条握手是通的**，可以排除。
4. **BTIF 模式切换时序**（容易被忽略的一点）：
   - `stp_init` 里 host 先被设成 **MAND 模式**（`MTKSTP_BTIF_MAND_MODE = 1<<3`，`stp_core.h:103`）；
   - `mtk_wcn_soc_sw_init()` 开头（`wmt_ic_soc.c:1230-1231`）判断 `emiInfo->pda_dl_patch_flag`：本机 `pda_dl_patch_flag = 1`（`mt6873.c:210`），所以**不在下载前切 FULL**；
   - 切 FULL 是在 patch + `init_table_3`（WMT reset）之后（`wmt_ic_soc.c:1340-1341`）。也就是说，**`get hwcode` 与 `WMT reset` 这两次 MCU 交互都发生在 MAND 模式下**，如果 BTIF 的 MAND 帧格式没被正确认，会卡在这里。

### 3.2 `sw_init` 内部（BTIF + pda 路径）可能的失败码

`mtk_wcn_soc_sw_init()` = `wmt_ic_soc.c:1184`：

| 返回 | 位置 | 含义 / 日志 |
|---|---|---|
| -1 | 1216-1227 | `gp_soc_info`/`pWmtHifConf` 为空，或 `get emi info fail!` |
| -6 | 1265-1267 | `patch info perpare fail(%d)`（内含 `srh_patch`） |
| -7 | 1291-1293 | `patch dwn fail (%d),patch_index(%d)` |
| **-8** | 1299-1301 / 1331-1333 | **`init_table_3 fail(%d)` —— 就是 WMT reset 没回 EVT** |
| -21 | 1355-1357 | `get_a_die_script fail(%d)`（A-DIE 不存在，会 aee dump） |
| -22 | 1368-1370 | `init_wifi_config fail(%d)` |
| -20/-22/-23 | 1444-1460 | epa / epa_elna / invert_cr |
| -9 | 1482-1484 | `calibration failed` |
| -10 | 1466-1468 / 1494-1496 | `init_coex fail(%d)` |

`init_table_3` 只含一条命令：`WMT_RESET_CMD = {0x01,0x07,0x01,0x00,0x04}`（`wmt_ic_soc.c:144`，表在 801-803）。**这是"让 MCU 跳到 patch 里"的那一条**，见 4.2。

### 3.3 `wmt_core_hw_check()`：判断 MCU 是否应答的第一现场

`wmt_core_hw_check()`（`wmt_core.c:1017`）第一件事：

```
wmt_core_reg_rw_raw(0, GEN_HCR /*0x80000008*/, &chipid, mask)   // wmt_core.c:1026
```

`wmt_core_reg_rw_raw()`（`wmt_core.c:623`）是**通过 STP 发一条"读寄存器"命令并等 EVT**（`Tx REG_CMD fail` / `Rx REG_EVT fail` 就是它的错误串）。也就是说这一步必须 MCU 活着并正确回包。

- 成功 → 打印 `get hwcode (chip id) (0x6873)`，接着走 `sw_init`
- 失败 → `get hwcode (chip id) fail (-2/-3)` → `hw_check fail:-2` → `stp_init` 返回 **-8** → `pwr_on` 返回 **-3**

**这行日志是"MCU 到底有没有在跑 STP"的唯一干净判据**，比 cpupcr 那行可靠得多。

---

## 4. 问题 3：硬件上电后 MCU 靠什么真正开始运行

### 4.1 rom patch 下载到 EMI **不会自动执行**

`mtk_wcn_soc_rom_patch_dwn()`（`wmt_ic_soc.c:3503`，就是你日志里 `Name=… EmiOffset=…` 的来源，打印在 3600 行）干的事只有：

1. 通过 `wmt_ctrl(GET_ROM_PATCH_INFO)` 拿 patch 文件名/4 字节地址（这一步走 srh 用户态握手，`wmt_ctrl.c:649`）
2. `ioremap_nocache(emi_ap_phy_addr + patchEmiOffset, patchSize)`
3. `osal_memcpy_toio()` 把 patch body 写进去
4. 顺带把 buildtime 写进 EMI（调试用）

**全程零次 MCU 交互**。所以"三份 patch 下载成功"只证明：EMI 映射正确 + 文件/偏移表正确 + 用户态应答器正常，**不证明 MCU 起来了**。这一点之前被误读为"MCU 在跑"。

### 4.2 真正让 MCU 跑起来的三个动作

| 动作 | 代码 | 说明 |
|---|---|---|
| ① 释放 CPU 软复位 | `consys_hw_reset_bit_set(DISABLE)`，`mt6873.c:608-612` | 写 `AP_RGU 0x10007018`：`[31:24]=0x88` key + **`[12]=0`** 释放复位（ENABLE 时 `[12]=1` 先 assert，`mt6873.c:603-607`） |
| ② 写备用启动入口（EMI 内地址） | `consys_emi_entry_address()`，`mt6873.c:1133` | `0x18002504 = 0xF0110000`、`0x18002508 = 0xF01D0000`（`mt6873.h:269-272`）——正好对应你日志里 BT `0x110000` / WiFi `0x1d0000` |
| ③ 一条 STP 命令触发重载 | `WMT_RESET_CMD = {0x01,0x07,0x01,0x00,0x04}`，`wmt_ic_soc.c:144` | 在 `init_table_3` 里，patch 之后发；MCU（ROM 代码）收到后跳到 EMI 里的 patch 入口 |

**结论：需要额外动作，而且是"寄存器复位释放 + STP 命令"两个层次的配合，不是单写一个寄存器唤醒，也不是 memcpy 就自执行。**

### 4.3 MCU 活着的判据：`0x18002600 == 0x1D1E`

`consys_hw_reset_bit_set(DISABLE)` 释放复位后（`mt6873.c:613-630`）：

- 轮询 `conn_reg.mcu_base + 0x600`，直到读到 `0x1D1E`（注释写明：CONNSYS CPU 进入 `cos_idle_loop`）
- 最多 `cnt > 10` 次（每次 `msleep(20)`），**超时只是 break，不报错**
- **每次失败都会打印三行**：`0x18002600(0x%x)`、`0x1800216c(0x%x)`、`0x18007104(0x%x)`

所以设备上只要 `grep '0x18002600' dmesg`：

- **没有任何输出** → 第一次就读到 `0x1D1E`，MCU 进了 idle loop（ROM 起得来）
- **有输出且值不是 0x1D1E** → MCU 没进 idle loop，问题在复位/时钟/电源/入口地址，与 STP、srh、BTIF 全都无关

### 4.4 `stp_dbg_poll_cpupcr` 读的到底是什么地址

`stp_dbg_poll_cpupcr()`（`stp_dbg.c:2099`）在 `cmd != 0` 时打印（`stp_dbg.c:2197`）：

```
CONNSYS cpu:0x%x/bus:0x%x/dbg_cr1:0x%x/dbg_cr2:0x%x/EMIaddr:0x%x
```

五个值分别来自 `stp_dbg_soc_read_debug_crs(CONNSYS_CPU_CLK / BUS_CLK / DEBUG_CR1 / DEBUG_CR2 / EMI_REMAP)`
（`stp_dbg_soc.c:537`，偏移 `wmt_plat.h:223-226`：`0x10c / 0x100 / 0x408 / 0x40c`，相对 `conn_reg.mcu_base`）。

**关键（这就是那四个 0 的来源）**：`stp_dbg_soc.c:555-559`

```
if (chip_id == 0x6765 || … || chip_id == 0x6873 || 0x8168 || 0x6853 || 0x6833)
        return 0;
```

`0x6873` 在列表里 ⇒ **前四个字段恒为 0，与 MCU 状态无关**。之前"cpu=0 说明 MCU 没跑"的推断不成立。

只有 `EMIaddr` 走的是另一条路：读 `conn_reg.topckgen_base + 0x380`（`CONSYS_EMI_MAPPING_OFFSET`，`mt6873.h:85`）。
它的写入口是 `consys_emi_set_remapping_reg()`（`mt6873.c:1723`）：
`CONSYS_REG_WRITE_OFFSET_RANGE(reg, gConEmiPhyBase, 0, 16, 20)` → 按宏（`mtk_wcn_consys_hw.h:80-85`）= `(base>>16) & 0xFFFFF`。
`0xbf000000 >> 16 = 0xbf00` ⇒ **`EMIaddr:0xbf00` 恰好证明 EMI 重映射寄存器写对了**，是个正面信号。

真正的 CPUPCR 在别处：`consys_read_cpupcr()`（`mt6873.c:1870`）读
`conn_reg.mcu_conn_hif_on_base + CONSYS_CPUPCR_OFFSET(0x104)`（`mt6873.h:287`），
而且复位释放的调试打印里直接把它写成字面量：**`0x18007104`**（即 `mcu_conn_hif_on_base = 0x1800_7000`）。

### 4.5 "读到 0 意味着什么"——分两类回答

- **cpu/bus/dbg_cr1/dbg_cr2 = 0**：源码写死，**什么都不意味**（要当作日志 bug 看待）。
- **`0x18002600` = 0 或 `0x18007104`(CPUPCR) = 0**：才意味着 MCU 的 PC 没指向有效代码（没进 idle loop / 没在跑），即复位没真正释放、时钟/电源没到、或入口地址不对。

---

## 5. 问题 4：CONNSYS 的电源/时钟是否真的依赖 modem

**结论：不作为硬依赖。** 三条源码证据：

1. **co-clock 在本平台被硬编码关闭。**
   `consys_co_clock_type()` 直接 `return 0`（`mt6873.c:519`）；`wmt_plat_init()` 里 `gCoClockFlag` 就取这个值（`wmt_plat_alps.c:355-360`）；`wmt_lib.c:420-421` 对 SOC 再用 `wmt_plat_soc_co_clock_flag_get()` 覆盖一次。
   co-clock 一旦为 0，`mtk_wcn_consys_hw_reg_ctrl()` 走的是 **"不开 clk_buf、把 VCN28 设成 HW 模式并打开 VCN28 LDO"** 这一支（`mtk_wcn_consys_hw.c:604-628`），用的是自己的 XO，与 modem 无关。
   （反过来：如果你的内核/DT 里 co_clock 被弄成非 0，才会去要 modem 侧的 26M，那才会真依赖。值得顺手确认一遍 `dmesg | grep -i "co clock"` 没出现 `co clock type(N),turn on clk buf`。）

2. **MD 直连路径是可选项，源码显式容忍缺失。**
   `consys_emi_set_remapping_reg()`（`mt6873.c:1710`）：

   ```
   #if IS_ENABLED(CONFIG_MTK_ECCI_DRIVER)
       mdPhy = get_smem_phy_start_addr(MD_SYS1, SMEM_USER_RAW_MD_CONSYS, &size);
   #endif
   if (size == 0)
       WMT_PLAT_PR_INFO("MD direct path is not supported\n");   // mt6873.c:1739
   else
       /* 写 CONSYS_EMI_AP_MD_OFFSET (0x39C) */
   ```

   这是给 WiFi FW 日志/met 直连用的共享内存映射，**不是启动条件**。`dmesg | grep "MD direct path"` 看到 "is not supported" 属正常。

3. **CCCI 头文件被 include 但只服务于上面那段可选路径。**
   `mt6873.c:76` 有 `#include <mtk_ccci_common.h>`，全文对 ccci 的引用只有 `get_smem_phy_start_addr()` 一处（在 `#if` 里）。`grep -n ccci mt6873.c` 除 include 外无其它命中。

**关于 `port ccci_0_200 read data fail when md_state = 0`**：这条是 ECCCI/CCCI 虚拟端口（port 200）在 MD 未启动时的报错，属于 modem 子系统自己的日志，本分析在 CONSYS 侧**找不到任何以它为前置条件的代码**。它现在的实际作用只是噪音，会淹没真正的错误——建议排查时直接过滤掉（见第 7 节），不要被它牵着走。

**如果确实要"先把 modem 拉起来/绕过"**（仅在第 1 条被推翻、即 co_clock 非 0 时才有意义）：
- 绕过：确认 `gCoClockFlag` 为 0（`mt6873.c:519` 的 `return 0` 不被改），并确认 `mediatek,connectivity-combo` 节点的 `co-clock` 相关属性没有强行打开；
- 拉 modem：MT6873 的 MD 由 `ccci` + `md_rom` 走 SCP/CCIF，Linux 下没有可用实现，代价远高于本问题所需。

---

## 6. 问题 5：按可能性排序的三条排查动作

> 每条都给：看哪个文件/函数 → 在设备上执行什么 → 期望看到什么 → 不符合时怎么走。

### 动作 1（先做，1 分钟）：确定 `opfunc_pwr_on` 的三个出口里走了哪一个

- **依据**：`wmt_core.c:1170`（"already powered on"）、`1182`（"HW_PWR_ON fail"）、`1194`（"stp_init fail"）
- **命令**：
  ```sh
  dmesg | grep -nE 'WMT-CORE.*(already powered on|HW_PWR_ON fail|wmt_core_stp_init fail)|func\([0-9]+\) pwr_on fail'
  ```
- **期望**：因为已有 `CONSYS-HW-PWR-ON, finish(0)`，应当命中
  `WMT-CORE: wmt_core_stp_init fail (-N)` 和 `func(3) pwr_on fail(-3)`。
  后者来自 `wmt_core.c:1312`，**会把 pwr_on 的返回码补上**（用户态的 `OPID(1) type(4) fail` 没有码，这行有）。
- **若命中 `already powered on`** → 状态机残留（`eDrvStatus[WMT] != DRV_STS_POWER_OFF`）。重启后**只跑一次** `wmt_wifi_up`；不要重复调用，也别在脚本里 `&` 后台并发跑两个。
- **若命中 `HW_PWR_ON fail`** → 与 `finish(0)` 矛盾，说明是多轮重试里前面几轮失败（注意 `wmt_core.c:1183-1187` 的 `if (retry-- == 0)` 是**倒着判断的**，实际会重试 `WMT_PWRON_RTY_DFT+2` 次）。此时去查 `polling_consys_chipid` 的 `Read CONSYS version id(0x%x)` 打印值。
- **若命中 `stp_init fail (-N)`** → 按 N 进入动作 2/3：`-4` STP 打开失败、`-8` hw_check（MCU 不应答）、`-10` sw_init 内部。

### 动作 2（核心判据）：MCU 到底有没有起来

- **依据**：`mt6873.c:613-630`（`0x18002600` 轮询打印 + 期望 `0x1D1E`）、`mt6873.c:1133`（entry 地址）、`wmt_core.c:1026`（`GEN_HCR` 读）
- **命令**：
  ```sh
  dmesg | grep -nE '0x18002600|0x18007104|0x1800216c'      # 复位释放后的 idle-loop 轮询
  dmesg | grep -nE 'consys version id|consys HW version id|get hwcode'   # 芯片/固件版本、MCU 应答
  ```
- **期望**：
  - `0x18002600` **无任何输出**（第一次即 `0x1D1E`），且 `consys version id(0x10070000)`、`get hwcode (chip id) (0x6873)` 都在 → MCU 起来了，问题在 STP 上层（模式/帧格式），直奔动作 3。
  - `0x18002600(0x0)` 之类反复出现，或根本没有 `get hwcode` 成功行 → **MCU 没起来**，与 srh/用户态/BTIF 无关，去查复位释放与时钟/电源。
- **补充直读（不用重编内核）**：若内核有 `/dev/mem` 且系统里有 `devmem`（busybox 亦可）：
  ```sh
  devmem 0x18002600     # 期望 0x1D1E；0x0 = MCU 未进 idle loop
  devmem 0x18007104     # CPUPCR（MCU 的 PC 采样），0x0 = PC 不前进
  devmem 0x18002504     # 期望 0xF0110000（BT patch 入口）
  devmem 0x18002508     # 期望 0xF01D0000（WiFi patch 入口）
  devmem 0x10007018     # AP_RGU，bit12 应为 0（复位已释放）
  ```
  地址来源：`0x18002600 = mcu_base(0x1800_0000)+0x600`、`0x18007104 = mcu_conn_hif_on_base(0x1800_7000)+0x104`、`0x10007018 = ap_rgu_base(0x1000_7000)+0x18`，均由源码里的打印串与偏移（`mt6873.h:269-272,287`、`CONSYS_CPU_SW_RST_OFFSET 0x18`）反推。
- **若读到 `0x18002600 == 0`**：按 `mtk_wcn_consys_hw_reg_ctrl` 顺序回查 `dmesg | grep -iE 'VCN|regulator|clk_prepare_enable|pm_runtime|CONSYS-HW-REG-CTRL'`，重点看 PMIC 5 个 regulator 是否 `Regulator_get … fail`（`mt6873.c:499-513`）——这些失败**不会阻断返回值**，只在日志里留痕。

### 动作 3：确认 BTIF 链路与模式切换（仅在动作 2 判定"MCU 起来了"时才做）

- **依据**：`wmt_ctrl.c:532`（`stp_open`）、`stp_btif.c:66`（`mtk_wcn_btif_open`）、`wmt_ic_soc.c:1133-1178`（`_wmt_soc_mode_ctrl`：先 `init_table_1_2` 查询，再切 FULL，再 `init_table_5`）、`wmt_ic_soc.c:144`（`WMT_RESET_CMD`）
- **命令**：
  ```sh
  dmesg | grep -nE 'STP-BTIF|btif|BTIF' | head -50
  dmesg | grep -nE 'invalid stp mode|invalid fm mode|no hif info|hif_info had been set|luncher set STP mode'
  dmesg | grep -nE 'enable host STP-BTIF-FULL mode|query stp default|init_table_1_2|init_table_4|init_table_5|init_table_3|wmt reset'
  ```
- **期望**：
  - `luncher set STP mode success!`（`wmt_dev.c:869`，注意源码里就拼成 luncher）——证明 `--hif 0x23` 真的入队成功（排除动作 1 里 `-1` 的可能）
  - `[STP-BTIF] STP open bitf OK`（`stp_btif.c:85`，源码里 `bitf` 是原样拼写，grep 要用它；这条是 DBG 级，可能被级别关掉）
  - `enable host STP-BTIF-FULL mode`（`wmt_ic_soc.c:1169`；失败版是 1166 行 `… fail(%d)`，ERR 级一定可见）——证明已经过了 MAND 阶段，走到了 FULL
  - `wmt reset` 成功（`init_table_3` 不返回 -8）
- **不符合时**：`STP open btif fail(N)` → BTIF 平台驱动没 probe 或 owner 已被占用（`/sys/bus/platform/drivers/` 下查 btif）；`init_table_3 fail` / `wmt reset` 超时 → MCU 不认 STP 帧，回到动作 2 复核 MCU 状态。

**附带提醒（与"没有 wlan0"直接相关）**：即使 pwr_on 修好，WiFi 的 func_on 在 BTIF 下走的是异步路径——
`opfunc_func_on()` 对 `WMTDRV_TYPE_WIFI` 只是 `wmt_lib_put_worker_op(WMT_OPID_WLAN_PROBE)` 后立即 `return 0`（`wmt_core.c:1328-1338`），真正干活的是 `opfunc_wlan_probe()`（`wmt_core.c`），它在 BTIF 下会先打印
`not implemented yet hifType: 0x2, unspecified wifi_hif` 然后继续调 `gpWmtFuncOps[WIFI]->func_on` → `wmt_func_wifi_on()`（`wmt_func.c:783`）→ 需要 `mtk_wcn_wlan_probe` 已注册。所以"pwr_on 成功但没 wlan0"是完全可能的独立故障，别把它和本次失败混为一谈。

---

## 7. dmesg 过滤命令清单（关键日志串 → 命令）

### 7.1 三个失败出口 / 返回码

| 日志串 | 出处 | 命令 |
|---|---|---|
| `WMT-CORE: already powered on, WMT DRV_STS_[0x…]` | `wmt_core.c:1170` | `dmesg \| grep -F 'already powered on'` |
| `WMT-CORE: WMT_CTRL_HW_PWR_ON fail iRet(N)` | `wmt_core.c:1182` | `dmesg \| grep -F 'WMT_CTRL_HW_PWR_ON fail'` |
| `WMT-CORE: wmt_core_stp_init fail (N)` | `wmt_core.c:1194` | `dmesg \| grep -F 'wmt_core_stp_init fail'` |
| `func(3) pwr_on fail(-3)` | `wmt_core.c:1312` | `dmesg \| grep -E 'func\([0-9]+\) pwr_on fail'` |

### 7.2 stp_init 内部

```sh
dmesg | grep -F 'no hif info'
dmesg | grep -E 'wmt open stp|STP open btif fail|stp_reg cb fail'
dmesg | grep -F 'stp_init <1><2> fail'
dmesg | grep -E 'hw_check fail|get hwcode'
dmesg | grep -F 'sw_init fail'
dmesg | grep -E 'init_table_[0-9] fail|wmt reset|enable host STP-BTIF-FULL mode'
```

### 7.3 上电/时钟/电源

```sh
dmesg | grep -E 'CONSYS-HW-(PWR-ON|REG-CTRL|GPIO-CTRL)|CONSYS_EMI_MAPPING|MD direct path'
dmesg | grep -E '0x18002600|0x18007104|0x1800216c'
dmesg | grep -iE 'Regulator_get|clk_prepare_enable|pm_runtime|co clock'
dmesg | grep -E 'Read CONSYS version id|consys version id|consys HW version id|consys FW version id'
```

### 7.4 srh / 用户态握手

```sh
dmesg | grep -E 'wait signal timeout|wmt_ctrl_ul_cmd fail|srh'
dmesg | grep -E 'wmt_ctrl_ul_cmd'
```

### 7.5 关于日志级别

`WMT_ERR_FUNC` 被 `gWmtDbgLvl >= WMT_LOG_ERR` 包着（`wmt_exp.h:58-62`），而 `WMT_LOG_ERR = 0`（`wmt_exp.h:96`），所以 **ERR 级永远会打印**——上面那些 `WMT-CORE:`/`hw_check fail` 一定在 dmesg 里，只看你有没有 grep 对。相对地 `WMT_INFO_FUNC`（`>= 2`）和 `WMT_DBG_FUNC`（`>= 3`）可能被关掉（`WMT_PLAT_PR_*` 不受此门控，`wmt_plat.h:52-76`，所以我给的 `0x18002600` 和 `CONSYS-HW-PWR-ON` 一定在）。要提级别用 `wmt_lib_dbg_level_set()`（`wmt_lib.c:2487`）；STP 侧另有 `mtk_wcn_stp_dbg_level()`（`stp_core.c:251`，默认 `STP_LOG_INFO`，`stp_core.c:35`）。

### 7.6 建议把噪音掐掉

```sh
dmesg | grep -vE 'ccci_0_[0-9]+ read data fail when md_state' | tail -200
```

---

## 8. 上游 / 社区情况（如实说明）

- **没有找到针对本故障的上游补丁。** 主线 `mt76` 覆盖的是独立 PCIe/SDIO 卡（MT7615/7915/7921/7663 一类），SoC 内嵌 CONNSYS 走的是厂商私有 STP/BTIF 通路，**上游没有对应驱动**，也就谈不上"上游修复"。目前能查到的公开记录里，也没有 MT6873/MT6875 在非 Android Linux 下把 CONNSYS WiFi 跑通的案例。
- 可对照的两份公开材料（**均非修复**，只是同族代码/同类日志）：
  - 旧版 MTK `conn_soc` 驱动镜像（同样是 `wmt_core.c` 的 `opfunc_pwr_on` / `DRV_STS_POWER_OFF` 逻辑），可用来说明这套状态机十年没变：
    <https://android.googlesource.com/kernel/mediatek/+/3be93a68c209393cfe24a842e2d5896a17ea37dc/drivers/misc/mediatek/conn_soc/common/core/wmt_core.c>
  - 有人在论坛贴出的**新驱动（conninfra）**日志，其中同一阶段叫 `_consys_polling_chipid_int:306 Read CONNSYS HW IP version successfully`：
    <https://www.right.com.cn/forum/forum.php?mod=viewthread&action=printable&tid=8448031>
    这条正好印证第 6 节动作 2 的判据（新驱动把"读到 IP version"作为成功标志），而本机日志里对应的是 `consys version id(0x10070000)`。
- 实务建议：这套 4.14 的 CONSYS 树在 Linux 下属于"没人走过"的路径，短期把 WiFi 交给 USB 网卡、把 CONSYS 当独立课题推进，成本更低。

---

## 9. 附录：关键位置索引

| 主题 | 文件:行 |
|---|---|
| opfunc_pwr_on 三个出口 | `core/wmt_core.c:1161/1170/1182/1194` |
| OPID 表 | `core/wmt_core.c:299-306` |
| stp_init 全文 | `core/wmt_core.c:779-931` |
| hw_check（GEN_HCR 读） | `core/wmt_core.c:1017/1026` |
| STP 寄存器读写 | `core/wmt_core.c:623` |
| func_on → pwr_on 复用 | `core/wmt_core.c:1310-1316` |
| wifi 异步 probe | `core/wmt_core.c:1328` + `opfunc_wlan_probe()` |
| `--hif` 解析 | `core/wmt_lib.c:641-684` |
| co_clock for SOC | `core/wmt_lib.c:420-421`、`platform/wmt_plat_alps.c:339/355-360` |
| HW_PWR_ON → plat → soc | `core/wmt_ctrl.c:128/416/427`、`platform/wmt_plat_alps.c:552-560` |
| stp_open（BTIF 分支） | `core/wmt_ctrl.c:532-571` |
| srh 握手 / 超时 6000ms | `core/wmt_ctrl.c:433/455/583/649` |
| consys 上电总序列 | `platform/mtk_wcn_consys_hw.c:587-676` |
| consys 上电入口 / EMI 检查 | `platform/mtk_wcn_consys_hw.c:849-865` |
| CPU 复位 assert/deassert + 0x1D1E | `platform/mt6873.c:595-655`（assert 603-607，deassert 608-612，轮询 613-630） |
| 芯片 ID 轮询 + rom patch 触发 | `platform/mt6873.c:1035-1085` |
| patch 入口地址寄存器 | `platform/mt6873.c:1133-1141`、`mt6873.h:269-272` |
| EMI 重映射（含 MD 直连可选） | `platform/mt6873.c:1710-1745` |
| CPUPCR 真读 | `platform/mt6873.c:1870-1875`、`mt6873.h:287` |
| co_clock 硬编码 0 | `platform/mt6873.c:519` |
| PMIC regulator 获取 | `platform/mt6873.c:499-513` |
| debug_cr 对 0x6873 返回 0 | `linux/stp_dbg_soc.c:537-585`（关键在 555-559） |
| cpupcr 日志行 | `linux/stp_dbg.c:2099/2197` |
| sw_init 全流程 | `core/wmt_ic_soc.c:1184-1440` |
| WMT_RESET_CMD / init_table_3 | `core/wmt_ic_soc.c:144-145/801-803` |
| BTIF 模式切换 | `core/wmt_ic_soc.c:1133-1178/1228-1234/1339` |
| rom patch 仅为 memcpy 进 EMI | `core/wmt_ic_soc.c:3503-3665`（日志 3600） |
| BTIF open | `linux/stp_btif.c:66`、`core/stp_core.c:3302` |
| 日志宏门控 | `wmt_exp.h:41-73/92-96` |

---

## 10. 独立复核与勘误（2026-10-20 第二次取源）

### 10.1 取源方式与 HTTP 状态（如实记录）

| 通道 | 结果 |
|---|---|
| `GET https://api.github.com/repos/mt6873-dev/android_kernel_xiaomi_mt6875` | **200**，`default_branch = SukiSU-Ultra` |
| `GET .../branches` | **200**，只有 `SukiSU-Ultra` 一支（与 §1 一致） |
| `GET .../contents/<path>?ref=SukiSU-Ultra` → base64 解码 | **200**，全部文件取回成功 |
| `curl -sSL https://raw.githubusercontent.com/.../<path>`（本次复测） | **不可用**：`HTTP=000`，`curl: (28) Connection timed out after 60011 ms`；改走 `-x http://127.0.0.1:7897` 亦 `curl: (7) Failed to connect` |

> §1 记录 raw 返回 200（首次抓取时），本次复测已不可达。两次取到的文件**字节数完全一致**（`wmt_core.c 116709`、`wmt_ctrl.c 34962`、`stp_core.c 108888`、`wmt_ic_soc.c 135946`、`stp_dbg.c 82292`、`stp_dbg_soc.c 16561`、`mt6873.c 88721`、`mtk_wcn_consys_hw.c 36424`、`wmt_plat_alps.c 56530`），可认定同一份内容，§2–§9 的结论均可复现。

### 10.2 已核对通过的加载性事实（逐条对源码/头文件确认）

| 事实 | 出处（已用 `grep` 在本地副本上确认） |
|---|---|
| `PLATFORM_SOC_CHIP = 0x6873` | `platform/mt6873.h:46` |
| `CONSYS_IP_VER_ID = 0x10070000` | `platform/mt6873.h:113` |
| `CONSYS_EMI_BT_ENTRY_ADDRESS = 0xF0110000` | `platform/mt6873.h:270` |
| `CONSYS_CPUPCR_OFFSET = 0x00000104` | `platform/mt6873.h:287` |
| `MTKSTP_BTIF_MAND_MODE = STP_MODE_BIT(3)` | `core_include/stp_core.h:103` |
| `pda_dl_patch_flag = 1`（所以 FULL 模式在 patch+reset **之后**才切） | `platform/mt6873.c:211` |
| `WMT_RESET_CMD = {01 07 01 00 04}` / `init_table_3` 只有它一条 | `core/wmt_ic_soc.c:144-145`、`801-803` |
| `stp_dbg_soc_read_debug_crs()` 对 `0x6873` 直接 `return 0` | `linux/stp_dbg_soc.c:555-559` |
| rom patch 只做 `ioremap + memcpy_toio`，无 MCU 交互 | `core/wmt_ic_soc.c:3609-3614` |

### 10.3 勘误 1：`mcu_base` 不是 `0x1800_0000`，而是 `0x1800_2000`

§6 动作 2 的地址推导里写「`0x18002600 = mcu_base(0x1800_0000)+0x600`」，算术不成立（`0x18000000+0x600 = 0x18000600`）。

用源码里**两条独立的打印字面量**反解：

- `consys_hw_reset_bit_set()` 读 `conn_reg.mcu_base + 0x600`，打印成 **`0x18002600`**（`mt6873.c:617-622`）
- 同一循环里读 `conn_reg.mcu_base + 0x16c`，打印成 **`0x1800216c`**（`mt6873.c:623-624`）

两者相减：`0x18002600 - 0x600 = 0x1800216c - 0x16c = 0x1800_2000` ⇒ **`mcu_base = 0x1800_2000`**。

**影响**：`devmem 0x18002600` / `0x18007104` / `0x18002504` / `0x18002508` / `0x10007018` 这几个**字面地址是对的**（直接抄打印串/头文件），但**任何"mcu_base + 某个偏移"的地址都要按 `0x1800_2000` 起算**，否则整体偏 `0x2000`。`mcu_conn_hif_on_base = 0x1800_7000`（`0x18007104 - 0x104`）不受影响。

### 10.4 勘误 2：`consys_ic_hw_power_ctrl()` 返回值被丢弃的行号是 `634-635`，不是 `652`

`mtk_wcn_consys_hw_reg_ctrl(1, …)` 中：

```c
if (wmt_consys_ic_ops->consys_ic_hw_power_ctrl)
        wmt_consys_ic_ops->consys_ic_hw_power_ctrl(ENABLE);   /* ← 无 iRet +=，失败被吞 */
```

在 `mtk_wcn_consys_hw.c:634-635`（`652` 是 `consys_hw_spm_clk_gating_enable()`）。结论不变：**PMIC/时钟侧的失败不会改变 `finish()` 的值**，只能靠 `dmesg | grep -iE 'Regulator_get|clk_prepare_enable|VCN'` 单独验。

### 10.5 新增判据（最重要）：`pwr_on` 的返回码一直在 dmesg 里

`opfunc_func_on()` 里：

```c
iRet = opfunc_pwr_on(pWmtOp);
if (iRet) {
        WMT_ERR_FUNC("func(%d) pwr_on fail(%d)\n", drvType, iRet);   /* wmt_core.c:1312 */
        osal_assert(0);
        return -3;
}
```

`WMT_ERR_FUNC` 是 `gWmtDbgLvl >= WMT_LOG_ERR(=0)` 门控（`wmt_exp.h:92-96`），**恒打印**。所以"只有 `OPID(1) type(4) fail`、没有返回码"只是**没 grep 到这行**：

```sh
dmesg | grep -E 'func\([0-9]+\) pwr_on fail\(-?[0-9]+\)'
# 期望形如： WMT-CORE: func(3) pwr_on fail(-3)      ← 3 = WIFIDRV
dmesg | grep -F 'wmt_core_stp_init fail'            # -1/-4/-7/-8/-10 也在这行
```

一次 grep 就能把"猜是 stp_init"升级为"确认是 stp_init，且码是哪一个"，请把它作为**第一条动作**（先于 §6 动作 1 执行）。

### 10.6 结论重申（复核后不变）

1. `CONSYS-HW-PWR-ON finish(0)` 只证明寄存器总线通 + patch 已 memcpy 进 EMI + EMI 重映射正确（`EMIaddr:0xbf00`），**不证明 MCU 在跑**。
2. `cpu/bus/dbg_cr1/dbg_cr2 = 0x0` 是 `stp_dbg_soc.c:555-559` 对 `0x6873` 的**硬编码 return 0**，无诊断价值；真判据是 `0x18002600 == 0x1D1E` 与 CPUPCR `0x18007104`。
3. 失败点在 `wmt_core_stp_init()` 的第一次 MCU 交互（`wmt_core_hw_check()` 经 STP 读 `0x80000008`）或 BTIF FULL 模式切换（`init_table_1_2/4/5`）或 `WMT_RESET_CMD`（`init_table_3`）。
4. `md_state = 0` 不是原因：上电路径无任何 modem 检查；唯一耦合是 probe 期 MD direct path，缺失仅打印 `MD direct path is not supported`。

