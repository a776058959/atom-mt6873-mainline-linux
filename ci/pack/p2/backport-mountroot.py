#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把「挂载点判定」特性回移到 4.14 内核，让现代 systemd 能工作。

背景
----
systemd 的 fd_is_mount_point() 要求 statx 同时支持两个位才走快速路径：

    r = statx(fd, name, ..., STATX_TYPE | STATX_MNT_ID | STATX_ATTR_MOUNT_ROOT, &sx);
    if (r >= 0 && (sx.stx_mask & STATX_MNT_ID) &&
        (sx.stx_attributes_mask & STATX_ATTR_MOUNT_ROOT))
            return FLAGS_SET(sx.stx_attributes, STATX_ATTR_MOUNT_ROOT);

否则回退 name_to_handle_at()，而 procfs/sysfs 没有 export_operations，返回
ENODEV（systemd 打印为 "Protocol driver not attached"），于是 Freezing execution。
两个位都是 5.8 才加入的，所以都要回移。

改动（8 处 / 3 文件）
--------------------
A. include/uapi/linux/stat.h —— 3 处（二分实验已验证：这部分可完整编译）
   A1 struct statx: __spare2[14] 拆成 stx_mnt_id + __spare2[13]
      （保持 0x90 偏移与总大小 256 不变，与主线 ABI 一致）
   A2 STATX_BTIME 后加 STATX_MNT_ID，STATX_ALL 扩到 0x00001fffU
   A3 STATX_ATTR_AUTOMOUNT 后加 STATX_ATTR_MOUNT_ROOT
B. include/linux/stat.h —— 1 处（同上，已验证可编译）
   B1 struct kstat 末尾加 u64 mnt_id
C. fs/stat.c —— 4 处（★ 二分实验证明问题出在这一组）
   C1 include <linux/mount.h>
   C2 vfs_statx_fd() 填充 attributes / attributes_mask / mnt_id / result_mask
   C3 vfs_statx() 同样填充（必须在 path_put 之前）
   C4 statx 系统调用拷贝输出处加 tmp.stx_mnt_id = stat.mnt_id

二分开关（环境变量 P2_FSSTATC_MODE）
-----------------------------------
    skip = 只打 A/B
    min  = A/B + C1 + C4
    fill = A/B + C2 + C3
    all  = 全部（默认）
"""

import io
import os
import sys

FAIL = []


def edit(path, old, new, desc, count=1):
    """精确替换；锚点数量不符即记失败，绝不静默。"""
    if not os.path.exists(path):
        FAIL.append("%s: 文件不存在 (%s)" % (desc, path))
        return
    with io.open(path, encoding="utf-8", errors="surrogateescape") as f:
        s = f.read()
    if new in s:
        print("  [已有] %s" % desc)
        return
    n = s.count(old)
    if n != count:
        FAIL.append("%s: 锚点出现 %d 次（期望 %d）\n        锚点: %r" % (desc, n, count, old[:80]))
        return
    s = s.replace(old, new, count)
    with io.open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(s)
    print("  [完成] %s" % desc)


def finish():
    print()
    if FAIL:
        print("!!! 有 %d 处没打成，不能继续 !!!" % len(FAIL))
        for f in FAIL:
            print("  - " + f)
        sys.exit(1)
    print("=== 改动完成 ===")


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    os.chdir(root)
    mode = os.environ.get("P2_FSSTATC_MODE", "all")
    print("=== 回移挂载点判定特性（statx MNT_ID / MOUNT_ROOT）===")
    print("工作目录: %s   模式: %s" % (os.getcwd(), mode))

    # ---------------- A ----------------
    uapi = "include/uapi/linux/stat.h"
    print("[A] %s" % uapi)
    edit(
        uapi,
        "\t__u64\t__spare2[14];\t/* Spare space for future expansion */",
        "\t__u64\tstx_mnt_id;\t/* Mount ID */\n"
        "\t__u64\t__spare2[13];\t/* Spare space for future expansion */",
        "A1 struct statx: 拆出 stx_mnt_id",
    )
    edit(
        uapi,
        "#define STATX_BTIME\t\t0x00000800U\t/* Want/got stx_btime */\n"
        "#define STATX_ALL\t\t0x00000fffU\t/* All currently supported flags */",
        "#define STATX_BTIME\t\t0x00000800U\t/* Want/got stx_btime */\n"
        "#define STATX_MNT_ID\t\t0x00001000U\t/* Want/got stx_mnt_id */\n"
        "#define STATX_ALL\t\t0x00001fffU\t/* All currently supported flags */",
        "A2 stx_mask: 加 STATX_MNT_ID 并扩展 STATX_ALL",
    )
    edit(
        uapi,
        "#define STATX_ATTR_AUTOMOUNT\t\t0x00001000 /* Dir: Automount trigger */",
        "#define STATX_ATTR_AUTOMOUNT\t\t0x00001000 /* Dir: Automount trigger */\n"
        "#define STATX_ATTR_MOUNT_ROOT\t\t0x00002000 /* Root of a mount */",
        "A3 stx_attributes: 加 STATX_ATTR_MOUNT_ROOT",
    )

    # ---------------- B ----------------
    kern = "include/linux/stat.h"
    print("[B] %s" % kern)
    edit(
        kern,
        "\tstruct timespec64 btime;\t\t\t/* File creation time */\n\tu64\t\tblocks;\n};",
        "\tstruct timespec64 btime;\t\t\t/* File creation time */\n"
        "\tu64\t\tblocks;\n"
        "\tu64\t\tmnt_id;\n};",
        "B1 struct kstat: 加 mnt_id",
    )

    if mode == "skip":
        print()
        print("=== 仅头文件改动（fs/stat.c 已跳过）===")
        finish()
        return

    # ---------------- C ----------------
    st = "fs/stat.c"
    print("[C] %s" % st)

    fill = (
        "\t\tif (%(p)s.dentry == %(p)s.mnt->mnt_root)\n"
        "\t\t\tstat->attributes |= STATX_ATTR_MOUNT_ROOT;\n"
        "\t\tstat->attributes_mask |= STATX_ATTR_MOUNT_ROOT;\n"
        "\t\tstat->mnt_id = real_mount(%(p)s.mnt)->mnt_id;\n"
        "\t\tstat->result_mask |= STATX_MNT_ID;\n"
    )

    if mode in ("min", "all"):
        edit(
            st,
            "#include <linux/fs.h>\n",
            "#include <linux/fs.h>\n#include \"mount.h\"\n",
            "C1 补 include <linux/mount.h>（real_mount 需要）",
        )

    if mode in ("fill", "all"):
        edit(
            st,
            "\tif (f.file) {\n"
            "\t\terror = vfs_getattr(&f.file->f_path, stat,\n"
            "\t\t\t\t    request_mask, query_flags);\n"
            "\t\tfdput(f);\n"
            "\t}",
            "\tif (f.file) {\n"
            "\t\terror = vfs_getattr(&f.file->f_path, stat,\n"
            "\t\t\t\t    request_mask, query_flags);\n"
            "\t\tif (!error) {\n"
            + (fill % {"p": "f.file->f_path"}).replace("\t\t", "\t\t\t")
            + "\t\t}\n"
            "\t\tfdput(f);\n"
            "\t}",
            "C2 vfs_statx_fd(): 填充 MOUNT_ROOT 与 mnt_id",
        )
        edit(
            st,
            "\terror = vfs_getattr(&path, stat, request_mask, flags);\n"
            "\tpath_put(&path);",
            "\terror = vfs_getattr(&path, stat, request_mask, flags);\n"
            "\tif (!error) {\n"
            + (fill % {"p": "path"})
            + "\t}\n"
            "\tpath_put(&path);",
            "C3 vfs_statx(): 填充 MOUNT_ROOT 与 mnt_id",
        )

    if mode in ("min", "all"):
        edit(
            st,
            "\ttmp.stx_attributes_mask = stat->attributes_mask;",
            "\ttmp.stx_attributes_mask = stat->attributes_mask;\n"
            "\ttmp.stx_mnt_id = stat->mnt_id;",
            "C4 statx 系统调用: 输出 stx_mnt_id",
        )

    finish()


if __name__ == "__main__":
    main()
