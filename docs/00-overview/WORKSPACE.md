# 工作区内容说明

旧的完整项目仍保存在 `D:\tj820\kernel-port`，没有删除。当前工作区只保留继续开发和
安全回退所需的内容。

## 保留内容

- `linux-mainline/`：Linux v6.12 主线源码。因为 NTFS 的保留文件名和大小写规则，
  工作树采用稀疏检出；Git 提交仍是 `adc218676eef25575469234709c2d87185ca223a`。
- `atom-mainline-linux/`：当前公开主线源码、补丁、DTS、检查工具和 CI 工作树；
  当前开发分支与提交以该仓库 `git status` 为准。
- `kernelsrc/`：厂商 4.14 内核参考源码，仍只稀疏检出 connectivity 部分。
- `ci-repo/`、`ci-repo-ufs-ci/`：早期远端构建、设备树实验、打包脚本和私有
  workflow 的历史工作树。
- `mainline/`：主线设备树和调查记录。
- `analysis/`：下游设备树、MT6873 时钟编号和上游参考文件。
- `dumps/`：原厂 boot/recovery/dtbo/vbmeta 备份、厂商底座 DTB、厂商模块和过滤后的日志。
- `local-build/`：recovery 备份、各版本候选镜像、CI artifact 和 initramfs 构建材料。
- `tools/`：串口、boot image 分析、DT 提取、CI 产物下载和 BROM/fastboot 救援工具。
- `.agents/skills/` 和 `AGENTS.md`：项目 Skill、通用内核 Skills 和工作规则。
- `内核移植踩坑总表.md`：从旧项目选择性复制的主线/厂商线历史问题索引。

## 未复制到新工作区的历史大项

- `rom-full/`：约 8.19 GB 原厂完整刷机包。
- `rom-extract/`：原厂 ROM 的重复解包结果。
- `artifacts/`：约 1.19 GB 的 Arch rootfs 和中间镜像。
- `tmp/`：约 2.39 GB 的浏览器缓存、历史内核镜像、临时下载和调试输出。
- `--out/`：重复的 boot image 解包输出。
- 大部分历史 boot.img、initramfs 版本、expdb 原始镜像和设备树实验中间物。

这些文件仍可从旧项目或 CI 重新取得。不要为了“复制完整”再次批量复制它们。

## 空间

历史尺寸会随构建产物变化，不再记录容易过期的固定数字。检查当前占用：

```powershell
Get-ChildItem -LiteralPath D:\820Linux -Force |
  Select-Object Name, LastWriteTime
```

截至 2026-11-30，原 `Ubuntu-Build` WSL 发行版已不在系统注册表中；当前完整
内核构建通过公开仓库 GitHub Actions 执行，Windows 侧稀疏树用于源码和证据检查。

当前复用已有的 `Ubuntu-Build` WSL 2 发行版，数据文件位于
`D:\wsl\UbuntuBuild\ext4.vhdx`。2026-10-27 检查时该 VHDX 文件约 143.15 GB，WSL
内部文件系统使用约 127 GB；Windows 的 C 盘约有 58.4 GB 可用，D 盘约有 124.8 GB
可用。不要为了构建主线内核再安装一个 Debian 发行版。

Ubuntu 内已具备 `make`、`dtc`、`pahole`、`cpio`、GCC 13、AOSP 所需的 multilib
以及独立 Arm GNU Toolchain 13.3.Rel1。工具链位于：

```text
/opt/atom-toolchains/arm-gnu-toolchain-13.3.rel1-x86_64-aarch64-none-linux-gnu
```

Windows 上的稀疏源码通过 `/mnt/d/820Linux` 访问，只适合检索和小范围预处理。
完整 Kbuild 应复制或检出到 WSL 原生文件系统，避免 NTFS 大小写、特殊文件名、元数据
和 `/mnt` I/O 性能问题。
