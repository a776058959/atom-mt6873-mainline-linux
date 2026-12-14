# IOMMU / DMA 完整性诊断计划

日期：2026-12-01  
状态：V130/V131/V132/V138 已完成 GPU/显示 + UFS + USB gadget + USB Host；下一步 M4U / 错误恢复 / suspend-resume  
前置成果：V129 已实机打通 Panfrost -> DMA-BUF -> Weston -> MediaTek
KMSRO -> DSI-1，4 个 dmabuf 客户端存活，job IRQ 0→8543，无 GPU/IOMMU
fault。

## 目标

不再用“probe 成功”代替 DMA 正确性。需要分别确认：

- 每个设备的 IOMMU domain、IOVA 和 DMA 映射符合真实拓扑；
- TLB 失效和 buffer 生命周期正确；
- GPU、显示、UFS、USB 的 buffer 分配/释放没有泄漏或悬空映射；
- 正常压力下无 IOMMU fault，异常路径有可恢复行为；
- `CONFIG_DMA_API_DEBUG` 不报告 DMA API 误用。

## 已知拓扑与证据

- MediaTek DRM：OVL0/OVL0-2L/RDMA 进入共享 IOMMU group 0；
  `1401d000.m4u` 绑定 `14003000.larb` 和 `14004000.larb`。
- GPU：Panfrost 使用自己的 GPU MMU（`panfrost-mmu` IRQ），不经过
  MediaTek M4U。
- UFS/USB：当前正式 DTS 没有给 UFS 或 USB 节点声明 `iommus` 消费者；
  这不等于它们没有 DMA，只表示当前 DT 未把它们接入 M4U 翻译。
- V129 dmabuf 路径无 IOMMU fault；V13 xHCI root hub；V36 CDC ACM
  双向；V4/V5 UFS 只读；V68 有 M4U 寄存器快照。

## 验收矩阵

| 子系统 | 要验证的内容 | 当前状态 |
|---|---|---|
| Panfrost | GPU buffer mapping、job、MMU fault | V129 job 正常；MMU 压力和 fault 恢复未验证 |
| MediaTek DRM | framebuffer DMA、OVL/RDMA 实际读取 | V127/V129 已间接验证 pixel output；显式 DMA debug 未做 |
| GPU -> KMS | DMA-BUF 导入、共享映射、同步 | V129 已验证基本路径；多 buffer/fence 未验证 |
| UFS | 数据缓冲区 DMA、长时间读写一致性 | 4 KiB 只读已验证；多块/长时间/写入未验证 |
| USB Host | xHCI DMA、外设实际传输 | V138：xHCI host、SanDisk U 盘 high-speed、首 4 KiB 只读通过；USB3/热插拔未验证 |
| USB Gadget | MTU3 DMA、buffer 生命周期 | CDC ACM 已验证；压力和错误恢复未验证 |

## V130 诊断内核配置

V130 只用于诊断，不能把调试选项带进最终生产配置。建议新增独立的
`mainline/configs/atom-iommu-dma-debug.config`，由诊断构建合并：

```text
CONFIG_DMA_API_DEBUG=y
CONFIG_IOMMU_DEBUGFS=y
```

依赖和影响：

- `CONFIG_DMA_API_DEBUG` 会 select `NEED_DMA_MAP_STATE`，有明显性能开销，
  只用于诊断。
- v6.18.59 已不再单独暴露 `CONFIG_DMA_API_DEBUG_SG`；不要把它写进诊断
  config（第一次 V130 构建即因该断言失败）。
- `CONFIG_IOMMU_DEBUGFS` 依赖 `CONFIG_DEBUG_FS`；只暴露 IOMMU 内部状态，
  不改变翻译策略。
- `/sys/kernel/debug/dma_buf/bufinfo` 取决于当前 dma-buf 代码和
  `DEBUG_FS`；V130 先按实际出现的 debugfs 文件采集，不额外假设
  `CONFIG_DMABUF_SYSFS_STATS`。
- 这些选项只改变诊断内核，不改变 V129 已验证的功能内核。

构建流程：

1. 在干净 v6.18.59 树上应用现有补丁。
2. 合并 `atom-ufs-drivers.config` 和诊断 config。
3. `olddefconfig` 后断言上述选项为 `y`。
4. 构建 `Image.gz` 和 atom DTB，跑 DT Check。
5. 用新的 Image/DTB 重新组装 V130 initramfs 和 recovery 镜像。

## initramfs 采集点

在客户端运行前、负载中、客户端退出后分别采集：

- `/sys/kernel/debug/iommu`（存在时递归列出）；
- `/sys/kernel/debug/dma-api`（DMA_API_DEBUG 错误计数）；
- `/sys/kernel/debug/dma_buf/bufinfo`（存在时）；
- `/sys/kernel/debug/pm_genpd/pm_genpd_summary`；
- `/sys/kernel/debug/clk/clk_summary` 中的 GPU/MMSYS/SMI 相关时钟；
- `/proc/interrupts` 中的 `panfrost-gpu`、`panfrost-mmu`、
  `panfrost-job`、`mtk-iommu`、OVL/RDMA/DSI IRQ；
- `/sys/kernel/debug/dri/*/` 中可读的 framebuffer/gem 信息；
- `dmesg` 中的 `IOMMU`、`iommu`、`DMA-API`、`mtk-iommu`、`larb`、
  `panfrost` 关键字。

## 四阶段测试

1. **正常映射/解除**
   - 复用 V129 的 4 个 dmabuf 客户端；
   - 记录 buffer 分配、导出、导入、释放后的 `bufinfo` 和 DMA-API 计数；
   - 要求对象/字节回到基线，无 DMA-API 警告。

2. **多 buffer 并发**
   - 多格式/多 modifier、反复创建和销毁 dmabuf；
   - 检查 fence/隐式同步、buffer 泄漏和 IOMMU 映射残留；
   - 先做温和循环，不做无限压力。

3. **GPU + 显示同时运行**
   - dmabuf 客户端持续渲染，同时进行 KMS page flip；
   - 记录 Panfrost job IRQ、M4U/IOMMU fault 计数和电源域状态；
   - 观察是否有 timeout、reset 或 IOMMU fault。

4. **错误恢复**
   - 先做可控超时/内存压力；
   - 不故意破坏生产 IOVA 映射；
   - 如必须做 fault 注入，使用隔离环境并先备份 recovery。

## 禁止事项

- 不为制造 fault 而破坏正在使用的 IOVA 映射；
- 不把 `CONFIG_DMA_API_DEBUG` 带进最终生产配置；
- 不因为一次映射成功就认为 UFS/USB 的 DMA 生命周期已验证；
- 不把 `probe` 成功、root hub 创建或一次 dmabuf 显示当作 suspend/resume
  或错误恢复证据。

## 下一步

1. USB Host + U 盘只读 DMA 已完成（V138）；下一步补 USB3/热插拔、
   U 盘写入/文件系统（如需要）和错误恢复。
2. 如果 mtk-iommu 仍无 debugfs 条目，再考虑只读 M4U 寄存器/页表
   诊断；不修改正在使用的 IOVA。
3. 之后进入系统 suspend/resume 和独立 panel 初始化；先查清唤醒源和
   UFS/GPU runtime PM 依赖，再做全系统 suspend。

## V130 实测结果（2026-12-01）

- 2 轮、每轮 4 个 `weston-simple-dmabuf-egl`，共 8 个客户端全部存活。
- 902 MHz/718750 uV；job IRQ 9981 → 20244 → 20506。
- UFS before/after 共 32 次 4 KiB 读取，哈希完全一致。
- dma-buf 在 early/stopped 均为 0 objects、0 bytes。
- `CONFIG_DMA_API_DEBUG` 已启用，日志没有 `DMA-API:` 错误；
  显式计数文件存在但本次未读取数值。
- `/sys/kernel/debug/iommu` 顶层存在；mtk-iommu 未创建驱动级条目，
  因此不能从 debugfs 直接读页表/IOVA。
- 无 Panfrost fault/timeout/reset、M4U/IOMMU fault。

## V131 计数探针（2026-12-01，已通过）

- 复用 V130 Image.gz/DTB，只替换 initramfs。
- 单轮 4 个 dmabuf 客户端全部存活；902 MHz/718750 uV，job IRQ 8449，
  结束恢复 358 MHz/562500 uV。
- UFS before/after 32 次 4 KiB 读取，0 不一致。
- DMA-API `error_count=0`、`all_errors=0`、`disabled=N`；
  `num_errors=1` 是显示阈值，不是错误数。
- `nr_total_entries=65536`，`min_free_entries=65277`，结束
  `num_free_entries=65519`（17 个常驻映射）。
- `/sys/kernel/debug/iommu` 只有 `.`/`..`，无 mtk-iommu 驱动级条目。
- dma-buf 结束 0 objects/0 bytes；无 GPU/IOMMU fault。

## V132 USB gadget DMA（2026-12-01）

- 复用 V130 内核，最小 CDC ACM gadget（1d6b:0104）。
- Windows COM10 三组 `ATOM-V132-PING/ACK` 全部通过。
- 设备侧 `gadget_bind=ok`，UDC `configured / high-speed`，
  `cdc_ack_count=3`。
- DMA-API `error_count=0`、`all_errors=0`、`disabled=N`；
  dma-buf 0 objects；无 USB/GPU/IOMMU fault。
- 镜像 `c1be90fc...`，当前 recovery 全分区 `974f550b...`。

## V138 USB Host + U 盘 DMA（2026-12-01）

- xHCI probe 成功，bus1/2，IRQ 313。
- `usb-otg-vbus` enabled 5050000 uV，`num_users=1`。
- SanDisk Extreme Pro high-speed 枚举为 `/dev/sdd`，`removable=1`。
- 首 4 KiB 只读 SHA-256 `8dc1b4a7...`，DMA-API `error_count=0`。
- 修复链：删除 MT8192 assigned-clocks、GIC 4-cell interrupts、
  xHCI `vbus-supply` 接 `usb-otg-vbus`。

## 已执行构建

- Build Mainline run `46595339498`（success，分支
  `ci/iommu-dma-v130`）。
- 第一次 run `46594702297` 在 Configure kernel 失败：v6.18.59 不再
  单独暴露 `CONFIG_DMA_API_DEBUG_SG`；移除该断言后成功。
- V130 Image.gz `c9c14df7...`，initramfs `140a4657...`，
  recovery image `d2d00f55...`。
