#!/usr/bin/env python3
"""pack_boot.py — 把「内核 + 自制 initramfs」打成 Android boot.img（header v2），
参数取自红米 10X 5G 原厂 boot.img 实测值。

用法:
  py pack_boot.py --kernel <kernel.gz 或 Image.gz> --ramdisk <initramfs.cpio.gz> --output <boot.img>
                  [--cmdline "<额外内核参数>"] [--base 0x40000000]
"""
import argparse
import hashlib
import os
import struct

DEFAULTS = dict(
    page_size=2048,
    base=0x40000000,
    kernel_offset=0x00080000,    # -> 0x40080000（取自原厂 boot.img 实测）
    ramdisk_offset=0x07C80000,   # -> 0x47C80000（实测，不是常见的 0x07C00000）
    tags_offset=0x0BC80000,      # -> 0x4BC80000（实测）
    header_version=2,
    header_size=1660,            # v2 头长度（含 dtb 字段）
    dtb_addr=0x4BC80000,         # 原厂 boot.img 实测：DTB/DTBO 加载地址
)
STOCK_CMDLINE = "bootopt=64S3,32N2,64N2 buildvariant=user androidboot.selinux=permissive"


def pad(data: bytes, page: int) -> bytes:
    r = len(data) % page
    return data + (b"\x00" * (page - r) if r else b"")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--ramdisk", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--cmdline", default="")
    ap.add_argument("--dtb", default=None, help="要内嵌的 DTB/DTBO blob（从原厂 boot.img 提取，引导器必需）")
    ap.add_argument("--base", default=None)
    ap.add_argument("--os-version", default=None, help="如 11.0.0 或 hex")
    args = ap.parse_args()

    kernel = open(args.kernel, "rb").read()
    ramdisk = open(args.ramdisk, "rb").read()
    dtb = open(args.dtb, "rb").read() if args.dtb else b""
    d = dict(DEFAULTS)
    if args.base:
        d["base"] = int(args.base, 0)

    page = d["page_size"]
    kernel_addr = d["base"] + d["kernel_offset"]
    ramdisk_addr = d["base"] + d["ramdisk_offset"]
    tags_addr = d["base"] + d["tags_offset"]

    cmdline = STOCK_CMDLINE + (" " + args.cmdline if args.cmdline else "")
    cmdline_b = cmdline.encode()[:1536]
    if len(cmdline.encode()) > 1536:
        print(f"[!] cmdline 超过 1536 字节，已截断")

    # Android 的 id 字段：SHA1(kernel|size|ramdisk|size|second|size)，bootloader 一般不校验
    h = hashlib.sha1()
    for blob in (kernel, struct.pack("<I", len(kernel)), ramdisk, struct.pack("<I", len(ramdisk))):
        h.update(blob)
    img_id = h.digest()

    os_version = 0
    if args.os_version and "." in args.os_version:
        a, b, c = (list(map(int, args.os_version.split("."))) + [0, 0, 0])[:3]
        os_version = (a << 25) | (b << 18) | (c << 11)

    header = b"ANDROID!"
    header += struct.pack("<10I",
                          len(kernel), kernel_addr,
                          len(ramdisk), ramdisk_addr,
                          0, 0,                      # second
                          tags_addr, page,
                          d["header_version"], os_version)
    header += b"\x00" * 16                                  # name
    header += cmdline_b + b"\x00" * (512 - len(cmdline_b))  # cmdline
    header += img_id                                        # id (32 bytes 区，实际 20)
    header += b"\x00" * (32 - len(img_id))
    header += b"\x00" * 1024                                # extra_cmdline (v1+)
    # ---- v2 扩展字段（关键：原厂镜像在这里填了 dtb_size/dtb_addr，缺了会导致"can't find v2 dtb"）
    header += struct.pack("<IQ", 0, 0)                       # recovery_dtbo_size / offset
    header += struct.pack("<II", d["header_size"], len(dtb))  # header_size / dtb_size
    header += struct.pack("<Q", d["dtb_addr"])               # dtb_addr
    assert len(header) == 1660, len(header)
    header = header.ljust(page, b"\x00")                    # 补齐到 page

    out = header + pad(kernel, page) + pad(ramdisk, page)
    if dtb:
        out += pad(dtb, page)

    with open(args.output, "wb") as f:
        f.write(out)

    print(f"[ok] {args.output}")
    print(f"   header     : {len(header)} bytes (v{d['header_version']}, page {page}, header_size={d['header_size']})")
    print(f"   kernel     : {len(kernel):,} bytes @ 0x{kernel_addr:08X}")
    print(f"   ramdisk    : {len(ramdisk):,} bytes @ 0x{ramdisk_addr:08X}")
    print(f"   dtb/dtbo   : {len(dtb):,} bytes @ 0x{d['dtb_addr']:08X}")
    print(f"   tags       : 0x{tags_addr:08X}")
    print(f"   cmdline    : {cmdline}")
    print(f"   镜像总大小 : {len(out):,} bytes ({len(out)/1048576:.2f} MB)")
    if not dtb:
        print("   [!] 警告：未内嵌 DTB —— 引导器会报 can't find v2 dtb，内核将拿不到设备树！")
    if len(out) > 64 * 1024 * 1024:
        print("   [!] 超过 boot 分区 64MB！")


if __name__ == "__main__":
    main()
