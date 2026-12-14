# MT6873（红米 10X 5G / atom）Linux 内核移植 · 踩坑总表

> 2026-11-30 状态提示：本文保留引导链和调试方法的历史索引；当前设备、
> 主线版本、已完成子系统和下一步以 `mainline/PROJECT-STATUS.md` 为准。

> 来源：RESUME-2026-10-22.md / FINDINGS-2026-10-21.md / NEXT-WIFI.md 与真机实测记录汇总
> 每条按「症状 → 根因 → 正确做法」写，可直接当检查清单。

## 一、引导链与开机（最容易变砖的一段）

### 1. fastboot boot 在这台 LK 上不可用
- 症状：返回 OKAY，但手机实际没交接，两次都直接进了安卓。
- 结论：不要用 fastboot boot 做临时验证；验证只能「写 recovery + 写 misc BCB + reboot」。

### 2. misc 里残留 BCB → 无限循环
- 症状：开机反复进 recovery、起不来、看门狗复位，长按电源也打不断。
- 根因：misc 里留着 13 字节的 boot-recovery，每次都把系统拉进 recovery。
- 正确做法：Linux 的 init 里尽早清 misc（自愈）；PC 端刷机脚本要在写 BCB 前校验镜像存在且大小正确。

### 3. initramfs 的 init 是 CRLF → 秒重启、串口完全没输出
- 症状：进 Linux 一两秒自己重启，COM6 完全不出现，非常像内核/DTB 问题。
- 根因：首行实际是 #!/bin/busybox sh\r，内核解析出的解释器是 sh\r，执行失败 → 找不到 init → panic。
- 正确做法：从 Windows 塞 shell 脚本一律确认 0 个 \r；打包脚本加硬断言（含 CR 或首行不是 #! 直接拒绝）。
- 附带坑：newc cpio 的 name 字段是「110 字节头 + namesize」整体对齐到 4，只对齐 namesize 会从第二条目开始漂移，表现为找不到 init。

### 4. 把自制 boot 写到 boot 分区 = 自杀
- 症状：无限重启、卡第一屏、adb/fastboot 全不可用。
- 教训：实验只动 recovery + misc，boot 永远保留原厂安卓。

## 二、设备树与 LK（走了最久的弯路）

### 5. LK 拒绝任何被 dtc 重新序列化过的底座 dtb
三次对照实验，结论很硬：

| 变体 | 大小 | 结果 |
|---|---|---|
| 原厂 stock | 166,639 | 能启动 |
| dtc 反编译→重编（不改任何东西） | 166,639 | 与原厂逐字节相同，能启动 |
| 只加一个 26MHz fixed-clock 节点 | 166,711 | 失败 |
| 加节点同时删两个串口 dmas（净小 39 字节） | 166,600 | 失败 |

- 失败日志（expdb）：main dtb is not packed with valid fdt format → boot image dtb_overlay fail → ASSERT at app/mt_boot/bootargs.c:106: fdt_bootargs。
- 与大小无关：只要内容与原厂字节不同就判 invalid。自写 FDT 校验器确认结构合法，ufdt_overlay_do_fixups 报错 0 次（__symbols__ 没问题）。
- 结论：改设备树这条路是死的，别再投入。

### 6. 正确替代：不改 DT，改内核 of_match 兼容别名
- 厂商树的 compatible 是通用名（mediatek,topckgen / infracfg_ao / apmixed / msdc / mt6873-mtu3），主线驱动只认 mediatek,mt8192-* 之类。
- 做法：在主线驱动的 of_match 表里加一条指向厂商通用名，DT 一个字节都不动。

### 7. compatible 陷阱：mediatek,mt8192-mmc 根本不存在
- mtk-sd.c 的 msdc_of_ids 只有 mt2701/2712/6779/6795/7620/7622/7986/8135/8173/8183/8516，没有 mt8192。
- 主线 mt8192.dtsi 自己写的是 "mediatek,mt8192-mmc", "mediatek,mt8183-mmc" → 别名必须用 mediatek,mt8183-mmc。

### 8. vmmc-supply / vcore-supply 让 msdc probe 永远 -EPROBE_DEFER
- 根因：指向厂商 regulator，主线没驱动，mmc_regulator_get_supply() 一直 defer。
- 做法：内核 DT 的 storage 节点删掉这两个属性。

## 三、USB gadget（RNDIS / 串口）

### 9. gadget 起来后必须重新枚举才出现 ttyGS0
- 现象：init 跑完、UDC state=configured，但 COM6 不出来；插拔一次数据线才出现。

### 10. 判据看 state，不看 bind 成功
- 判据：/sys/class/udc/<udc>/state == configured。
- 必须有 ACM-only 回退分支，否则 gadget 配错就彻底失联。

### 11. RNDIS 在 Windows 恒为代码 10，两套描述符都没救

| 版本 | 描述符方案 | 结果 |
|---|---|---|
| v35 | IAD（bDeviceClass=0xEF/02/01）+ 固定 MAC | 代码 10 |
| v36 | 照抄安卓：bcdUSB=0x0210 + MS OS 描述符（use=1、qw_sign=MSFT100、compatible_id=RNDIS/5162001），无 IAD | 代码 10 |

- 设备侧确认描述符写进去了（bcdUSB=0x0210、os_desc/use=1、os_desc/c.1 → configs/c.1）。
- Windows 一直绑 wceisvista.inf / 服务 usbrndis6，ProblemStatus=0xC0000001。
- 关键对照（该早点做）：安卓开 USB 网络共享在这台电脑上正常 → 驱动没问题，差异在端点/接口层（安卓把 RNDIS 放 MI_00，我们的 gadget 前面还有 ACM）。

### 12. 启用 MS OS 描述符（os_desc）会触发内核 panic
- 症状：init 全部跑完（UDC configured、ttyGS0、chroot 到 Arch），随后自行重启，ro.boot.bootreason=kernel_panic，stage2 日志全空。
- 结论：4.14 厂商内核的 os_desc 冷门路径有 bug，不要碰；最小改动只加 IAD、不加 os_desc。

## 四、显示 / DRM

### 13. 黑屏不是省电、不是背光、不是 consoleblank
- 逐项排除：consoleblank=0 已生效、fb0/blank 空、背光 2047、DPMS=On、面板 connected。
- 真正原因：IOMMU 故障打死 weston。
- 证据：mtk-iommu-v2 1401d000.m4u: iommu fault type=0x5 iova=0x7c095000 pa=0x0 larb=0 port=2 read；一次开机 548–1745 次 fault，最早 [1.048] 就出现（用户态还没起），紧跟 MTKDBG attach crtc:0 ... OVL_DSI_SEQ。
- 附带：DRM 的 runtime_status 会变 suspended，power/control=on 单独改没用，必须有 modeset。

## 五、WiFi / connsys（最难的一块）

### 14. 6873 的 WiFi 不走 SDIO —— 最初的方向性错误
- 厂商 connectivity/Makefile:51-60 写死：CONSYS_6885/6893 → CONNAC2X2_SOC3_0 + conninfra；CONSYS_6873 → CONNAC2X2 + connectivity/common，第 93 行 export CONFIG_MTK_COMBO_WIFI_HIF=axi。
- wlan_drv_gen4m.ko 只有 wfdma 符号、无 sdio；DT 只有 msdc0/msdc1（无 msdc2/3）。
- 之前把 ADAPTOR_OPTS 强改成 CONNAC2X2_SOC3_0 是套用了 6885/6893 的配置，方向就错了。

### 15. hif 模式由用户态 ioctl 决定，且一次开机只能设一次
- wmt_dev.c:832 的 WMT_IOCTL_SET_STP_MODE → wmt_lib_set_hif(arg)，低 4 位选模式：1=UART_FULL、3=BTIF_FULL、4=SDIO。
- hif_info 置 1 后再调用只打印 hif_info had been set! 然后忽略 → 换模式必须重启手机。
- 用错模式表现为 HIF_SDIO 失败(-8)，很容易误判成驱动问题。

### 16. ROM patch 表：patchType 在 byte31
- 旧码把 byte28..31 当 u32 → 0x03000000/0x04000000 → 全判越界跳过，补丁表永远是空的。
- patch_mcu 与 ram_wifi 头部都自称 type 3，必须把 patch_mcu 移出 /lib/firmware，否则抢占。
- 正确注册范围 type 0(BT)/3(WiFi)/4(MCU)；只注册 2 个会让内核一直等 type 4 的 srh_rom_patch。

### 17. WMT 上电会把内核卡进不可中断睡眠
- 现象：COM6 还在但完全没回显、Ctrl-C 无效，只能长按电源。
- 对策：跑之前先 ( sleep 45; dmesg > /root/wmt_dmesg.txt ) &，并用 timeout 40 包住工具 —— 日志必须先落盘。

### 18. DEVAPC/ATF 在更底层拦死 connsys
- 现象：write 1 到 /dev/wmtWifi 直接 EIO，最高日志级别下内核一条消息都没有。
- 根因：DEVAPC/ATF 拒绝 connsys MCU 访问 0x11c08064，内核只有 PERM_GET 没有 PERM_SET；拆自毁 assert 会黑屏。
- 结论：当前条件下这条路不可行。

## 六、工具链 / 传输 / 刷机

### 19. LUN0 只有 64 MB，镜像会被静默截断
- 实例：13 MB 的 boot 镜像被截成 8,912,896 字节，刷进去当然起不来。
- 规矩：每次 cp 后 ls -l 校验字节数；Windows 侧 Write-VolumeCache -DriveLetter E 刷新缓存再挂载。

### 20. adb push 到 /data/adb/service.d 会被拒（shell 用户）
- 做法：先 push 到 /data/local/tmp，再 su -c cp；chmod 偶发失败要重试。

### 21. 设备侧脚本的两个本机坑
- 感叹号在设备 bash 里触发历史展开 → 用 test -e 代替方括号取反写法。
- 从 PowerShell 传命令时 ${VAR} 会被提前吃掉 → 多行脚本一律写成文件再执行。

### 22. mtkclient 与 GUI 工具不能同时跑
- 会抢 USB 端口，AuthBypass 直接失败。mtkclient 依赖 UsbDk，必须重启电脑才完全生效。

### 23. SP Flash 的可用组合只有一种
- Scatter 必须用保留 preloader 段的 MT6873_scatter_v5fix.txt；rescue_v24（删了 preloader 段）报 STATUS_PRELOADER_INVALID (0xC0030004)。
- 流程：AuthBypass 点 Disable Auth → 等 success → 立刻（别拔线）SP Flash → Deselect All → 只勾 misc → Download Only。
- 任何简化这套组合的尝试都会把它搞坏。

### 24. mtkclient 写 EMI 被拒（0xc0070005）= 缺 preloader
- 必须显式 --preloader（从官方线刷包提取 preloader_*.bin），否则没有 DRAM 配置。

## 七、方法学教训（比技术坑更值钱）

1. 一次只改一个变量：内核补丁和 gadget 改动塞进同一镜像，出问题就分不清谁坏的。
2. 先做对照实验：安卓能做到 vs 我们做不到 → 先排除环境/驱动因素（RNDIS 那个对照早点做能省一轮）。
3. 日志必须落盘：设备会卡死、串口会断，dmesg 写文件比现场盯着看可靠。
4. 判据看状态不看动作成功：UDC state == configured 才算 gadget 成了，bind 成功不算。
5. 时间盒：WiFi 定两次会话，不过就挂起写文档，避免无限投入。
6. 刷机脚本先校验再动手：镜像不存在/大小不对就退出，绝不能照样写 misc 然后重启。
7. 工具要带版本戳：默认 hif 值过期的旧二进制会误导整轮排查。

## 附：已验证可用（别重复验证）

- Arch Linux ARM 真机可跑；USB CDC-ACM 串口零丢字；fbcon 出字；DRM card0 可用。
- 引导布局：boot=原厂安卓、recovery=Linux 镜像、misc=BCB 开关；cust(868M ext4) → chroot → /p2-stage2.sh 当 PID1。
- systemd 261.2 能在 4.14 上起；systemd 241（Debian 10 打包）备用。
- 主线最小 DT（2GB 窗口 + uart0 + ramoops）能编过，但主线首测 panic + USB 不枚举 → 没有观察通道，门槛极高。
- 8250_mtk 只认 mediatek,mt6577-uart（厂商底座正好是这个）；dmas 缺失只 warn 并退回 PIO，不影响控制台。
