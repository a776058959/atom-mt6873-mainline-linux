#!/usr/bin/env python3
"""check_bootimg.py — CI 里对打好的 boot.img 做结构自校验。

为什么要这一步：以前 CI 用 mkbootimg 打包时踩过两个致命坑 ——
  1) 完全没有 --dtb → 引导器报 "can't find v2 dtb" → 内核拿不到设备树，静默变砖
  2) ramdisk/tags 偏移用了通用值 0x07C00000 / 0x0BC00000，
     而红米10X 5G 原厂实测是 0x07C80000 / 0x0BC80000
这两个错都不会让构建失败，只会让手机起不来 —— 所以必须在 CI 里断言。

用法: python3 check_bootimg.py <boot.img>
"""
import gzip
import struct
import sys


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    path = sys.argv[1]
    d = open(path, "rb").read()
    if d[:8] != b"ANDROID!":
        print("[X] 不是 Android boot image（magic 不对）")
        return 1

    g = lambda o: struct.unpack_from("<I", d, o)[0]  # noqa: E731

    page, ksize, rsize = g(36), g(8), g(16)
    kaddr, raddr, taddr = g(12), g(20), g(32)
    hsize, dsize, daddr = g(1644), g(1648), g(1652)
    align = lambda x: (x + page - 1) // page * page  # noqa: E731
    roff = page + align(ksize)

    print(f"文件        : {path}  ({len(d):,} 字节)")
    print(f"page_size   : {page}")
    print(f"kernel      : {ksize:,} 字节 @ {hex(kaddr)}")
    print(f"ramdisk     : {rsize:,} 字节 @ {hex(raddr)}")
    print(f"tags_addr   : {hex(taddr)}")
    print(f"header_size : {hsize}   dtb_size: {dsize}   dtb_addr: {hex(daddr)}")

    fails = []
    if page != 2048:
        fails.append("page_size 不是 2048")
    if kaddr != 0x40080000:
        fails.append(f"kernel_addr 应为 0x40080000，实际 {hex(kaddr)}")
    if raddr != 0x47C80000:
        fails.append(f"ramdisk_addr 应为 0x47C80000（原厂实测），实际 {hex(raddr)}")
    if taddr != 0x4BC80000:
        fails.append(f"tags_addr 应为 0x4BC80000（原厂实测），实际 {hex(taddr)}")
    if dsize <= 0:
        fails.append("dtb_size 为 0 —— DTBO 没嵌进去，手机一定起不来")
    if daddr != 0x4BC80000:
        fails.append(f"dtb_addr 应为 0x4BC80000，实际 {hex(daddr)}")
    if hsize != 1660:
        fails.append(f"header_size 应为 1660，实际 {hsize}")

    try:
        raw = gzip.decompress(d[roff:roff + rsize])
        print(f"ramdisk 解压: OK  cpio = {len(raw):,} 字节, magic = {raw[:6]!r}")
        if raw[:6] != b"070701":
            fails.append("ramdisk 解压出来不是 newc cpio")
    except Exception as e:  # noqa: BLE001
        fails.append(f"ramdisk 解压失败: {e}")

    # 内嵌 blob 的魔数检查：红米10X 原厂 boot.img 里嵌的是 Android **DTBO 表镜像**
    # （magic 0xd7b7ab1e，由 LK 读取后叠加到主 DTB 上），不是裸 FDT（0xd00dfeed）。
    # 砖机日志里的 "boot image dtb_overlay fail" 就是这层没找到的后果。
    FDT_MAGIC = b"\xd0\x0d\xfe\xed"
    DTBO_MAGIC = b"\xd7\xb7\xab\x1e"
    if dsize > 0:
        doff = page + align(ksize) + align(rsize)
        magic = d[doff:doff + 4]
        kind = {FDT_MAGIC: "裸 FDT", DTBO_MAGIC: "Android DTBO 表"}.get(magic, "未知")
        print(f"dtb 魔数    : {magic.hex()} @ {doff}  ({kind})")
        if magic not in (FDT_MAGIC, DTBO_MAGIC):
            fails.append(f"dtb 位置既不是 FDT 也不是 DTBO（实际 {magic.hex()}）")
        elif magic == DTBO_MAGIC:
            fields = struct.unpack_from(">8I", d, doff)
            (table_magic, total_size, table_header_size, entry_size,
             entry_count, entries_offset, table_page_size,
             table_version) = fields
            print(
                "dt_table     : "
                f"total={total_size:,} header={table_header_size} "
                f"entry={entry_size} count={entry_count} "
                f"entries_offset={entries_offset} "
                f"page={table_page_size} version={table_version}"
            )
            if table_magic != 0xD7B7AB1E:
                fails.append(f"dt_table magic 字段错误: {table_magic:#x}")
            if total_size != dsize:
                fails.append(
                    f"dt_table total_size {total_size} 与 boot header dtb_size "
                    f"{dsize} 不一致"
                )
            if table_header_size != 32 or entry_size != 32 or entry_count != 1:
                fails.append("dt_table header/entry/count 不是预期的 32/32/1")
            if entries_offset != table_header_size:
                fails.append("dt_table entries_offset 与 header_size 不一致")
            if table_page_size != 2048:
                fails.append(f"dt_table page_size 应为 2048，实际 {table_page_size}")
            if total_size < entries_offset + entry_size or total_size > dsize:
                fails.append("dt_table total_size 超出 boot header dtb 范围")
            else:
                entry = struct.unpack_from(
                    ">8I", d, doff + entries_offset
                )
                dt_size, dt_offset = entry[0], entry[1]
                if dt_offset + dt_size > total_size:
                    fails.append("DTB entry 超出 dt_table 范围")
                elif d[doff + dt_offset:doff + dt_offset + 4] != FDT_MAGIC:
                    fails.append("dt_table entry 指向的 payload 不是 FDT")
                else:
                    print(
                        f"dt_table[0]  : size={dt_size:,} "
                        f"offset={dt_offset} FDT=OK"
                    )

    if fails:
        print("\n[X] 校验失败：")
        for f in fails:
            print("   -", f)
        return 1
    print("\n[ok] boot.img 结构与原厂参数完全一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
