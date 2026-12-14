> 本文对应英文原文：[docs/00-overview/history/PROJECT-STATUS-2026-11-26.md](../../../../00-overview/history/PROJECT-STATUS-2026-11-26.md)

# atom 主线项目状态

这是带日期 2026-11-26 的暂停检查点。稳定的高层主记录为：

```text
D:\820Linux\mainline\PROJECT-STATUS.md
```

2026-11-27 在 `https://github.com/a776058959/atom-mainline-linux` 创建了一个脱敏的公开仓库。公开 CI 已生成并校验 Stage B DTB，因此本带日期的文件属于历史背景，而非当前运行状态。

## 暂停状态

项目按用户要求暂停于 `2026-11-26 01:08 +08:00`，直至 GitHub Actions 配额恢复。2026-11-27 用户确认该私有仓库每月有 2,000 Actions 分钟限额，且当月配额已耗尽。

不要仅凭日历日期推断重置时刻。恢复前须重新检查 GitHub Billing/Usage；Actions 分钟数与产物存储是两套独立的限额。

暂停期间不要自动执行以下操作：

- 触发或重跑 GitHub Actions 工作流；
- 编译完整内核；
- 提交或推送 Stage B 分支；
- 生成需要未验证 Stage B DTB 的镜像；
- 刷写、重启或修改设备。

## 设备状态

最近一次观察到的已连接设备处于官方 Android：

```text
serial    <device-serial>
model     M2004J7AC
platform  mt6873
```

Stage A 恢复测试已完成，原始 recovery 已恢复并通过哈希校验：

```text
recovery  6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6
boot      c846d235aaf542516173637b400a0b3404095bae7653f5ab59c96e7c65c18868
misc      9c2c7c8e810d97d5fa4206b867cfc8c30118eb3f01c63ca76a2a593267a74aae
dtbo      02b659f09eb2744bcdd5a859238ff908b4cbaf1639259c9170f4c54159929a26
```

任何后续设备操作前须重新检查实时状态。

## Stage A 结果

Stage A 已在硬件上通过：

- `11e50000.dsi-phy` 绑定到 `mediatek-mipi-tx`；
- `14010000.dsi` 绑定到 `mtk-dsi`；
- DSI IRQ 注册为 Linux IRQ 308，GICv3 297；
- `mm_dsi0` 与 `mm_dsi_dsi0` 由 DSI 设备获取；
- DISP 电源域已开启并包含 `14010000.dsi`；
- 未出现 MIPI/DSI 探测失败或延迟探测条目；
- 面板保持禁用。

证据：

```text
D:\820Linux\dumps\display-host-probe-v58-20261126\20261126-003857\ANALYSIS.md
D:\820Linux\dumps\display-host-probe-v58-20261126\20261126-003857\console-ramoops-2
```

Stage A 测试镜像的 SHA-256 为：

```text
73a1b41db7256e6041dcacfe12e4ddabebbfdc34e2fb0281b1d115c7c8eeacf3
```

## Stage B 本地状态

源码工作树：

```text
D:\820Linux\worktrees\display-stage-b-panel
branch: display/stage-b-panel
base commit: 039a1a8
```

该工作树有意保留未提交改动：

```text
M mainline/mt6873-atom-usb.dts
M tools/check_mt6873_usb_dts.py
?? mainline/DISPLAY-STAGE-B-PREP-2026-11-26.md
```

实际的逻辑源码改动仅是把 S6E8FC01 面板子节点从 `disabled` 改为 `okay`，另加注释与检查脚本更新。PHY、DSI host、时钟、稳压器、GPIO 与电源域数据均未改动。

修改后的 DTS 通过本地证据检查脚本。一项反向测试确认：面板为 disabled 的 DTS 会被拒绝。

Stage B 准备详情：

```text
D:\820Linux\worktrees\display-stage-b-panel\mainline\DISPLAY-STAGE-B-PREP-2026-11-26.md
```

## 可复用输入

内核镜像：

```text
D:\820Linux\local-build\ci-45650750270\Image.gz
size      15310268
sha256    a44de1d9b4b336ef868a3119cc524d23005f43660a244e28317ac20f7ae6b4e8
```

Stage A 对照 DTB：

```text
D:\820Linux\local-build\dtscheck-45640847007-stage-a\mt6873-atom-usb.dtb
size      59754
sha256    63ea52efe3d513ae4de1968350104e5b7a75ddae30e01ddd57320c0511787d9e
```

Stage B initramfs：

```text
D:\820Linux\local-build\v6.18.59-20261126-display-panel-v59\diagnostic-initramfs-v59-panel.cpio.gz
size      674467
sha256    9eae9f013c6d84949d8568a06c95cc82052b6b4c54548ed12a4edc49e011f57a
```

Stage B 本地工具：

```text
D:\820Linux\local-build\v6.18.59-20261126-display-panel-v59\assemble_stage_b_v59.py
D:\820Linux\local-build\v6.18.59-20261126-display-panel-v59\analyze_stage_b_v59.py
D:\820Linux\local-build\v6.18.59-20261126-display-panel-v59\SHA256SUMS.txt
```

## 恢复清单

1. 重新阅读 `AGENTS.md`，并在不重置或清理用户改动的前提下重新检查所有工作树状态。
2. 依据 `SHA256SUMS.txt` 以及上文固定的内核/对照 DTB 哈希，校验本地资产哈希。
3. 复核 `display/stage-b-panel`，并且仅在用户批准后提交并推送。
4. 在该分支上以 `inject_stage=none` 运行 GitHub 工作流 `DT Inject (fast)`。这是聚焦的 DTB 构建/schema/overlay 任务；它不编译新的内核镜像。
5. 下载 Stage B DTB 与全部检查日志。确认日志中没有 warning/error/schema 消息，并保留预期的 `__symbols__`。
6. 用已校验的 DTB 及其 SHA-256 运行 `assemble_stage_b_v59.py`。汇编程序必须证明面板状态是相对固定的 Stage A DTB 的唯一差异。
7. 复核组装后镜像的哈希，并在仅写入 `recovery` 之前另行申请明确许可。
8. 硬件运行后，用现有的 pstore/expdb 收集器收集日志，运行 `analyze_stage_b_v59.py`，恢复原始 recovery，并验证 `boot`、`misc` 与 `dtbo` 保持不变。

## 尚未验证

- Stage B DTB 编译、binding/schema 检查与 vendor-dtbo overlay；
- S6E8FC01 面板驱动在硬件上的绑定；
- 运行时面板稳压器与 GPIO 29/42 的获取；
- `mipi_dsi_attach()` 在硬件上到达 MTK host；
- PLL 锁定、DSI 传输、面板初始化与屏幕输出；
- 完整的 DRM/OVL/RDMA/SMI/IOMMU 路径与挂起/恢复。
