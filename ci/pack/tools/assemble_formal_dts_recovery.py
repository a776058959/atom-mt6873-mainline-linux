#!/usr/bin/env python3
"""Assemble and validate a recovery-only formal-DTS atom boot image.

The generated image is intentionally limited to the previously tested v36
diagnostic initramfs. It must not be treated as a normal boot image.
"""

import argparse
import gzip
import hashlib
import json
import struct
from pathlib import Path


PAGE_SIZE = 2048
HEADER_VERSION = 2
HEADER_SIZE = 1660
BASE = 0x40000000
KERNEL_ADDR = BASE + 0x00080000
RAMDISK_ADDR = BASE + 0x07C80000
TAGS_ADDR = BASE + 0x0BC80000
DTB_ADDR = BASE + 0x0BC80000
MAX_BOOT_IMAGE_SIZE = 64 * 1024 * 1024
DT_TABLE_MAGIC = 0xD7B7AB1E
FDT_MAGIC = 0xD00DFEED
VENDOR_DTBO_SYMBOLS = (
    Path(__file__).resolve().parent.parent
    / "mainline"
    / "mt6873-atom-vendor-dtbo-symbols.txt"
)

STOCK_CMDLINE = (
    "bootopt=64S3,32N2,64N2 buildvariant=user "
    "androidboot.selinux=permissive"
)
DIAGNOSTIC_CMDLINE = " ".join(
    (
        "nokaslr",
        "nosmp",
        "log_buf_len=8M",
        "loglevel=7",
        "oops=panic",
        "panic=0",
        "rdinit=/init",
    )
)
CMDLINE = STOCK_CMDLINE + " " + DIAGNOSTIC_CMDLINE


def sha256(blob):
    return hashlib.sha256(blob).hexdigest()


def align(value, alignment=PAGE_SIZE):
    return (value + alignment - 1) // alignment * alignment


def padded(blob):
    return blob.ljust(align(len(blob)), b"\0")


def cstring(value):
    if not value or not value.endswith(b"\0"):
        raise ValueError("invalid NUL-terminated property")
    return value[:-1].decode("ascii")


def string_list(value):
    if not value.endswith(b"\0"):
        raise ValueError("invalid string list")
    return [item.decode("ascii") for item in value[:-1].split(b"\0")]


def cells(value):
    if len(value) % 4:
        raise ValueError("property is not a whole number of cells")
    return list(struct.unpack(">{}I".format(len(value) // 4), value))


def resolve_phandle_nodes(nodes, value):
    by_phandle = {}
    for path, properties in nodes.items():
        raw = properties.get("phandle", properties.get("linux,phandle"))
        if raw is None:
            continue
        phandles = cells(raw)
        if len(phandles) != 1:
            raise ValueError("invalid phandle property at " + path)
        by_phandle[phandles[0]] = path
    return [by_phandle.get(phandle) for phandle in cells(value)]


def resolve_phandle_node(nodes, phandle):
    targets = resolve_phandle_nodes(nodes, struct.pack(">I", phandle))
    return targets[0] if len(targets) == 1 else None


def load_vendor_dtbo_symbols():
    labels = [
        line.strip()
        for line in VENDOR_DTBO_SYMBOLS.read_text(
            encoding="utf-8"
        ).splitlines()
        if line and not line.startswith("#")
    ]
    if len(labels) != 61 or len(set(labels)) != 61:
        raise ValueError("vendor dtbo symbol manifest must contain 61 labels")
    return labels


def parse_fdt(blob):
    if len(blob) < 40:
        raise ValueError("FDT is shorter than its header")
    (
        magic,
        total_size,
        struct_offset,
        strings_offset,
        memory_offset,
        version,
        last_comp_version,
        boot_cpu,
        strings_size,
        struct_size,
    ) = struct.unpack_from(">10I", blob, 0)
    if magic != FDT_MAGIC:
        raise ValueError("invalid FDT magic")
    if total_size != len(blob):
        raise ValueError("FDT total size does not match input")
    if struct_offset + struct_size > len(blob):
        raise ValueError("FDT structure block is out of range")
    if strings_offset + strings_size > len(blob):
        raise ValueError("FDT strings block is out of range")
    if memory_offset >= len(blob):
        raise ValueError("FDT memory reservation map is out of range")

    offset = struct_offset
    end_struct = struct_offset + struct_size
    stack = []
    nodes = {}

    while offset < end_struct:
        token = struct.unpack_from(">I", blob, offset)[0]
        offset += 4
        if token == 1:
            end = blob.index(0, offset)
            name = blob[offset:end].decode("ascii")
            offset = align(end + 1, 4)
            stack.append(name)
            path = "/" + "/".join(part for part in stack if part)
            nodes[path] = {}
        elif token == 2:
            if not stack:
                raise ValueError("unbalanced FDT end-node")
            stack.pop()
        elif token == 3:
            size, name_offset = struct.unpack_from(">II", blob, offset)
            offset += 8
            end = blob.index(0, strings_offset + name_offset)
            name = blob[strings_offset + name_offset:end].decode("ascii")
            path = "/" + "/".join(part for part in stack if part)
            nodes[path][name] = blob[offset:offset + size]
            offset = align(offset + size, 4)
        elif token == 4:
            continue
        elif token == 9:
            break
        else:
            raise ValueError("unknown FDT token {:#x}".format(token))

    if stack:
        raise ValueError("FDT ended with open nodes")
    return {
        "header": {
            "version": version,
            "last_comp_version": last_comp_version,
            "boot_cpu": boot_cpu,
        },
        "nodes": nodes,
    }


def make_dt_table(fdt):
    if struct.unpack_from(">I", fdt, 0)[0] != FDT_MAGIC:
        raise ValueError("DT table payload is not an FDT")
    total = 64 + len(fdt)
    header = struct.pack(
        ">8I",
        DT_TABLE_MAGIC,
        total,
        32,
        32,
        1,
        32,
        PAGE_SIZE,
        0,
    )
    entry = struct.pack(">8I", len(fdt), 64, 0, 0, 0, 0, 0, 0)
    return header + entry + fdt


def build_boot_image(kernel, ramdisk, dt_table):
    cmdline = CMDLINE.encode("ascii")
    if len(cmdline) > 1536:
        raise ValueError("kernel command line exceeds 1536 bytes")

    digest = hashlib.sha1()
    for value in (kernel, struct.pack("<I", len(kernel)), ramdisk,
                  struct.pack("<I", len(ramdisk))):
        digest.update(value)

    header = bytearray(PAGE_SIZE)
    header[:8] = b"ANDROID!"
    struct.pack_into(
        "<10I",
        header,
        8,
        len(kernel),
        KERNEL_ADDR,
        len(ramdisk),
        RAMDISK_ADDR,
        0,
        0,
        TAGS_ADDR,
        PAGE_SIZE,
        HEADER_VERSION,
        0,
    )
    header[64:64 + len(cmdline)] = cmdline
    header[576:596] = digest.digest()
    struct.pack_into("<I", header, 1632, 0)
    struct.pack_into("<Q", header, 1636, 0)
    struct.pack_into("<I", header, 1644, HEADER_SIZE)
    struct.pack_into("<I", header, 1648, len(dt_table))
    struct.pack_into("<Q", header, 1652, DTB_ADDR)

    return (
        bytes(header)
        + padded(kernel)
        + padded(ramdisk)
        + padded(dt_table)
    )


def parse_newc(blob):
    entries = {}
    offset = 0
    while offset + 110 <= len(blob):
        header = blob[offset:offset + 110]
        if header[:6] != b"070701":
            raise ValueError(
                "bad newc magic at {:#x}".format(offset)
            )
        fields = [
            int(header[6 + index * 8:14 + index * 8], 16)
            for index in range(13)
        ]
        mode = fields[1]
        size = fields[6]
        name_size = fields[11]
        name_start = offset + 110
        name = blob[name_start:name_start + name_size - 1].decode("utf-8")
        data_start = align(name_start + name_size, 4)
        data = blob[data_start:data_start + size]
        if len(data) != size:
            raise ValueError("truncated newc entry " + name)
        if name == "TRAILER!!!":
            return entries
        entries[name] = {"mode": mode, "data": data}
        offset = align(data_start + size, 4)
    raise ValueError("newc archive has no trailer")


class Verification:
    def __init__(self):
        self.checks = []

    def check(self, name, condition, actual, expected=True):
        passed = bool(condition)
        self.checks.append(
            {
                "name": name,
                "pass": passed,
                "actual": actual,
                "expected": expected,
            }
        )

    @property
    def failed(self):
        return [check for check in self.checks if not check["pass"]]


def require_node(fdt, path):
    nodes = fdt["nodes"]
    if path not in nodes:
        raise ValueError("required FDT node is missing: " + path)
    return nodes[path]


def verify_dtb(fdt, verification):
    nodes = fdt["nodes"]
    root = require_node(fdt, "/")
    verification.check(
        "fdt_node_count",
        len(nodes) == 330,
        len(nodes),
        330,
    )
    verification.check(
        "root_model",
        cstring(root["model"]) ==
        "Xiaomi Redmi 10X 5G (atom, MT6873 USB2 peripheral)",
        cstring(root["model"]),
    )
    root_compatible = string_list(root["compatible"])
    verification.check(
        "root_compatible",
        root_compatible == ["xiaomi,atom", "mediatek,mt6873"],
        root_compatible,
        ["xiaomi,atom", "mediatek,mt6873"],
    )
    removed_vendor_enabled_nodes = (
        "/soc/dsi@14010000",
        "/soc/dsi@14010000/port",
        "/soc/dsi@14010000/port/endpoint",
        "/soc/i2c@11f01000",
        "/soc/spi@1101e000",
    )
    present_removed_nodes = [
        path for path in removed_vendor_enabled_nodes if path in nodes
    ]
    verification.check(
        "vendor_enabled_mt8192_nodes_removed",
        not present_removed_nodes,
        present_removed_nodes or "all absent",
        [],
    )
    chosen = require_node(fdt, "/chosen")
    verification.check(
        "chosen_empty_bootargs_seed",
        chosen.get("bootargs") == b"\0",
        chosen.get("bootargs", b"").hex() or "missing",
        b"\0".hex(),
    )
    verification.check(
        "chosen_no_earlycon",
        b"earlycon" not in b"".join(chosen.values()),
        "present" if b"earlycon" in b"".join(chosen.values()) else "absent",
        "absent",
    )
    symbols = require_node(fdt, "/__symbols__")
    vendor_symbols = load_vendor_dtbo_symbols()
    missing_vendor_symbols = [
        label for label in vendor_symbols if label not in symbols
    ]
    verification.check(
        "vendor_dtbo_fixups_complete",
        not missing_vendor_symbols,
        missing_vendor_symbols or "all present",
        [],
    )
    verification.check(
        "vendor_dtbo_fixup_count",
        len(vendor_symbols) == 61,
        len(vendor_symbols),
        61,
    )
    verification.check(
        "chosen_symbol",
        symbols.get("chosen") == b"/chosen\0",
        cstring(symbols["chosen"])
        if "chosen" in symbols else "absent",
        "/chosen",
    )
    verification.check(
        "reserved_memory_symbol",
        symbols.get("reserved_memory") == b"/reserved-memory\0",
        cstring(symbols["reserved_memory"])
        if "reserved_memory" in symbols else "absent",
        "/reserved-memory",
    )
    conflict_node = "/reserved-memory/ramoops@4d010000"
    verification.check(
        "lk_pstore_conflict_node_absent",
        conflict_node not in nodes,
        "present" if conflict_node in nodes else "absent",
        "absent",
    )
    overlay_targets = require_node(fdt, "/lk-overlay-targets")
    verification.check(
        "lk_overlay_targets_disabled",
        cstring(overlay_targets["status"]) == "disabled",
        cstring(overlay_targets["status"]),
        "disabled",
    )
    overlay_target_nodes = [
        path
        for path in nodes
        if path.startswith("/lk-overlay-targets/") and path.count("/") == 2
    ]
    verification.check(
        "lk_overlay_placeholder_count",
        len(overlay_target_nodes) == 49,
        len(overlay_target_nodes),
        49,
    )
    verification.check(
        "lk_overlay_symbols_isolated",
        all(
            cstring(symbols[label]) ==
            "/lk-overlay-targets/" +
            label.replace("_", "-") +
            "-placeholder"
            for label in vendor_symbols
            if label not in {
                "chosen",
                "i2c0",
                "i2c1",
                "i2c2",
                "i2c3",
                "i2c4",
                "i2c7",
                "i2c8",
                "i2c9",
                "pio",
                "reserved_memory",
                "spi1",
            }
        ),
        "isolated" if all(
            cstring(symbols[label]).startswith("/lk-overlay-targets/")
            for label in vendor_symbols
            if label not in {
                "chosen",
                "i2c0",
                "i2c1",
                "i2c2",
                "i2c3",
                "i2c4",
                "i2c7",
                "i2c8",
                "i2c9",
                "pio",
                "reserved_memory",
                "spi1",
            }
        ) else "mixed",
        "isolated",
    )
    vendor_enabled_placeholders = {
        "dsi0": "/lk-overlay-targets/dsi0-placeholder",
        "i2c5": "/lk-overlay-targets/i2c5-placeholder",
        "i2c6": "/lk-overlay-targets/i2c6-placeholder",
        "spi7": "/lk-overlay-targets/spi7-placeholder",
    }
    wrong_placeholders = {
        label: cstring(symbols[label]) if label in symbols else "missing"
        for label, expected in vendor_enabled_placeholders.items()
        if label not in symbols or cstring(symbols[label]) != expected
    }
    verification.check(
        "vendor_enabled_labels_isolated",
        not wrong_placeholders,
        wrong_placeholders or "all isolated",
        {},
    )
    unsupported_labels = (
        "audsys",
        "afe",
        "mfgcfg",
        "smi_common",
        "larb0",
        "larb1",
        "ovl0",
        "ovl_2l0",
        "rdma0",
        "color0",
        "ccorr0",
        "aal0",
        "gamma0",
        "postmask0",
        "dither0",
        "ovl_2l2",
        "rdma4",
        "iommu0",
        "mipi_tx0",
        "imgsys",
        "larb9",
        "imgsys2",
        "larb11",
        "vcodec_dec",
        "larb5",
        "vdecsys_soc",
        "larb4",
        "vdecsys",
        "vencsys",
        "larb7",
        "vcodec_enc",
        "camsys",
        "larb13",
        "larb14",
        "larb16",
        "larb17",
        "larb18",
        "camsys_rawa",
        "camsys_rawb",
        "camsys_rawc",
        "ipesys",
        "larb20",
        "larb19",
        "mdpsys",
        "larb2",
    )
    unsupported_enabled = []
    for label in unsupported_labels:
        if label not in symbols:
            unsupported_enabled.append(label + ":missing-symbol")
            continue
        path = cstring(symbols[label])
        node = nodes.get(path)
        if node is None:
            unsupported_enabled.append(label + ":missing-node")
        elif cstring(node.get("status", b"okay\0")) != "disabled":
            unsupported_enabled.append(label + ":enabled")
    verification.check(
        "unsupported_inherited_consumers_disabled",
        not unsupported_enabled,
        unsupported_enabled or "all disabled",
        [],
    )
    mmsys_path = cstring(symbols["mmsys"])
    mmsys = require_node(fdt, mmsys_path)
    verification.check(
        "mmsys_provider_path",
        mmsys_path == "/soc/syscon@14000000",
        mmsys_path,
        "/soc/syscon@14000000",
    )
    verification.check(
        "mmsys_provider_compatible",
        string_list(mmsys["compatible"]) ==
        ["mediatek,mt6873-mmsys", "syscon"],
        string_list(mmsys["compatible"]),
        ["mediatek,mt6873-mmsys", "syscon"],
    )
    verification.check(
        "mmsys_provider_enabled",
        cstring(mmsys.get("status", b"okay\0")) == "okay",
        cstring(mmsys.get("status", b"okay\0")),
        "okay",
    )
    verification.check(
        "mmsys_provider_clock_cells",
        mmsys.get("#clock-cells") == b"\0\0\0\1",
        mmsys.get("#clock-cells", b"").hex() or "missing",
        b"\0\0\0\1".hex(),
    )
    gce_path = cstring(symbols["gce"])
    gce = require_node(fdt, gce_path)
    infracfg = require_node(fdt, cstring(symbols["infracfg"]))
    infracfg_phandle = int.from_bytes(infracfg["phandle"], "big")
    gce_clock_cells = struct.unpack(">2I", gce["clocks"])
    verification.check(
        "gce_clock",
        gce_clock_cells == (infracfg_phandle, 9),
        [hex(value) for value in gce_clock_cells],
        [hex(infracfg_phandle), "0x9"],
    )
    mutex_path = cstring(symbols["mutex"])
    mutex = require_node(fdt, mutex_path)
    verification.check(
        "mutex_path",
        mutex_path == "/soc/mutex@14001000",
        mutex_path,
        "/soc/mutex@14001000",
    )
    verification.check(
        "mutex_compatible",
        string_list(mutex["compatible"]) ==
        ["mediatek,mt6873-disp-mutex"],
        string_list(mutex["compatible"]),
        ["mediatek,mt6873-disp-mutex"],
    )
    verification.check(
        "mutex_enabled",
        cstring(mutex["status"]) == "okay",
        cstring(mutex["status"]),
        "okay",
    )
    mutex_clock_cells = cells(mutex["clocks"])
    verification.check(
        "mutex_clock",
        len(mutex_clock_cells) == 2 and mutex_clock_cells[1] == 1 and
        resolve_phandle_node(nodes, mutex_clock_cells[0]) == mmsys_path,
        [hex(value) for value in mutex_clock_cells],
        ["mmsys phandle", "0x1"],
    )
    spm = require_node(fdt, cstring(symbols["spm"]))
    spm_phandle = int.from_bytes(spm["phandle"], "big")
    mutex_power_domains = cells(mutex["power-domains"])
    verification.check(
        "mutex_power_domain",
        mutex_power_domains == [spm_phandle, 17],
        [hex(value) for value in mutex_power_domains],
        [hex(spm_phandle), "0x11"],
    )
    handoff_shims = require_node(fdt, "/lk-handoff-shims")
    verification.check(
        "lk_handoff_shims_disabled",
        cstring(handoff_shims["status"]) == "disabled",
        cstring(handoff_shims["status"]),
        "disabled",
    )
    dramc_shim = require_node(fdt, "/soc/dramc")
    verification.check(
        "lk_dramc_shim_disabled",
        cstring(dramc_shim["status"]) == "disabled",
        cstring(dramc_shim["status"]),
        "disabled",
    )
    for path, compatible in (
        ("/lk-handoff-shims/scp", "mediatek,scp"),
        ("/lk-handoff-shims/adsp-common", "mediatek,adsp_common"),
    ):
        shim = require_node(fdt, path)
        verification.check(
            path + " compatible",
            string_list(shim["compatible"]) == [compatible],
            string_list(shim["compatible"]),
            [compatible],
        )
        verification.check(
            path + " disabled",
            cstring(shim["status"]) == "disabled",
            cstring(shim["status"]),
            "disabled",
        )

    topckgen = require_node(fdt, "/soc/syscon@10000000")
    verification.check(
        "topckgen_compatible",
        string_list(topckgen["compatible"]) ==
        ["mediatek,mt6873-topckgen", "syscon"],
        string_list(topckgen["compatible"]),
    )
    infracfg = require_node(fdt, "/soc/syscon@10001000")
    verification.check(
        "infracfg_compatible",
        string_list(infracfg["compatible"]) ==
        ["mediatek,mt6873-infracfg_ao", "syscon"],
        string_list(infracfg["compatible"]),
    )
    verification.check(
        "infracfg_no_reset_cells",
        "#reset-cells" not in infracfg,
        "#reset-cells" in infracfg,
        False,
    )
    apmixedsys = require_node(fdt, "/soc/syscon@1000c000")
    verification.check(
        "apmixedsys_compatible",
        string_list(apmixedsys["compatible"]) ==
        ["mediatek,mt6873-apmixedsys", "syscon"],
        string_list(apmixedsys["compatible"]),
    )

    power_controller_path = "/soc/syscon@10006000/power-controller"
    power_controller = require_node(fdt, power_controller_path)
    verification.check(
        "power_controller_compatible",
        string_list(power_controller["compatible"]) ==
        ["mediatek,mt6873-power-controller"],
        string_list(power_controller["compatible"]),
        ["mediatek,mt6873-power-controller"],
    )
    verification.check(
        "power_controller_access",
        resolve_phandle_nodes(
            nodes, power_controller["access-controllers"]
        ) == ["/soc/syscon@10001000"],
        resolve_phandle_nodes(
            nodes, power_controller["access-controllers"]
        ),
        ["/soc/syscon@10001000"],
    )
    power_domains = sorted(
        path for path in nodes
        if path.startswith(power_controller_path + "/") and
        path.count("/") == power_controller_path.count("/") + 1
    )
    conn_path = power_controller_path + "/power-domain@2"
    disp_path = power_controller_path + "/power-domain@17"
    expected_power_domains = sorted([conn_path, disp_path])
    verification.check(
        "power_domains_only_mt6873_conn_disp",
        power_domains == expected_power_domains,
        power_domains,
        expected_power_domains,
    )
    conn = require_node(fdt, conn_path)
    verification.check(
        "power_conn_reg",
        cells(conn["reg"]) == [2],
        cells(conn["reg"]),
        [2],
    )
    verification.check(
        "power_conn_no_mt8192_clocks",
        not any(
            name in conn
            for name in ("clocks", "clock-names", "mediatek,infracfg")
        ),
        sorted(conn),
        "no inherited clock or legacy infracfg properties",
    )

    disp = require_node(fdt, disp_path)
    verification.check(
        "power_disp_reg",
        cells(disp["reg"]) == [17],
        cells(disp["reg"]),
        [17],
    )
    disp_clock_cells = cells(disp["clocks"])
    disp_clock_ids = disp_clock_cells[1::2]
    disp_clock_providers = [
        resolve_phandle_node(nodes, phandle)
        for phandle in disp_clock_cells[0::2]
    ]
    verification.check(
        "power_disp_clock_ids",
        disp_clock_ids == [5, 12, 18, 28, 32],
        [hex(value) for value in disp_clock_ids],
        ["0x5", "0xc", "0x12", "0x1c", "0x20"],
    )
    verification.check(
        "power_disp_clock_providers",
        disp_clock_providers ==
        [
            "/soc/syscon@10000000",
            "/soc/syscon@14000000",
            "/soc/syscon@14000000",
            "/soc/syscon@14000000",
            "/soc/syscon@14000000",
        ],
        disp_clock_providers,
        [
            "/soc/syscon@10000000",
            "/soc/syscon@14000000",
            "/soc/syscon@14000000",
            "/soc/syscon@14000000",
            "/soc/syscon@14000000",
        ],
    )
    verification.check(
        "power_disp_clock_names",
        string_list(disp["clock-names"]) ==
        ["disp", "disp-0", "disp-1", "disp-2", "disp-3"],
        string_list(disp["clock-names"]),
        ["disp", "disp-0", "disp-1", "disp-2", "disp-3"],
    )
    verification.check(
        "power_disp_infracfg",
        resolve_phandle_nodes(nodes, disp["mediatek,infracfg"]) ==
        ["/soc/syscon@10001000"],
        resolve_phandle_nodes(nodes, disp["mediatek,infracfg"]),
        ["/soc/syscon@10001000"],
    )
    verification.check(
        "power_disp_cells",
        cells(disp["#power-domain-cells"]) == [0],
        cells(disp["#power-domain-cells"]),
        [0],
    )

    pinctrl = require_node(fdt, "/soc/pinctrl@10005000")
    verification.check(
        "pinctrl_compatible",
        string_list(pinctrl["compatible"]) == ["mediatek,mt6873-pinctrl"],
        string_list(pinctrl["compatible"]),
    )

    ulposc = require_node(fdt, "/oscillator-ulposc")
    verification.check(
        "ulposc_frequency",
        cells(ulposc["clock-frequency"]) == [260000000],
        cells(ulposc["clock-frequency"]),
        [260000000],
    )
    verification.check(
        "ulposc_output_name",
        string_list(ulposc["clock-output-names"]) == ["ulposc"],
        string_list(ulposc["clock-output-names"]),
        ["ulposc"],
    )

    imp_iic_wrap_w = require_node(
        fdt, "/soc/clock-controller@11e01000"
    )
    verification.check(
        "imp_iic_wrap_w_compatible",
        string_list(imp_iic_wrap_w["compatible"]) ==
        ["mediatek,mt6873-imp_iic_wrap_w"],
        string_list(imp_iic_wrap_w["compatible"]),
        ["mediatek,mt6873-imp_iic_wrap_w"],
    )
    verification.check(
        "imp_iic_wrap_w_enabled",
        cstring(imp_iic_wrap_w.get("status", b"okay\0")) == "okay",
        cstring(imp_iic_wrap_w.get("status", b"okay\0")),
        "okay",
    )

    i2c5 = require_node(fdt, "/soc/i2c@11e00000")
    verification.check(
        "i2c5_compatible",
        string_list(i2c5["compatible"]) ==
        ["mediatek,mt6873-i2c", "mediatek,mt8192-i2c"],
        string_list(i2c5["compatible"]),
        ["mediatek,mt6873-i2c", "mediatek,mt8192-i2c"],
    )
    verification.check(
        "i2c5_reg",
        cells(i2c5["reg"]) ==
        [0, 0x11E00000, 0, 0x1000, 0, 0x10217500, 0, 0x80],
        [hex(value) for value in cells(i2c5["reg"])],
    )
    verification.check(
        "i2c5_interrupt",
        cells(i2c5["interrupts"]) == [0, 117, 4, 0],
        [hex(value) for value in cells(i2c5["interrupts"])],
        ["0x0", "0x75", "0x4", "0x0"],
    )
    i2c5_clock_cells = cells(i2c5["clocks"])
    verification.check(
        "i2c5_clock_ids",
        len(i2c5_clock_cells) == 4 and
        i2c5_clock_cells[1] == 1 and i2c5_clock_cells[3] == 129,
        [hex(value) for value in i2c5_clock_cells],
        ["phandle", "0x1", "phandle", "0x81"],
    )
    i2c5_clock_providers = [
        resolve_phandle_node(nodes, i2c5_clock_cells[0]),
        resolve_phandle_node(nodes, i2c5_clock_cells[2]),
    ]
    verification.check(
        "i2c5_clock_providers",
        i2c5_clock_providers ==
        [
            "/soc/clock-controller@11e01000",
            "/soc/syscon@10001000",
        ],
        i2c5_clock_providers,
        [
            "/soc/clock-controller@11e01000",
            "/soc/syscon@10001000",
        ],
    )
    verification.check(
        "i2c5_clock_names",
        string_list(i2c5["clock-names"]) == ["main", "dma"],
        string_list(i2c5["clock-names"]),
        ["main", "dma"],
    )
    verification.check(
        "i2c5_clock_div",
        cells(i2c5["clock-div"]) == [3],
        cells(i2c5["clock-div"]),
        [3],
    )
    verification.check(
        "i2c5_pinctrl",
        resolve_phandle_nodes(nodes, i2c5["pinctrl-0"]) ==
        ["/soc/pinctrl@10005000/mainline-i2c5-pins"],
        resolve_phandle_nodes(nodes, i2c5["pinctrl-0"]),
        ["/soc/pinctrl@10005000/mainline-i2c5-pins"],
    )
    verification.check(
        "i2c5_enabled",
        cstring(i2c5["status"]) == "okay",
        cstring(i2c5["status"]),
        "okay",
    )
    i2c5_children = sorted(
        path for path in nodes
        if path.startswith("/soc/i2c@11e00000/") and
        path.count("/") == 3
    )
    verification.check(
        "i2c5_only_reviewed_mt6360",
        i2c5_children == ["/soc/i2c@11e00000/pmic@34"],
        i2c5_children,
        ["/soc/i2c@11e00000/pmic@34"],
    )
    verification.check(
        "i2c5_symbol",
        symbols.get("i2c5") == b"/lk-overlay-targets/i2c5-placeholder\0",
        cstring(symbols["i2c5"]) if "i2c5" in symbols else "absent",
        "/lk-overlay-targets/i2c5-placeholder",
    )

    i2c5_pins = require_node(
        fdt, "/soc/pinctrl@10005000/mainline-i2c5-pins/pins-bus"
    )
    verification.check(
        "i2c5_pinmux",
        cells(i2c5_pins["pinmux"]) == [0xCA01, 0xCB01],
        [hex(value) for value in cells(i2c5_pins["pinmux"])],
        ["0xca01", "0xcb01"],
    )

    mt6360_path = "/soc/i2c@11e00000/pmic@34"
    mt6360 = require_node(fdt, mt6360_path)
    verification.check(
        "mt6360_compatible",
        string_list(mt6360["compatible"]) == ["mediatek,mt6360"],
        string_list(mt6360["compatible"]),
        ["mediatek,mt6360"],
    )
    verification.check(
        "mt6360_reg",
        cells(mt6360["reg"]) == [0x34],
        [hex(value) for value in cells(mt6360["reg"])],
        ["0x34"],
    )
    verification.check(
        "mt6360_irq",
        cells(mt6360["interrupts"]) == [24, 2],
        cells(mt6360["interrupts"]),
        [24, 2],
    )
    verification.check(
        "mt6360_irq_parent",
        resolve_phandle_nodes(nodes, mt6360["interrupt-parent"]) ==
        ["/soc/pinctrl@10005000"],
        resolve_phandle_nodes(nodes, mt6360["interrupt-parent"]),
        ["/soc/pinctrl@10005000"],
    )
    mt6360_children = sorted(
        path for path in nodes
        if path.startswith(mt6360_path + "/") and
        path.count("/") == mt6360_path.count("/") + 1
    )
    verification.check(
        "mt6360_children",
        mt6360_children ==
        [mt6360_path + "/charger", mt6360_path + "/tcpc"],
        mt6360_children,
        [mt6360_path + "/charger", mt6360_path + "/tcpc"],
    )

    charger = require_node(fdt, mt6360_path + "/charger")
    verification.check(
        "mt6360_charger_compatible",
        string_list(charger["compatible"]) == ["mediatek,mt6360-chg"],
        string_list(charger["compatible"]),
        ["mediatek,mt6360-chg"],
    )
    otg_regulator = require_node(
        fdt, mt6360_path + "/charger/usb-otg-vbus-regulator"
    )
    verification.check(
        "mt6360_otg_voltage",
        cells(otg_regulator["regulator-min-microvolt"]) == [4425000] and
        cells(otg_regulator["regulator-max-microvolt"]) == [5825000],
        (
            cells(otg_regulator["regulator-min-microvolt"]),
            cells(otg_regulator["regulator-max-microvolt"]),
        ),
        ([4425000], [5825000]),
    )

    tcpc = require_node(fdt, mt6360_path + "/tcpc")
    verification.check(
        "mt6360_tcpc_compatible",
        string_list(tcpc["compatible"]) == ["mediatek,mt6360-tcpc"],
        string_list(tcpc["compatible"]),
        ["mediatek,mt6360-tcpc"],
    )
    verification.check(
        "mt6360_tcpc_irq",
        cells(tcpc["interrupts"]) == [25, 2],
        cells(tcpc["interrupts"]),
        [25, 2],
    )
    connector = require_node(fdt, mt6360_path + "/tcpc/connector")
    verification.check(
        "mt6360_connector_roles",
        string_list(connector["compatible"]) == ["usb-c-connector"] and
        cstring(connector["data-role"]) == "dual" and
        cstring(connector["power-role"]) == "dual" and
        cstring(connector["try-power-role"]) == "sink",
        (
            string_list(connector["compatible"]),
            cstring(connector["data-role"]),
            cstring(connector["power-role"]),
            cstring(connector["try-power-role"]),
        ),
        (["usb-c-connector"], "dual", "dual", "sink"),
    )
    verification.check(
        "mt6360_connector_pdos",
        cells(connector["source-pdos"]) == [0x19096] and
        cells(connector["sink-pdos"]) == [0x1912C] and
        cells(connector["op-sink-microwatt"]) == [15000000],
        (
            [hex(value) for value in cells(connector["source-pdos"])],
            [hex(value) for value in cells(connector["sink-pdos"])],
            cells(connector["op-sink-microwatt"]),
        ),
        (["0x19096"], ["0x1912c"], [15000000]),
    )

    pwrap = require_node(fdt, "/soc/pwrap@10026000")
    verification.check(
        "pwrap_compatible",
        "mediatek,mt6873-pwrap" in string_list(pwrap["compatible"]),
        string_list(pwrap["compatible"]),
    )
    pmic = require_node(fdt, "/soc/pwrap@10026000/pmic")
    verification.check(
        "pmic_compatible",
        string_list(pmic["compatible"]) == ["mediatek,mt6359"],
        string_list(pmic["compatible"]),
    )
    regulators = require_node(fdt, "/soc/pwrap@10026000/pmic/regulators")
    verification.check(
        "regulator_container_compatible",
        string_list(regulators["compatible"]) ==
        ["mediatek,mt6359-regulator"],
        string_list(regulators["compatible"]),
    )

    ufs_vcc = require_node(fdt, "/regulator-ufs-vcc")
    verification.check(
        "ufs_vcc_compatible",
        string_list(ufs_vcc["compatible"]) == ["regulator-fixed"],
        string_list(ufs_vcc["compatible"]),
    )
    verification.check(
        "ufs_vcc_voltage",
        cells(ufs_vcc["regulator-min-microvolt"]) == [3000000] and
        cells(ufs_vcc["regulator-max-microvolt"]) == [3000000],
        (
            cells(ufs_vcc["regulator-min-microvolt"]),
            cells(ufs_vcc["regulator-max-microvolt"]),
        ),
        ([3000000], [3000000]),
    )
    verification.check(
        "ufs_vcc_boot_always_on",
        "regulator-boot-on" in ufs_vcc and
        "regulator-always-on" in ufs_vcc,
        (
            "regulator-boot-on" in ufs_vcc,
            "regulator-always-on" in ufs_vcc,
        ),
        (True, True),
    )

    ufs = require_node(fdt, "/soc/ufs@11270000")
    verification.check(
        "ufs_compatible",
        string_list(ufs["compatible"]) ==
        ["mediatek,mt6873-ufshci", "mediatek,mt8183-ufshci"],
        string_list(ufs["compatible"]),
    )
    verification.check(
        "ufs_reg",
        cells(ufs["reg"]) == [0, 0x11270000, 0, 0x2300],
        [hex(value) for value in cells(ufs["reg"])],
    )
    verification.check(
        "ufs_interrupt",
        cells(ufs["interrupts"]) == [0, 105, 4, 0],
        [hex(value) for value in cells(ufs["interrupts"])],
    )
    ufs_clock_cells = cells(ufs["clocks"])
    verification.check(
        "ufs_clock_id",
        len(ufs_clock_cells) == 2 and ufs_clock_cells[1] == 83,
        [hex(value) for value in ufs_clock_cells],
        ["phandle", "0x53"],
    )
    verification.check(
        "ufs_clock_names",
        string_list(ufs["clock-names"]) == ["ufs"],
        string_list(ufs["clock-names"]),
    )
    verification.check(
        "ufs_freq_table",
        cells(ufs["freq-table-hz"]) == [0, 0],
        cells(ufs["freq-table-hz"]),
        [0, 0],
    )
    verification.check(
        "ufs_disable_mcq",
        "mediatek,ufs-disable-mcq" in ufs,
        "present" if "mediatek,ufs-disable-mcq" in ufs else "absent",
        "present",
    )
    verification.check(
        "ufs_phy_link",
        resolve_phandle_nodes(nodes, ufs["phys"]) ==
        ["/soc/ufs-phy@11fa0000"],
        resolve_phandle_nodes(nodes, ufs["phys"]),
        ["/soc/ufs-phy@11fa0000"],
    )
    verification.check(
        "ufs_vcc_link",
        resolve_phandle_nodes(nodes, ufs["vcc-supply"]) ==
        ["/regulator-ufs-vcc"],
        resolve_phandle_nodes(nodes, ufs["vcc-supply"]),
        ["/regulator-ufs-vcc"],
    )
    verification.check(
        "ufs_lanes",
        cells(ufs["lanes-per-direction"]) == [2],
        cells(ufs["lanes-per-direction"]),
        [2],
    )
    verification.check(
        "ufs_enabled",
        cstring(ufs["status"]) == "okay",
        cstring(ufs["status"]),
        "okay",
    )

    ufs_phy = require_node(fdt, "/soc/ufs-phy@11fa0000")
    verification.check(
        "ufs_phy_compatible",
        string_list(ufs_phy["compatible"]) ==
        ["mediatek,mt6873-ufsphy", "mediatek,mt8183-ufsphy"],
        string_list(ufs_phy["compatible"]),
    )
    verification.check(
        "ufs_phy_reg",
        cells(ufs_phy["reg"]) == [0, 0x11FA0000, 0, 0xC000],
        [hex(value) for value in cells(ufs_phy["reg"])],
    )
    ufs_phy_clock_cells = cells(ufs_phy["clocks"])
    verification.check(
        "ufs_phy_clock_ids",
        len(ufs_phy_clock_cells) == 4 and
        ufs_phy_clock_cells[1] == 66 and ufs_phy_clock_cells[3] == 68,
        [hex(value) for value in ufs_phy_clock_cells],
        ["phandle", "0x42", "phandle", "0x44"],
    )
    ufs_clock_providers = [
        resolve_phandle_node(nodes, ufs_clock_cells[0]),
        resolve_phandle_node(nodes, ufs_phy_clock_cells[0]),
        resolve_phandle_node(nodes, ufs_phy_clock_cells[2]),
    ]
    verification.check(
        "ufs_clock_providers",
        len(ufs_clock_providers) == 3 and
        None not in ufs_clock_providers and
        len(set(ufs_clock_providers)) == 1,
        ufs_clock_providers,
        ["same resolved provider"] * 3,
    )
    verification.check(
        "ufs_phy_clock_names",
        string_list(ufs_phy["clock-names"]) == ["unipro", "mp"],
        string_list(ufs_phy["clock-names"]),
    )
    verification.check(
        "ufs_phy_cells",
        cells(ufs_phy["#phy-cells"]) == [0],
        cells(ufs_phy["#phy-cells"]),
        [0],
    )
    verification.check(
        "ufs_phy_enabled",
        cstring(ufs_phy["status"]) == "okay",
        cstring(ufs_phy["status"]),
        "okay",
    )

    mtu3 = require_node(fdt, "/soc/usb@11201000")
    verification.check(
        "mtu3_compatible",
        string_list(mtu3["compatible"]) ==
        ["mediatek,mt6873-mtu3", "mediatek,mtu3"],
        string_list(mtu3["compatible"]),
    )
    verification.check(
        "mtu3_reg",
        cells(mtu3["reg"]) ==
        [0, 0x11201000, 0, 0x2E00, 0, 0x11203E00, 0, 0x100],
        [hex(value) for value in cells(mtu3["reg"])],
    )
    verification.check(
        "mtu3_reg_names",
        string_list(mtu3["reg-names"]) == ["mac", "ippc"],
        string_list(mtu3["reg-names"]),
    )
    verification.check(
        "mtu3_interrupt",
        cells(mtu3["interrupts"]) == [0, 96, 4, 0],
        [hex(value) for value in cells(mtu3["interrupts"])],
    )
    verification.check(
        "mtu3_interrupt_names",
        string_list(mtu3["interrupt-names"]) == ["device"],
        string_list(mtu3["interrupt-names"]),
    )
    clock_cells = cells(mtu3["clocks"])
    verification.check(
        "mtu3_clock_ids",
        len(clock_cells) == 4 and
        clock_cells[1] == 57 and clock_cells[3] == 86,
        [hex(value) for value in clock_cells],
        ["phandle", "0x39", "phandle", "0x56"],
    )
    verification.check(
        "mtu3_clock_names",
        string_list(mtu3["clock-names"]) == ["sys_ck", "ref_ck"],
        string_list(mtu3["clock-names"]),
    )
    phy_cells = cells(mtu3["phys"])
    verification.check(
        "mtu3_phy_types",
        len(phy_cells) == 4 and phy_cells[1] == 3 and phy_cells[3] == 4,
        [hex(value) for value in phy_cells],
        ["phandle", "PHY_TYPE_USB2", "phandle", "PHY_TYPE_USB3"],
    )
    verification.check(
        "mtu3_peripheral_high_speed",
        cstring(mtu3["dr_mode"]) == "peripheral" and
        cstring(mtu3["maximum-speed"]) == "high-speed",
        (
            cstring(mtu3["dr_mode"]),
            cstring(mtu3["maximum-speed"]),
        ),
        ("peripheral", "high-speed"),
    )
    verification.check(
        "mtu3_vusb33_supply",
        bool(mtu3.get("vusb33-supply")),
        mtu3.get("vusb33-supply", b"").hex() or "missing",
        "non-empty phandle",
    )
    verification.check(
        "mtu3_reverse_pinctrl",
        bool(mtu3.get("pinctrl-0")),
        mtu3.get("pinctrl-0", b"").hex() or "missing",
        "non-empty phandle",
    )
    verification.check(
        "mtu3_enabled",
        cstring(mtu3["status"]) == "okay",
        cstring(mtu3["status"]),
        "okay",
    )

    xhci = require_node(fdt, "/soc/usb@11200000")
    verification.check(
        "root_xhci_disabled",
        cstring(xhci["status"]) == "disabled",
        cstring(xhci["status"]),
        "disabled",
    )
    tphy = require_node(fdt, "/soc/t-phy@11e40000")
    verification.check(
        "tphy_compatible",
        string_list(tphy["compatible"]) ==
        ["mediatek,mt6873-tphy", "mediatek,generic-tphy-v2"],
        string_list(tphy["compatible"]),
    )
    u2phy = require_node(fdt, "/soc/t-phy@11e40000/usb-phy@0")
    expected_tuning = {
        "mediatek,eye-src": 4,
        "mediatek,eye-vrt": 2,
        "mediatek,eye-term": 2,
        "mediatek,intr": 30,
        "mediatek,discth": 7,
        "mediatek,pre-emphasis": 1,
    }
    for name, expected in expected_tuning.items():
        actual = cells(u2phy[name])[0] if name in u2phy else None
        verification.check(name, actual == expected, actual, expected)

    for path in (
        "/soc/thermal@1100b000",
        "/soc/svs@1100a000",
    ):
        if path in nodes:
            node = nodes[path]
            if "status" in node:
                verification.check(
                    path + " disabled",
                    cstring(node["status"]) == "disabled",
                    cstring(node["status"]),
                    "disabled",
                )


def verify_ramdisk(ramdisk_gzip, verification, profile):
    raw = gzip.decompress(ramdisk_gzip)
    verification.check(
        "ramdisk_newc_magic",
        raw[:6] == b"070701",
        raw[:6].hex(),
        b"070701".hex(),
    )
    entries = parse_newc(raw)
    verification.check(
        "initramfs_entries",
        {"init", "bin/busybox"}.issubset(entries),
        sorted(entries),
        ["bin/busybox", "init"],
    )
    init = entries["init"]
    busybox = entries["bin/busybox"]
    verification.check(
        "init_mode",
        init["mode"] & 0o170777 == 0o100755,
        oct(init["mode"]),
        "0o100755",
    )
    verification.check(
        "busybox_mode",
        busybox["mode"] & 0o170777 == 0o100755,
        oct(busybox["mode"]),
        "0o100755",
    )
    init_text = init["data"].decode("utf-8")
    if profile in ("cdc-v36", "cdc-v47"):
        marker = "ATOM-DIAG-V47" if profile == "cdc-v47" else "ATOM-DIAG-V36"
        ping_prefix = (
            "ATOM-V47-PING:" if profile == "cdc-v47" else "ATOM-V36-PING:"
        )
        ack_prefix = (
            "ATOM-V47-ACK:" if profile == "cdc-v47" else "ATOM-V36-ACK:"
        )
        verification.check(
            "init_cdc_marker",
            marker in init_text,
            marker if marker in init_text else "absent",
            "present",
        )
        verification.check(
            "init_cdc_exchange",
            ping_prefix in init_text and ack_prefix in init_text,
            "present",
            "present",
        )
        verification.check(
            "init_no_block_access",
            "/dev/block" not in init_text and "/dev/sd" not in init_text,
            "absent" if (
                "/dev/block" not in init_text and "/dev/sd" not in init_text
            ) else "present",
            "absent",
        )
        if profile == "cdc-v47":
            i2c_tokens = (
                "$base/soc/i2c@11e00000",
                "$base/soc/clock-controller@11e01000",
                "mainline-i2c5-pins",
                "GPIO(24|25|111|112|113|202|203)",
                "log_i2c_clocks",
                "log_deferred_i2c",
            )
            missing_i2c_tokens = [
                token for token in i2c_tokens if token not in init_text
            ]
            verification.check(
                "init_v47_formal_i2c_diagnostic",
                not missing_i2c_tokens,
                missing_i2c_tokens or "all present",
                [],
            )
    elif profile == "block-read-v3":
        required = {
            "marker": "ATOM-DIAG-V3",
            "device_loop": "for dev in sda sdb sdc",
            "first_read": 'dd if="$path" of="$first" bs=4096 count=1',
            "second_read": 'dd if="$path" of="$second" bs=4096 count=1',
            "digest": 'sha256sum "$first"',
            "compare": 'cmp -s "$first" "$second"',
            "safety": "safety=base block devices read O_RDONLY",
            "watchdog": "watchdog=armed delay_seconds=60",
        }
        missing = [
            name for name, token in required.items() if token not in init_text
        ]
        verification.check(
            "init_block_read_profile",
            not missing,
            missing or "all present",
            [],
        )
        block_output_tokens = (
            "of=/dev/",
            'of="/dev/',
            "of='/dev/",
        )
        verification.check(
            "init_no_block_device_output",
            not any(token in init_text for token in block_output_tokens),
            "absent",
            "absent",
        )
        verification.check(
            "init_no_block_filesystem_mount",
            "mount -t ext4 /dev" not in init_text and
            "mount /dev/sd" not in init_text,
            "absent",
            "absent",
        )
        verification.check(
            "init_tmpfs_outputs",
            '/tmp/$dev-read1.bin' in init_text and
            '/tmp/$dev-read2.bin' in init_text,
            "present",
            "present",
        )
    else:
        raise ValueError("unknown ramdisk profile: " + profile)
    busybox = entries["bin/busybox"]["data"]
    verification.check(
        "busybox_aarch64",
        busybox[:4] == b"\x7fELF" and
        busybox[4] == 2 and
        struct.unpack_from("<H", busybox, 18)[0] == 183,
        {
            "elf": busybox[:4].hex(),
            "class": busybox[4],
            "machine": struct.unpack_from("<H", busybox, 18)[0],
        },
        {"elf": "7f454c46", "class": 2, "machine": 183},
    )


def verify_image(
    image,
    kernel,
    ramdisk,
    dtb,
    dt_table,
    verification,
    ramdisk_profile,
):
    verification.check(
        "boot_magic",
        image[:8] == b"ANDROID!",
        image[:8].hex(),
        b"ANDROID!".hex(),
    )
    kernel_size = struct.unpack_from("<I", image, 8)[0]
    kernel_addr = struct.unpack_from("<I", image, 12)[0]
    ramdisk_size = struct.unpack_from("<I", image, 16)[0]
    ramdisk_addr = struct.unpack_from("<I", image, 20)[0]
    tags_addr = struct.unpack_from("<I", image, 32)[0]
    page_size = struct.unpack_from("<I", image, 36)[0]
    header_version = struct.unpack_from("<I", image, 40)[0]
    header_size, dtb_size = struct.unpack_from("<II", image, 1644)
    dtb_addr = struct.unpack_from("<Q", image, 1652)[0]
    cmdline = image[64:576].split(b"\0", 1)[0].decode("ascii")
    verification.check("page_size", page_size == PAGE_SIZE, page_size, PAGE_SIZE)
    verification.check(
        "header_version",
        header_version == HEADER_VERSION,
        header_version,
        HEADER_VERSION,
    )
    verification.check(
        "header_size", header_size == HEADER_SIZE, header_size, HEADER_SIZE
    )
    verification.check(
        "kernel_addr", kernel_addr == KERNEL_ADDR, hex(kernel_addr), hex(KERNEL_ADDR)
    )
    verification.check(
        "ramdisk_addr", ramdisk_addr == RAMDISK_ADDR,
        hex(ramdisk_addr), hex(RAMDISK_ADDR)
    )
    verification.check(
        "tags_addr", tags_addr == TAGS_ADDR, hex(tags_addr), hex(TAGS_ADDR)
    )
    verification.check(
        "dtb_addr", dtb_addr == DTB_ADDR, hex(dtb_addr), hex(DTB_ADDR)
    )
    verification.check("cmdline", cmdline == CMDLINE, cmdline, CMDLINE)
    verification.check(
        "no_earlycon",
        "earlycon" not in cmdline,
        "absent" if "earlycon" not in cmdline else "present",
        "absent",
    )
    verification.check(
        "loader_owns_ramoops_cmdline",
        "ramoops." not in cmdline,
        "present" if "ramoops." in cmdline else "absent",
        "absent",
    )
    verification.check(
        "fits_64m_recovery_limit",
        len(image) <= MAX_BOOT_IMAGE_SIZE,
        len(image),
        "<= {}".format(MAX_BOOT_IMAGE_SIZE),
    )

    kernel_offset = PAGE_SIZE
    ramdisk_offset = kernel_offset + align(kernel_size)
    dtb_offset = ramdisk_offset + align(ramdisk_size)
    embedded_kernel = image[kernel_offset:kernel_offset + kernel_size]
    embedded_ramdisk = image[ramdisk_offset:ramdisk_offset + ramdisk_size]
    embedded_table = image[dtb_offset:dtb_offset + dtb_size]
    verification.check(
        "kernel_identity",
        embedded_kernel == kernel,
        sha256(embedded_kernel),
        sha256(kernel),
    )
    verification.check(
        "ramdisk_identity",
        embedded_ramdisk == ramdisk,
        sha256(embedded_ramdisk),
        sha256(ramdisk),
    )
    verification.check(
        "dt_table_identity",
        embedded_table == dt_table,
        sha256(embedded_table),
        sha256(dt_table),
    )
    verification.check(
        "image_tail_aligned",
        len(image) == dtb_offset + align(dtb_size),
        len(image),
        dtb_offset + align(dtb_size),
    )

    table = struct.unpack_from(">8I", embedded_table, 0)
    verification.check(
        "dt_table_header",
        table == (
            DT_TABLE_MAGIC,
            len(dt_table),
            32,
            32,
            1,
            32,
            PAGE_SIZE,
            0,
        ),
        table,
        (
            hex(DT_TABLE_MAGIC),
            len(dt_table),
            32,
            32,
            1,
            32,
            PAGE_SIZE,
            0,
        ),
    )
    entry = struct.unpack_from(">8I", embedded_table, 32)
    verification.check(
        "dt_table_entry",
        entry[0] == len(dtb) and entry[1] == 64 and not any(entry[2:]),
        entry,
        (len(dtb), 64, 0, 0, 0, 0, 0, 0),
    )
    embedded_dtb = embedded_table[64:]
    verification.check(
        "fdt_identity",
        embedded_dtb == dtb,
        sha256(embedded_dtb),
        sha256(dtb),
    )
    verification.check(
        "fdt_symbols_present",
        "/__symbols__" in parse_fdt(dtb)["nodes"],
        "present" if "/__symbols__" in parse_fdt(dtb)["nodes"] else "absent",
        "present",
    )

    raw_kernel = gzip.decompress(kernel)
    verification.check(
        "kernel_arm64_magic",
        raw_kernel[56:60] == b"ARM\x64",
        raw_kernel[56:60].hex(),
        b"ARM\x64".hex(),
    )
    verification.check(
        "kernel_release",
        b"Linux version 6.18.59" in raw_kernel,
        "Linux version 6.18.59 present"
        if b"Linux version 6.18.59" in raw_kernel else "absent",
        "Linux version 6.18.59 present",
    )
    verification.check(
        "kernel_mt6873_vusb10_fix",
        b"enabled SSUSB VUSB10" in raw_kernel,
        "present" if b"enabled SSUSB VUSB10" in raw_kernel else "absent",
        "present",
    )
    verification.check(
        "kernel_mt6873_u2_session_fix",
        b"forced U2 session" in raw_kernel,
        "present" if b"forced U2 session" in raw_kernel else "absent",
        "present",
    )

    verify_ramdisk(ramdisk, verification, ramdisk_profile)
    verify_dtb(parse_fdt(dtb), verification)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--kernel", required=True)
    parser.add_argument("--dtb", required=True)
    parser.add_argument("--ramdisk", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--verification")
    parser.add_argument(
        "--ramdisk-profile",
        choices=("cdc-v36", "cdc-v47", "block-read-v3"),
        default="cdc-v36",
    )
    parser.add_argument("--profile", default="formal-dts-recovery-v43")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    kernel_path = Path(args.kernel).resolve()
    dtb_path = Path(args.dtb).resolve()
    ramdisk_path = Path(args.ramdisk).resolve()
    output_path = Path(args.output).resolve()
    verification_path = (
        Path(args.verification).resolve()
        if args.verification
        else output_path.with_suffix(".verification.json")
    )

    if output_path.exists() and not args.force:
        raise SystemExit(
            "output already exists; pass --force explicitly: {}".format(
                output_path
            )
        )

    kernel = kernel_path.read_bytes()
    dtb = dtb_path.read_bytes()
    ramdisk = ramdisk_path.read_bytes()
    dt_table = make_dt_table(dtb)
    image = build_boot_image(kernel, ramdisk, dt_table)

    verification = Verification()
    verify_image(
        image,
        kernel,
        ramdisk,
        dtb,
        dt_table,
        verification,
        args.ramdisk_profile,
    )
    failures = verification.failed

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(image)
    table_path = output_path.with_suffix(".dt_table.bin")
    table_path.write_bytes(dt_table)

    result = {
        "status": "pass" if not failures else "fail",
        "profile": args.profile,
        "image": str(output_path),
        "image_size": len(image),
        "image_sha256": sha256(image),
        "dt_table": {
            "path": str(table_path),
            "size": len(dt_table),
            "sha256": sha256(dt_table),
        },
        "inputs": {
            "kernel": {
                "path": str(kernel_path),
                "size": len(kernel),
                "sha256": sha256(kernel),
            },
            "dtb": {
                "path": str(dtb_path),
                "size": len(dtb),
                "sha256": sha256(dtb),
            },
            "ramdisk": {
                "path": str(ramdisk_path),
                "size": len(ramdisk),
                "sha256": sha256(ramdisk),
            },
        },
        "checks": verification.checks,
        "not_verified": (
            [
                "bootloader acceptance of the formal-DTS dt_table",
                "LK application of the stock vendor dtbo against all fixup symbols",
                "kernel boot and userspace handoff",
                "crash/pstore logging with the formal DTS",
                "clock, pinctrl, PMIC and regulator probe",
                "MTU3 and T-PHY probe",
                "USB cable enumeration and CDC ACM data transfer",
                "UFS host and PHY probe, link startup and block-device enumeration",
                "suspend/resume, role switching and non-USB peripherals",
            ]
            if args.ramdisk_profile.startswith("cdc-")
            else [
                "bootloader acceptance of the formal-DTS dt_table",
                "LK application of the stock vendor dtbo against all fixup symbols",
                "kernel boot and userspace handoff",
                "crash/pstore logging with the formal DTS",
                "clock, pinctrl, PMIC and regulator probe",
                "UFS host and PHY probe, link startup and block-device enumeration",
                "controlled 4 KiB reads from sda/sdb/sdc under the formal DTS",
                "UFS writes, filesystem mount, suspend/resume and error recovery",
            ]
        ),
    }
    verification_path.parent.mkdir(parents=True, exist_ok=True)
    verification_path.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    for item in verification.checks:
        print(
            "[{}] {}: {!r}".format(
                "ok" if item["pass"] else "FAIL",
                item["name"],
                item["actual"],
            )
        )
    print("image={}".format(output_path))
    print("image_size={}".format(len(image)))
    print("image_sha256={}".format(result["image_sha256"]))
    print("verification={}".format(verification_path))
    if failures:
        print("[FATAL] {} checks failed".format(len(failures)))
        return 1
    print("[ok] all {} checks passed".format(len(verification.checks)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
