# MT6875T GPU OPP / regulator 设计笔记

日期：2026-11-30  
状态：GPU OPP/DVFS 已完成实机验证；显示链路见 PROJECT-STATUS

## 当前事实

- 主线 GPU 节点已有 OPP 表（V97/V99），V101–V115 已完成 8 档频率/电压、
  自动 governor、VSRAM/MFG 电源域和持续 902 MHz 的实机验证。
- V110 修复 `mfg_ref_sel` 父级；V115 在 902 MHz/718750 uV 持续 60 秒稳定，
  job IRQ 271768，无 timeout/fault/reset。
- V96 已完成 EGL/GLES 3.1 Mali-G57 MC5；V124 Weston 通过 KMSRO 使用
  Panfrost；V127 shm 和 V129 dmabuf 均已在物理 panel 上目视确认。
- 原厂 `gpufreq_v1` 源数据把 GPU OPP 分成 `segment_table_1` 和
  `segment_table_2`。MT6875T 的 `segment_id=3`，从 OPP index 4 开始；
  index 0..3 是更高频段，不属于 MT6875T 的可选范围。
- 2026-11-30 对当前 Android 的只读 `/proc/gpufreq` 检查得到：
  `segment_id=3`、`segment_table=1`，当前 `Freq=0 (358000)`，
  `Vgpu=0`、`Vsram_gpu=0`。`gpufreq_opp_dump` 暴露的 MT6875T 实际表为
  35 项，`902 MHz/718.75 mV` 到 `358 MHz/562.5 mV`，VSRAM 全部
  750.0 mV。这个实际表与源码 `g_opp_table_segment_1` 的某些电压值不同，
  说明还有 PTPOD/平台修正，不能只抄源码常量。

## 原厂 OPP 数据

MT6875T 可用范围：

```text
index 4    902 MHz   775.0 mV
index 8    855 MHz   750.0 mV
index 22   688 MHz   662.5 mV
index 38   358 MHz   562.5 mV
```

两套表的低电压部分不同，例如 358 MHz：

```text
segment_table_1: 562.5 mV
segment_table_2: 587.5 mV
```

原厂 VSRAM 规则是较低的 OPP 固定 750.0 mV，高 OPP 跟随 VGPU（差值规则在
`mtk_gpufreq_internal_plat.h`）；这和当前主线只观察到一个固定
750000 uV 的 VSRAM 状态不矛盾，但不能把该状态当成完整 DVFS 规则。

## 为什么不能直接加表

1. 原厂由 `segment_table` efuse 选择两套表之一；当前主线和 Android
   `/proc` 都未取得该值。直接选表会猜硬件。
2. 原厂 OPP 的最高 MT6875T 频率是 902 MHz；主线 V99/V110 已把 8 档
   频率接入 devfreq 并修复 `mfg_ref_sel` 父级，V115 已实机验证 902 MHz。
   仍需保留 MFGPLL post-divider/DDS 与 OPP 时钟的逐档对应记录，避免后续
   改动破坏已验证的变频路径。
3. VGPU 由 MT6315 VBUCK1 控制，VSRAM 由 MT6359 `vsram_others` 控制；
   需要明确两个 regulator 的 enable/voltage 顺序、settle 时间和
   `voltage-vsram` 约束，不能用普通单一 `mali-supply` 替代。
4. V101–V115 已验证 358/562.5 mV 到 902/718.75 mV 的逐档电压、自动
   升降频和 60 秒满载稳定性。仍未实现的是原厂 VSRAM 随 VGPU 变化的
   完整 coupling 规则、供电时序和 suspend/resume 恢复。

## 下一步

- 已确认原厂实际 OPP 表和主线 8 档表；继续核对 `gpufreq_opp_dump`
  与源码表的 PTPOD/修正来源，避免把调试后的表直接写成 DT 常量。
- 下一阶段不再重复基础变频验证，转入 IOMMU/DMA 压力、regulator
  coupling/供电时序、suspend/resume 和独立 panel 初始化。

## 已提交并验证的 OPP 检查点

公开 DTS 先加入单点 OPP bridge（V97），随后扩展为 V99 的 8 档表：

```text
atom_gpu_opp_table: opp-table-gpu
opp-hz = <358000000 ... 902000000>
opp-microvolt = <562500 ... 718750>
&gpu operating-points-v2 = <&atom_gpu_opp_table>
```

V97/V99 已完成公开提交、完整 Kbuild、DT Check 和 recovery-only 实机
验证；V101–V115 又完成了 8 档电压逐项匹配、自动 governor 升降频、
VSRAM/MFG 电源域循环和持续 902 MHz 满载验证。

## 证据边界

V96 的 GLES/job IRQ 结果只证明 Panfrost 用户态渲染；OPP/DVFS 由
V101–V115 证明，物理 panel 像素输出由 V127/V129 证明。原厂 OPP 表是
硬件数据来源，不能替代本机实测；suspend/resume 和 IOMMU/DMA 压力仍未
验证。

## V101–V110 实测结果（2026-12-01 更新）

- V101：MT6875T 的 8 档 OPP 电压逐项匹配
  358/562500、440/587500、523/600000、605/612500、688/625000、
  772/668750、855/700000、902/718750（Hz/uV）；16 次手动升降频全部
  成功，VSRAM 固定 750 mV。
- V102/V103：4/8 个默认 250×250 EGL 客户端不足以让
  `simple_ondemand` 升频。
- V104：4 个全屏、关闭 vsync 的客户端可让自动 governor 升到
  902 MHz/718750 uV，但约 1.4 秒后出现 Panfrost timeout、
  `DATA_INVALID_FAULT` 和 GPU reset。
- V105：启动后固定 902 MHz/718750 uV，4 个全屏客户端持续 15 秒稳定，
  job IRQ 到 70117，无 fault/timeout/reset；随后恢复 358 MHz/562500 uV
  成功。由此确认 902 档本身稳定，问题在运行时 MFGPLL 变频时序。
- V106：加入 `mtk_mux_nb` parking（0062）后仍挂死；自动 governor 没有
  升到 902；手动 OPP 路径 16 次成功，但 Weston 启动后 AP watchdog
  reset。关键证据是 `mfg_ref_sel` 实际读到 218400000 或 604999878 Hz，
  不是 26 MHz，说明 parking 父级仍是高时钟。
- V107：DTS 在 topckgen 自身节点写 `assigned-clocks` 固定
  `mfg_ref_sel`。构建和 DT Check 通过，但实机仍挂死；内核
  `clk-conf.c` 对“assigned-clocks 的 provider 就是当前节点”的情况直接
  跳过，因此设置从未执行。
- V108：把同样属性移到 `mfgcfg` 消费者节点。实机仍挂死，
  `mfg_ref_sel` 频率未变，说明这条 DTS 路径也不足以固定父级。
- V109：在 `clk-mt6873.c` 的 topckgen probe 内直接
  `clk_set_parent(mfg_ref_sel, clk26m)`。实机新增 `clk_dbg` 显示
  `mfg_ref_sel parent=univpll_d6 rate=357999878`：clk framework 为满足
  358 MHz 的 rate 请求，又把它自动 reparent 到 `univpll_d6`。系统仍在
  Weston 启动后挂死。
- V110：新增 0064 补丁，把 `mfg_ref_parents[]` 限制为仅 `clk26m`，
  使 clk framework 没有 `univpll_d6`/`mainpll_d5_d2` 可选，GPU 频率
  请求只能走 `mfgpll_ck`，而 parking 父级固定为 26 MHz。Build Mainline
  `46455252383` 和 DT Check `46455259853` 成功。实机验证通过：
  `clk_dbg=mfg_ref_sel parent=clk26m rate=26000000`；自动
  `simple_ondemand` 完成 16 次 transition，包括 358→902 和 902→358；
  902 MHz 时 VGPU 为 718750 uV，4 个全屏客户端全部存活，job IRQ 85112，
  无 Panfrost timeout、`DATA_INVALID_FAULT`、GPU reset 或 AP watchdog。
- V111：复用 V110 的 Image.gz 和 DTB，仅替换 initramfs，做 3 轮
  “4 个全屏客户端满载 12 秒 → 空闲 6 秒”循环。两次 recovery 尝试都
  没有取得受控日志；expdb 有 watchdog 异常复位（`wdt_status 0x5/0x6`）
  记录，但用户补充可能并未成功进入 recovery，因此失败原因未定，不能
  单独归因于立即 `kill -9` 或轮次切换。
- V112：改为 2 轮，SIGTERM 后等待 5 秒再强杀，并移除大量 Weston/客户端
  日志。实机成功：两轮都升到 902 MHz/718750 uV，空闲后回到
  358 MHz/562500 uV；round 1 job IRQ 53420，round 2 106843，最终 107092，
  无 timeout、fault 或 reset，受控 panic 正常。
- V113：复用 V112 内核/DTB 和温和循环，在每轮负载与空闲时增加精简的
  VGPU/VSRAM/MFG0..6 快照。实机成功：两轮负载均为 902 MHz/718750 uV、
  VSRAM enabled 750000 uV、MFG0..6 on；空闲后均为 358 MHz/562500 uV、
  VSRAM disabled、MFG0..6 off；job IRQ 113893，无 fault。
- V114：复用 V113 内核/DTB 和电源快照，做 3 轮温和循环，直接对照
  V111 的 3 轮场景。实机三轮全部成功：每轮 902/718750、VSRAM enabled
  750000、MFG0..6 on；空闲后 358/562500、VSRAM disabled、MFG0..6 off；
  job IRQ 165273，无 fault。
- V115：复用同一内核/DTB，做单轮 60 秒持续 902 MHz 满载，检查长时间
  高频稳定性。实机 20 次采样全部为 902/718750，4 个客户端存活；
  job IRQ 271768，VSRAM enabled 750000、MFG0..6 on；空闲后回到
  358/562500、VSRAM disabled、MFG0..6 off，无 fault。
- V116–V120 的 Weston DRM/seatd/llvmpipe 过程属于显示阶段的历史诊断，
  详细日志在 `dumps/` 和完整历史快照中。当前有效结论是 V124 已通过
  Mesa KMSRO 让 Weston 使用 Panfrost；旧结论“card1 没有 render node”
  不再作为当前限制。
- V121–V129 已完成 Mesa KMSRO 诊断和客户端路径验证：V124 Weston
  报告 Mali-G57 MC5 (Panfrost)；V127 四个 shm 客户端和 V129 四个
  dmabuf 客户端均存活并有物理 panel 目视输出。V128 的 dmabuf 失败
  已确认是客户端继承 `MESA_LOADER_DRIVER_OVERRIDE=mediatek`，V129
  单独覆盖为 `panfrost` 后通过，job IRQ 0→8543，无 GBM/DUMB 错误、
  无 GPU/IOMMU fault。详细逐版记录见 `dumps/` 和
  `PROJECT-STATUS-2026-12-01-full.md`。

当前修复链：

```text
0062  mfg_pll_sel rate-change notifier：PLL 变频前 park 到 mfg_ref_sel
0063  binding 允许 topckgen/mfgcfg 的 assigned-clocks 和 clocks
0064  mfg_ref_sel 可选父级限制为 clk26m
DTS   topckgen clocks = <&clk26m>；mfgcfg 上保留 assigned-parent 作为
      第二道设置；驱动 probe 内再显式 clk_set_parent
```

证据目录：

```text
V101  dumps/gpu-opp-v101-20261130/
V104  dumps/gpu-dvfs-v104-20261130/
V105  dumps/gpu-fixed902-v105-20261130/20261130-205314/
V106  dumps/gpu-mux-park-v106-20261130/20261130-214115/
V107  dumps/gpu-ref26m-v107-20261130/20261130-225407/
V108  dumps/gpu-mfgcfg-v108-20261130/20261130-231014/
V109  dumps/gpu-driver-parent-v109-20261130/20261130-234858/
V110  dumps/gpu-ref-parents-v110-20261201/
V115  dumps/gpu-sustained-v115-20261201/
```

V110 已满足以下条件：

- `clk_dbg=mfg_ref_sel parent=clk26m`，rate 约 26 MHz；
- 自动 `simple_ondemand` 能升到 902 MHz，VGPU 为 718750 uV；
- 无 Panfrost timeout、`DATA_INVALID_FAULT`、GPU reset 或 AP watchdog；
- job IRQ 持续增长并完成渲染探针。

V112 已满足：

- 2 轮负载都自动升到 902 MHz/718750 uV；
- 每轮空闲后都回到 358 MHz/562500 uV；
- 期间无 timeout、fault、reset 或 watchdog。

V113 已满足：

- 负载时 VSRAM 为 750000 uV 且 MFG0..6 为 on；
- 空闲时 VSRAM 回到 disabled、MFG0..6 为 off；
- 两轮都无 timeout、fault、reset 或 watchdog。

V114 已满足：

- 3 轮都能完成升频、满载、降频和电源域循环；
- 每轮无 timeout、fault、reset 或 watchdog。

V115 已满足：

- 60 秒持续满载期间保持 902 MHz/718750 uV；
- 结束时仍能回到 358 MHz/562500 uV；
- 无 timeout、fault、reset 或 watchdog。

当前 GPU OPP/DVFS、mfg_ref_sel 26 MHz parking、多轮升降温循环和
持续 902 MHz 满载均已实机验证。Weston/Panfrost/dmabuf 到实际 panel
的路径也已在 V127/V129 打通。下一阶段是 IOMMU/DMA 完整性，之后是
suspend/resume 和独立 panel 初始化。
