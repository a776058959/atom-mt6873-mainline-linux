#!/bin/bash
# Register the MT6873 target in an upstream U-Boot tree.
#
# Applies the new board files from uboot/overlay/ and patches the three
# registration points idempotently, so it keeps working when upstream moves
# those lines around.  Fails loudly if an anchor is missing instead of
# silently producing a tree that does not build.
set -euo pipefail

UB="$1"
OV="$2"

if [ ! -d "$UB" ]; then
    echo "[FATAL] U-Boot tree not found: $UB" >&2
    exit 1
fi
if [ ! -d "$OV" ]; then
    echo "[FATAL] overlay not found: $OV" >&2
    exit 1
fi

echo "=== copying overlay files ==="
cd "$OV"
find . -type f | while read -r f; do
    dest="$UB/${f#./}"
    mkdir -p "$(dirname "$dest")"
    cp "$f" "$dest"
    echo "  ${f#./}"
done

echo "=== registering mach-mediatek target ==="
KCONF="$UB/arch/arm/mach-mediatek/Kconfig"
if ! grep -q '^config TARGET_MT6873$' "$KCONF"; then
    python3 - "$KCONF" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding='utf8').read()
block = '''config TARGET_MT6873
\tbool "MediaTek MT6873 / MT6875 SoC"
\tselect ARM64
\thelp
\t  The MediaTek MT6873, marketed as MT6875 in the Dimensity 820, is an
\t  ARM64 SoC with four Cortex-A76 and four Cortex-A55 cores.

'''
anchor = 'config TARGET_MT8183\n'
if anchor not in s:
    sys.exit('[FATAL] anchor "config TARGET_MT8183" not found in Kconfig')
s = s.replace(anchor, block + anchor, 1)
open(p, 'w', encoding='utf8').write(s)
PY
    echo "  TARGET_MT6873 block added"
else
    echo "  already present"
fi

register_default () {
    local key="$1" value="$2" anchor="$3"
    if grep -qE "^\tdefault ${value} if TARGET_MT6873$" "$KCONF"; then
        echo "  ${key}: already present"
        return
    fi
    python3 - "$KCONF" "$key" "$value" "$anchor" <<'PY'
import sys
p, key, value, anchor = sys.argv[1:5]
s = open(p, encoding='utf8').read()
# locate the config block first so the anchor match is unambiguous
ci = s.find('config ' + key + '\n')
if ci < 0:
    sys.exit('[FATAL] config %s not found' % key)
ni = s.find('\nconfig ', ci + 1)
if ni < 0:
    ni = len(s)
block = s[ci:ni]
if ('default %s if TARGET_MT6873' % value) in block:
    print('  %s: already present' % key)
    sys.exit(0)
if anchor not in block:
    sys.exit('[FATAL] anchor %r not found in config %s' % (anchor, key))
block = block.replace(anchor, '\tdefault %s if TARGET_MT6873\n' % value + anchor, 1)
open(p, 'w', encoding='utf8').write(s[:ci] + block + s[ni:])
PY
    echo "  ${key}: default added"
}

register_default MTK_MEM_MAP_DDR_SIZE 0x1c0000000 '	default 0x200000000 if TARGET_MT7987'
register_default SYS_BOARD '"mt6873"' '	default "mt8183" if TARGET_MT8183'
register_default SYS_CONFIG_NAME '"mt6873"' '	default "mt7623" if TARGET_MT7623'
register_default MTK_BROM_HEADER_INFO '"media=emmc;arm64=1"' '	default "media=emmc" if TARGET_MT8516'

echo "=== registering mach-mediatek Makefile ==="
MMK="$UB/arch/arm/mach-mediatek/Makefile"
if ! grep -q 'CONFIG_TARGET_MT6873' "$MMK"; then
    python3 - "$MMK" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding='utf8').read()
anchor = 'obj-$(CONFIG_TARGET_MT8183) += mt8183/\n'
if anchor not in s:
    sys.exit('[FATAL] anchor for MT8183 not found in mach Makefile')
s = s.replace(anchor, 'obj-$(CONFIG_TARGET_MT6873) += mt6873/\n' + anchor, 1)
open(p, 'w', encoding='utf8').write(s)
PY
    echo "  mt6873/ added"
else
    echo "  already present"
fi

echo "=== registering device tree ==="
DMK="$UB/arch/arm/dts/Makefile"
if ! grep -q 'mt6873-atom.dtb' "$DMK"; then
    python3 - "$DMK" <<'PY'
import sys, re
p = sys.argv[1]
s = open(p, encoding='utf8').read()
# append to the image list that already carries the mediatek dtbs
m = re.search(r'^dtb-\$\(CONFIG_ARCH_MEDIATEK\) \+= \\\n((?:\t.*\n)+)', s, re.M)
if not m:
    sys.exit('[FATAL] mediatek dtb list not found in dts Makefile')
entry = '\tmt6873-atom.dtb \\\n'
if entry in m.group(1):
    print('  already present')
    sys.exit(0)
body = entry + m.group(1)
s = s[:m.start(1)] + body + s[m.end(1):]
open(p, 'w', encoding='utf8').write(s)
PY
    echo "  mt6873-atom.dtb added"
else
    echo "  already present"
fi

echo "=== verification ==="
grep -c 'MT6873' "$KCONF" | sed 's/^/  Kconfig MT6873 hits: /'
grep -c 'mt6873' "$MMK" | sed 's/^/  mach Makefile hits: /'
grep -c 'mt6873-atom' "$DMK" | sed 's/^/  dts Makefile hits: /'
echo "=== done ==="
