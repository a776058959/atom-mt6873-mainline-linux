#!/bin/sh
# flash.sh — 把 Linux 引导镜像刷到 recovery 并重启进 Linux（在设备上运行）
# 用法: flash.sh [镜像路径]     缺省 /root/boot.img
#
# 2026-10-22 修：老版本不管 dd 成没成功都会写 BCB 并重启，镜像路径不存在时
# 结果是"白白重启一次、还进同一个旧系统"，很容易误判成刷机失败。
set -e
IMG="${1:-/root/boot.img}"
[ -f "$IMG" ] || { echo "FATAL: 镜像不存在: $IMG —— 中止，不重启"; exit 1; }
SZ=$(stat -c%s "$IMG" 2>/dev/null || echo 0)
[ "$SZ" -ge 8000000 ] || { echo "FATAL: $IMG 只有 $SZ 字节，疑似不完整 —— 中止"; exit 1; }
echo "flashing $IMG ($SZ bytes) -> recovery"
dd if="$IMG" of=/dev/block/by-name/recovery bs=1M
dd if=/dev/zero of=/dev/block/by-name/misc bs=4096 count=1 conv=notrunc
printf boot-recovery | dd of=/dev/block/by-name/misc bs=1 conv=notrunc
sync
echo FLASH_DONE > /root/flash.done
echo "OK, rebooting into Linux"
reboot -f
