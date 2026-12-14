> 本文对应英文原文：[docs/20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md](../../../../docs/20-pitfalls/DVFS-26MHZ-SECURE-WORLD.md)

# 这颗 SoC 上 CPU 为什么一直停在 26 MHz

**一句话：** MT6873/MT6875 的 CPU 核心时钟归安全世界所有。AP 侧可以激活 DVFSRC 模块、
可以投递请求，但 AP 的地址空间里**没有任何东西去执行它**。在真机上试过八条 AP 侧路径，全部失败。
本文把每一条都记下来，免得后来人重走。

## 测量陷阱

`BogoMIPS` 在这块板子上读数是 **26.00** —— 而原厂 Android 跑在 2600 MHz 时**也是 26.00**。
它是启动时基于 13 MHz 参考钟算的一次性数值，不是频率测量。

唯一可用的指标是单位时间内做完的活：

| | 30 万次整数循环 |
|---|---|
| 原厂 Android（2600 MHz）| **1311–1318 ms** |
| 本板主线 Linux | **3075–4620 ms** |

所以差距是真实的，约 2.3–3.5 倍，但必须用吞吐量衡量。

## 八次尝试

| # | 办法 | 结果 |
|---|---|---|
| 1 | `cpufreq-dt` / `clk_set_rate` | probe 阶段 `register_driver` 卡死 |
| 2 | 静态写 `CKDIV1` mux | 寄存器回读正确，吞吐量不变 |
| 3 | 直写 `ARMPLL_CON1` DDS | 回读正确（499750 / 650000 / 755500），吞吐量不变 |
| 4 | FHCTL「FH hopping」六步 | **硬件成功** —— MON 收敛、`ret=0`、PLL 真的从 1075 走到 200 MHz —— 吞吐量仍然不变 |
| 5 | DVFSRC `SW_REQ3`（VCORE_OPP 路径）| `TARGET_LEVEL` 回来的请求电平是**位反转**的，随后超时 |
| 6 | DVFSRC force 路径（`TARGET_FORCE`）| arm 生效（`BASIC_CONTROL` bit15 置位，读到 `0x6698854b`），但 `CURRENT_LEVEL` 始终停在 `0x00000001` |
| 7 | 把 `mediatek,scp` shim 标成 `okay` 让 LK 加载 SCP | 行为与第 6 条**逐字节相同** |
| 8 | 主线 `mtk-dvfsrc.c` 驱动 | probe 调用 `arm_smccc_smc(MTK_SIP_DVFSRC_INIT/START)`；本板 ATF 回 **-2**，probe 以 `-EINVAL` 失败 |

## 寄存器实际说了什么

DVFSRC 基址 `0x10012000`：

```
BASIC_CONTROL    0x000     SW_REQ1..8     0x004..0x020
SW_REQ3          0x00c     VCORE_REQUEST  0x06c
CURRENT_FORCE    0xd6c     TARGET_FORCE   0xd70
CURRENT_LEVEL    0xd44     TARGET_LEVEL   0xd48
```

- `CURRENT_LEVEL` 是 **21 位位图**；最低置位就是档位（`__builtin_ffs(x) - 1`）。
  原厂 Android 满频时读 `0x00080000`，即第 18 档。
- `SW_REQ3` 承载的是 **VCORE 电压档**（`bit[6:4]`），厂商驱动把索引取反：
  `level = VCORE_OPP_NUM - data - 1`。它只有四个电压档，表达不了 21 档的 DVFS 请求。
- 只有 force 路径是自洽的：置 `BASIC_CONTROL` bit15，然后往 `TARGET_FORCE` 写 `1 << level`。
- 模块出复位时 `BASIC_CONTROL = 0x08`。厂商驱动先写一张 **91 条寄存器初始化表**，
  之后才写最终值 `0x6698054b`。没有这张表，模块永远不报当前电平。
  写完表之后 `CURRENT_LEVEL` 确实开始报 `level=0` —— 这正是让人忍不住继续往下试的原因。

## 真正卡住的地方

厂商驱动做了两件 AP 侧无法靠写寄存器复现的事：

```c
mtk_spmfw_init(1, 0);                                   /* 拉起 SPM 固件   */
qos_ipi_to_sspm_command(QOS_IPI_DVFSRC_ENABLE);          /* 告诉 SSPM 我们已启用 */
```

两者都要求安全世界里有一个活的 SPM/SSPM 固件消费者。主线内核没有 MT6873 的 SPM 固件加载器
（没有 `CONFIG_MTK_SCP`，这颗 SoC 也没有 remoteproc 实例）。本板走 recovery 启动时
永远起不来那个消费者，所以 DVFSRC 邮箱写了没人读。

这同时解释了第 4 条：PLL 本身够得到、也能改，但**决定 CPU 核心用哪个 PLL 的那个 mux 由安全世界切换**，
所以动 PLL 不会动核心。

## 实际后果

- `CONFIG_MTK_DVFSRC` 开不起来：SMC 门槛在 probe 就失败。
- 不要加 `mt_cpufreq` 节点。本板上它让引导程序自己去驱动 CPU 供电轨，
  结果面板起不来（IOMMU fault 风暴，随后 `sending dcs data 11 failed: -62`）。
- 把 26 MHz 当成架构属性，而不是一个要去追的回归。

如果还有人想继续，唯一没试过的方向是**改引导程序本身**，让 recovery 路径执行厂商的 DVFS 拉起序列
—— 也就是说，进安全世界的启动链里干活，还要重新签名。那是另一个项目，不是主线移植。
