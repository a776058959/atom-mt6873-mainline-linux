> 本文对应英文原文：[docs/30-subsystems/userspace/SYSTEMD-ROOTFS.md](../../../../30-subsystems/userspace/SYSTEMD-ROOTFS.md)

# 只读 Arch rootfs 的 systemd 探针

## 目标

在主线内核上验证 systemd 的多用户启动，同时不修改 `cust` 文件系统，也不把 PID 1 交给未经测试的 root 切换。

现有的 Arch Linux ARM rootfs 位于 `/dev/sdc58`（`cust`），格式为 ext4。其正常的 `/sbin/init` 链接不完整，而 `/usr/lib/systemd/systemd` 存在且可执行。

## V88 设计

V88 以如下方式挂载 `cust`：

```text
ext4, ro, noload
```

随后它创建一个易失的 overlay：

```text
lowerdir  /arch
upperdir  /overlay/upper
workdir   /overlay/work
merged    /newroot
```

upper 与 work 目录位于 tmpfs 上。因此 systemd 的所有写入都留在内存中。

该诊断还：

- 为 systemd 挂载 proc、sysfs、devtmpfs、tmpfs 与 cgroup2；
- 屏蔽 rootfs 的原始持久日志单元、p2-screen、网络、sshd 与串口 getty 单元；
- 增加一个标记单元，向 kmsg 写入 `multi_user_reached=yes` 并创建 `/run/atom-systemd-ready`；
- 通过 `unshare --pid --fork --mount-proc` 让 systemd 作为新 PID 命名空间的 PID 1 启动；
- 用 90 秒的内部超时与 150 秒的内核日志看门狗限制测试；
- 从不把宿主 initramfs 从其自身的 PID 1 上切换走。

内核配置现在显式启用了本探针所需的 overlayfs、cgroups、namespaces、devtmpfs、tmpfs、fanotify、autofs 与 seccomp 支持。

## 构建与镜像

Build Mainline run `46234673880` 在严格的编译器警告/错误检查下成功：

```text
Image.gz sha256    3aa98d51901ad2d4d4b18e9555a7d2234369bd30bd42ac44476c29b12a364466
DTB sha256         4c12019bf0bdb978655ecc4ccc160fcc8f39c5af462e25f368a32cd0d9264e06
initramfs sha256   ea20eaf2dd4550310cfba4414c4154926544787b85d28bcd7269bcc28c46cac2
V88 image sha256   d1b543ce4bd1e1d0b763bc2e606deffd7c938e0d980c665859eb4fc855a207c6
image size         22,554,624
```

initramfs 是在本地基于已固定的 Alpine 基础重新打包的，因为新的 `workflow_dispatch` 工作流只有在从仓库默认分支注册之后才能通过 API 触发。已评审的 `build-systemd-rootfs.yml` 保留在特性分支中，以备后续使用。

## 验证与烧写

V88 镜像通过了全部 79 项结构检查。它只被写入 `recovery`；候选前缀回读结果与镜像哈希一致。

```text
recovery before  e6e6da85beed00818983d6b606da4420378fdec7bd2bce9a11cffcf01d97e398
recovery after   620acc8317a37a5b869f236f1293f38f4d6a757ba04f9a8da32b7f1f5209f3c1
```

after 哈希等于本地计算的「备份加 V88 前缀」预期值。之后一次手动 recovery 启动确认了 `cust_mount_rc=0`，随后以 `overlayfs: failed to resolve '/overlay/upper': -2` 和 `overlay_mount_rc=255` 失败。受控 panic 执行，设备回到 Android。systemd 未启动。tmpfs 被挂载在 V88 已经创建了 `upper` 与 `work` 的目录之上。

## V89 后续

V89 在挂载 tmpfs 之后再创建 `upper` 与 `work`。它为子 PID 命名空间挂载 proc，提供一个不含宿主块设备的 tmpfs `/dev`，并在 overlay 中屏蔽 Arch 的 fstab。仅靠标记服务不能证明就绪：探针还会检查 systemd 报告 `multi-user.target` 处于 active。

initramfs 中只有 `/init` 发生变化。run `46234673880` 的内核与 DTB 被复用；shell 语法、归档完整性与全部 79 项镜像检查均通过。V89 只被写入 `recovery`，候选前缀回读结果与镜像 SHA-256 一致。烧写没有重启手机。

之后一次手动 recovery 启动确认了 `cust_mount_rc=0` 与 `overlay_mount_rc=0`。Systemd 257 在子命名空间中作为 PID 1 运行并到达 `basic.target`。诊断标记服务在 `EXEC` 阶段失败，报 `/bin/sh: No such file or directory`（`203/EXEC`）；其背后的路径、符号链接或解释器故障未能定位。75 秒的就绪等待在既无标记、也无 `multi-user.target` 状态变更日志的情况下到期。探针把目标状态查询建立在标记文件之上，因此这不是对目标状态的独立检查。`console-getty.service` 也触达了重启上限。随后探针强制其预期的 panic，设备回到 Android。

随后一次只读 rootfs 审计确认 `/bin/sh`、`systemctl`、`mount` 以及若干 systemd 辅助程序缺失。因此观察到的 `EXEC` 失败并非内核缺陷的证据。发行版点亮推迟到有完整 rootfs 可用时；当前 rootfs 未被修改。内核硬件支持仍是优先事项。

## 尚未验证

- `basic.target` 之外所需的全部 systemd 控制器是否可用；
- systemd 是否能在不依赖标记的情况下到达 `multi-user.target`；
- 写入能否在重启后保留；
- 以 systemd 作为宿主 PID 1 的真实 root 切换；
- 从持久 rootfs 启动 display-manager/Weston；
- 挂起/恢复与重启恢复。
