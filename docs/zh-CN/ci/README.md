> 本文对应英文原文：[ci/README.md](../../../ci/README.md)

# 仅 recovery 分区的打包工具链

这里所有东西都用于构建并刷入一个**只写 recovery 分区**的测试镜像。
它绝不写 `boot`、`lk`、`lk2`；原因见 `docs/00-overview/`（这台设备上写错分区会变砖）。

## 链路

```
Image.gz + mt6873-atom-usb.dtb + initramfs.cpio.gz
        │
        ├─ tools/inject_dt.py          # 把厂商 dtbo 片段合并进底座 dtb
        ├─ tools/assemble_formal_dts_recovery.py
        │     # 把 FDT 包成 MTK dt_table（magic 0xd7b7ab1e），
        │     # 生成 Android boot header v2 镜像，并校验槽位布局
        └─ p2/pack_boot.py             # 备选打包器（p2 布局）
                │
                └─ p2/flash.sh         # adb push -> dd -> 回读 -> 比对
```

## atom（MT6873）实际使用的 Android boot header v2 参数

| 字段 | 值 |
|---|---|
| page size | 2048 |
| header version | 2 |
| kernel_addr | `0x40080000` |
| ramdisk_addr | `0x47c80000` |
| tags_addr | `0x4bc80000` |
| dtb 槽 | MTK `dt_table`，magic `0xD7B7AB1E` |

`assemble_formal_dts_recovery.py` 会从底座镜像重新推导以上全部参数，并在
dt_table 条目或槽位大小与源码树不一致时拒绝写盘 —— 所以不匹配会在构建时报错，
而不是到设备上才暴露。

## 刷机规矩（都是踩出来的）

- **只**写 `recovery`（`misc` 用于置 BCB）。`boot` 必须保持原厂：
  自制 `boot` 会让设备进 bootloop，adb 和 fastboot 都进不去。
- 每次必须 `sha256sum` 校验已推送的文件、`dd` 写入，然后**回读分区比对**。
  一次被截断的写入在屏幕上看起来和内核卡死完全一样。
- 测试期间不要从 shell 里重启；重启由测试者手动按键完成。

## 文件说明

- `p2/` —— 较早的两段式布局打包器及其 initramfs/init
- `tools/` —— dt_table 组装器、dtb 注入器、DTS 检查器、厂商底座二进制
