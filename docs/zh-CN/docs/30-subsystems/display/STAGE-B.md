> 本文对应英文原文：[docs/30-subsystems/display/STAGE-B.md](../../../../30-subsystems/display/STAGE-B.md)

# 显示阶段 B：面板探测

## 变更

相对于已验证的阶段 A 拓扑，本分支只额外启用了一个设备树节点：

```text
/soc/dsi@14010000/panel@0    disabled -> okay
```

`mipi_tx0` 和 DSI 主机保持启用。video/DRM 消费者保持禁用。

## 预期探测证据

- `panel-samsung-s6e8fc01` 绑定到 MIPI-DSI 面板设备。
- 面板获取其 `power-supply`，其指向 MT6359 VIBR LDO。
- GPIO 29 (`enable`) 和 GPIO 42 (`reset`) 被获取。
- 面板驱动设置四条 DSI 通道、RGB888 和 1,098,000,000 Hz HS 速率。
- `mipi_dsi_attach()` 到达联发科 DSI 主机并返回成功。

一个已绑定的 MIPI-DSI 面板驱动有望证明稳压器/GPIO 获取和 attach 返回成功，因为否则驱动无法完成探测。

## 不在预期内

仅仅通过探测并不会调用面板的 `prepare`/display-on 序列。本阶段不证明：

- PLL 锁定；
- DSI 时钟/数据通道输出；
- 面板初始化命令；
- 首帧；
- 背光或交互式显示。

这些属于后续的全 DRM 和面板供电测试。

## 验证关卡

在组装任何恢复镜像之前，`DT Check` 工作流必须在本分支上通过。二进制供应商 dtbo 固定样本刻意不存在于该公开仓库中；源码级占位符和符号检查仍会运行。

## 公开 CI 结果

`DT Check` 运行 `45933305710` 成功完成：

- 所有补丁已应用到 Linux `v6.18.59`；
- 源码级拓扑检查通过；
- `dt_binding_check` 通过；
- 单 DTB 的 `dtbs_check` 通过，无警告/错误/schema 消息；
- 生成的 DTB 保留了 `__symbols__`；
- 产物上传成功。

生成的 DTB：

```text
size      59750
sha256    f0882fc50772625adfb21fd148a00b753f528a26f6bdf6d9790a304f96a73900
```

与经过硬件测试的阶段 A DTB 相比，节点数仍为 337，没有增加或删除节点，`/soc/dsi@14010000/panel@0` 是唯一变更的节点。其非状态属性完全相同；只有状态从 `disabled` 变更为 `okay`。

仅恢复镜像的准备关卡也通过了全部 43 项本地汇编器检查。随后该镜像在设备上启动。

## 硬件结果

阶段 B 通过了面板探测和 DSI-attach 关卡：

- `14010000.dsi.0` 绑定了 `panel-samsung-s6e8fc01`；
- 面板持有 VIBR 稳压器消费者但未启用它（`use=0 open=1`，3.0 V）；
- GPIO29 `enable` 和 GPIO42 `reset` 被获取并保持低电平；
- 成功的探测证明 `mipi_dsi_attach()` 返回了零；
- PHY/DSI IRQ/时钟/电源域保持正常；
- MIPI PLL 保持关闭，符合面板上电前的预期；
- 未出现面板探测失败或延迟探测条目。

内核在 DSI 主机和面板之间发出了三对 fw_devlink `Fixed dependency cycle(s)` 消息。这些是信息级别的循环修复，不是探测失败，但在阶段 C 之前应审查图/链路拓扑。

原始恢复系统已还原，受保护分区保持不变。这并不证明面板初始化、PLL 锁定、DSI 传输、首帧、背光或交互式显示。
