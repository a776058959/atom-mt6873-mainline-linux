> 本文对应英文原文：[docs/30-subsystems/display/STAGE-C2.md](../../../../30-subsystems/display/STAGE-C2.md)

# 显示阶段 C2a：OVL 与 RDMA provider 探测

## 范围

阶段 C2a 仅启用前三个内存到内存（memory-to-memory）显示 provider：

```text
/soc/ovl@14005000   OVL0
/soc/ovl@14006000   OVL0-2L
/soc/rdma@14007000  RDMA0
```

已通过测试的 MIPI TX、DSI host、面板（panel）和显示互斥锁 provider 仍保持启用。Color、CCORR、AAL、gamma、postmask、dither、OVL2-2L 和 RDMA4 仍保持禁用。

目标 MMSYS compatible 尚未注册为 DRM component master。因此，启用这三个 component 驱动用于测试资源查找、电源域（power-domain）绑定、IOMMU consumer 绑定和 component 注册；绝不能启动 scanout（扫描输出）。

## 源码依据

MT6873 的主要源码来源是小米的 `android_kernel_xiaomi_mt6875`，commit `5339a9bd98f0a3b350855a0c23f12f6ba20eb266`。

厂商 4.14 显示源码确立了以下事实：

- OVL0 有四个物理层，OVL0-2L 有两个；
- OVL 的 layer/address 寄存器与上游（upstream）MediaTek OVL 数据所使用的 MT8173 风格布局一致；
- GMC 阈值字段为十位宽；
- `DATAPATH_CON.LAYER_SMI_ID_EN` 存在，并且由厂商启动流程启用；
- RDMA0 使用与上游 MT8183 RDMA 实现所体现的相同 IRQ/FIFO/address 寄存器偏移。

MT6873 5.15 DTS 还进一步确认：

```text
OVL0     0x14005000  GIC SPI 254  LARB0
OVL0-2L  0x14006000  GIC SPI 255  LARB1
RDMA0    0x14007000  GIC SPI 256  LARB0
GCE      SUBSYS_1400XXXX
```

源码还确认了这三个显示引擎所继承的 MT8192 资源引用所使用的 IOMMU 端口顺序。

## 复用边界

板级 DTS 使用显式的 MT6873 compatible，并带有范围狭窄的上游 fallback：

```text
mediatek,mt6873-disp-ovl
  -> mediatek,mt8192-disp-ovl

mediatek,mt6873-disp-ovl-2l
  -> mediatek,mt8192-disp-ovl-2l

mediatek,mt6873-disp-rdma
  -> mediatek,mt8183-disp-rdma
```

这些 fallback 提供了现有的上游驱动数据。由于经审查的层数、寄存器布局和 SMI-ID 行为均匹配，这足以完成编译和探测。这并不声称每一种混合模式、像素格式、FIFO 阈值或性能调优值都已在 MT6873 上经过硬件验证。

继承而来的 5120 字节 RDMA FIFO 大小是一个上游 MT8192 的数值。补丁（patch）0041 改用厂商确认的 35840 字节 MT6873 RDMA0 数值，之后的阶段 C2b 输出、翻页（page-flip）和长时间压力测试在硬件上验证了该路径。其他 MT6873 RDMA 实例在继承此值之前仍需各自的证据。

## 设备树 graph 桩

上游 OVL 和 RDMA 的 binding 要求 `port@0` 和 `port@1`。继承而来的 MT8192 节点不包含这些端口，因此阶段 C2a 为 OVL0 和 RDMA0 添加了空的 graph 端口。空端口不含 endpoint 或 `remote-endpoint`；它们并不描述一条实际可用的路由。OVL2-2L 仍保持禁用，因此其单独的 binding 不需要 graph 扩展。

## 预期硬件证据

一次成功的仅恢复模式（recovery-only）运行应显示：

- `14005000.ovl` 绑定到 `mediatek-disp-ovl`；
- `14006000.ovl` 绑定到 `mediatek-disp-ovl`；
- `14007000.rdma` 绑定到 `mediatek-disp-rdma`；
- OVL0/2L 时钟通过 `clk-mt6873-mm` 获取；
- RDMA0 时钟通过 `clk-mt6873-mm` 获取；
- 三个设备全部绑定到 MT6873 DISP 电源域；
- 至少有一个 IOMMU group 现在包含已启用的显示 consumer；
- 这三个节点均没有探测失败或 deferred-probe 列表条目。

RDMA 驱动在探测过程中清除其中断寄存器。它不会启动引擎，也不会产生 framebuffer、mode set 或 DMA 映射。

## 未涵盖内容

- DRM component-master 注册与 pipe 构建；
- OVL 合成、混合模式、像素格式或层配置；
- RDMA FIFO 大小、GMC 阈值、下溢（underflow）行为或 DMA 映射；
- DSI 数据包传输、面板（panel）prepare/display-on 或可见输出；
- SMI 流量、IOMMU 转换、TLB 失效或故障（fault）恢复；
- 运行时 suspend/resume。

## 验证关卡

C2a 补丁（patch）必须首先通过：

- 仓库的源码级拓扑检查器；
- OVL、OVL-2L、RDMA 和 DSI schema 的 `dt_binding_check`；
- atom DTB 的针对性 `dtbs_check`；
- `git diff --check`；
- 无警告的 `Image.gz` 和 DTB 构建。

硬件测试是一个独立的仅恢复模式阶段，需要重新构建的 initramfs、分区哈希校验和明确的烧录授权。

## 公开 CI 结果

最终分支上的 `DT Check` run `45990749452` 已成功完成。与之等价的首次 run `45986324981` 是在一次仅涉及空白字符的补丁文件清理之前进行的：

- 全部 36 个补丁（patch）都成功应用到干净的 Linux `v6.18.59` 源码树；
- 源码级拓扑检查器通过；
- OVL、OVL-2L、RDMA 和 DSI schema 通过了 `dt_binding_check`；
- 目标 DTB 通过了针对性 `dtbs_check`；
- 两份日志均不含警告、错误或 schema 消息；
- DTB 保留了 `__symbols__`。

`Build Mainline` run `45986850835` 已成功完成：

- `Image.gz` 与目标 DTB 已链接并打包；
- `build-mainline.log` 不含编译器警告或错误；
- 生成的 DTB 有 343 个节点，比阶段 C1 多六个，因为 OVL0 和 RDMA0 各自新增了一个空 graph 容器和两个端口节点；
- 静态镜像校验器确认了全部七个已启用的显示/内存 provider 节点、它们的 MT6873 时钟 ID、DIS 域 17、经审查的 IOMMU 端口 ID 以及已禁用的下游 consumer。


生成的构建产物：

```text
Image.gz size    15310559
Image.gz sha256  af8356e0209b3b367d4e19cce5a5bacbe0c11a29f6039d0a9e7d0e5270a00389

DTB size         59946
DTB sha256       81c7fe8024106e657f51bf338869d439f979f97790003744bb98b91568187b25
```

本地仅恢复模式 V61 镜像、诊断 ramdisk 和完整的静态校验都是由这些确切的产物组装而成，之后用于下述硬件测试：

```text
ramdisk sha256  9ca038f2b40769ab0e8de062dbc8557e6c5745f0193190176247de46fb289af6
image sha256    f7a2763726a30003499c2ceb713f8192a1ac8a012e89ee51483b358f04534a2f
image size      16050176
```

这证明了彼时的编译、补丁（patch）应用、DTB 组装、schema 一致性和镜像结构。

## 硬件结果

仅恢复模式 V61 镜像运行了一次，并在其受控 panic 之后正常返回 Android。分析器通过了每一项必需检查和禁止项检查。

直接观察到的结果：

- 三组 MT6873 compatible 对全部进入了设备树；
- `14005000.ovl` 和 `14006000.ovl` 绑定了 `mediatek-disp-ovl`；
- `14007000.rdma` 绑定了 `mediatek-disp-rdma`；
- OVL0 和 RDMA0 链接到 LARB0，而 OVL0-2L 链接到 LARB1；
- 三个 consumer 全部加入了类型为 `DMA` 的 IOMMU group 0；
- IRQ 311、312 和 313 已注册，触发次数为零；
- DISP 电源域处于开启状态，而空闲的 provider 仍处于 suspend 状态，时钟使能计数为零；
- `/sys/class/drm/card0` 和 `/dev/dri/card0` 依然不存在；
- 未捕获到任何 OVL/RDMA 探测失败或 deferred-probe 条目。

诊断程序的子串搜索把 `mm_disp_ovl0_2l` 时钟行标记成了 `mm_disp_ovl0`。OVL0 探测成功仍证明其时钟查找返回了有效的句柄，但报告中并不包含单独原始的 OVL0 时钟行。这一措辞上的局限并不意味着探测出错。

控制台记录中还包含预期的由用户空间触发的 panic。观察到一条 panic 之后的 `pstore: backend (ramoops) writing error (-28)`，但控制台记录仍包含完整的探测快照和 panic 路径。

证据：

```text
console-ramoops-2 sha256
48eaff89c100b886395c19d492afc45959aa2e09cd4032518c5713d842fc3c5c

analysis sha256
0a0050b53551c5d32ed4aa9d8731ff67e327486c4985fa22c34a753395dbe918
```

该硬件结果证明了 provider 探测、LARB/IOMMU consumer 绑定以及无 DRM card 的安全边界。它并未证明 DMA 映射、TLB 失效、引擎流量、DRM component 绑定、mode set 或可见的显示输出。
