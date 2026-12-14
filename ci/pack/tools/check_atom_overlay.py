#!/usr/bin/env python3
"""Validate the stock atom dtbo after it is applied to the formal DTB."""

import argparse
import struct
from pathlib import Path


FDT_MAGIC = 0xD00DFEED


def parse_fdt(blob):
    if len(blob) < 40:
        raise ValueError("FDT is shorter than its header")
    (
        magic,
        total_size,
        struct_offset,
        strings_offset,
        _,
        _,
        _,
        _,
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

    offset = struct_offset
    stack = []
    nodes = {}
    while offset < struct_offset + struct_size:
        token = struct.unpack_from(">I", blob, offset)[0]
        offset += 4
        if token == 1:
            end = blob.index(0, offset)
            name = blob[offset:end].decode("ascii")
            offset = (end + 1 + 3) & ~3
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
            name = blob[
                strings_offset + name_offset:end
            ].decode("ascii")
            path = "/" + "/".join(part for part in stack if part)
            nodes[path][name] = blob[offset:offset + size]
            offset = (offset + size + 3) & ~3
        elif token == 4:
            continue
        elif token == 9:
            break
        else:
            raise ValueError("unknown FDT token {:#x}".format(token))

    if stack:
        raise ValueError("FDT ended with open nodes")
    return nodes


def has_compatible(props, compatible):
    values = props.get("compatible", b"").split(b"\0")
    return compatible.encode("ascii") in values


def check_i2c5_isolation(nodes, failures):
    placeholder = "/lk-overlay-targets/i2c5-placeholder"
    real_bus = "/soc/i2c@11e00000"
    vendor_clients = (
        "subpmic@34",
        "usb_type_c@4e",
        "subpmic_pmic@1a",
        "subpmic_ldo@64",
    )

    if placeholder not in nodes:
        failures.append(placeholder + " is missing")
    elif nodes[placeholder].get("status") != b"disabled\0":
        failures.append(placeholder + " must stay disabled")

    for client in vendor_clients:
        isolated = placeholder + "/" + client
        if isolated not in nodes:
            failures.append(isolated + " was not created by the vendor overlay")

        leaked = real_bus + "/" + client
        if leaked in nodes:
            failures.append(leaked + " leaked onto the real mainline I2C5 bus")

    if real_bus + "/pmic@34" not in nodes:
        failures.append(real_bus + "/pmic@34 is missing")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dtb")
    args = parser.parse_args()

    path = Path(args.dtb).resolve()
    nodes = parse_fdt(path.read_bytes())
    failures = []

    chosen = nodes.get("/chosen")
    if not chosen:
        failures.append("/chosen node is missing")
    elif chosen.get("bootargs") != b"\0":
        actual = chosen.get("bootargs", b"<missing>").hex()
        failures.append(
            "/chosen/bootargs must be exactly one NUL byte, got " + actual
        )

    targets = nodes.get("/lk-overlay-targets")
    if not targets:
        failures.append("/lk-overlay-targets node is missing")
    elif targets.get("status") != b"disabled\0":
        actual = targets.get("status", b"<missing>").hex()
        failures.append(
            "/lk-overlay-targets status must be disabled, got " + actual
        )

    if "/reserved-memory/ramoops@4d010000" in nodes:
        failures.append(
            "stock dtbo reintroduced /reserved-memory/ramoops@4d010000, "
            "which conflicts with LK's pstore mblock"
        )

    check_i2c5_isolation(nodes, failures)

    dramc = nodes.get("/soc/dramc")
    if not dramc:
        failures.append("/soc/dramc LK handoff shim is missing")
    elif dramc.get("status") != b"disabled\0":
        failures.append("/soc/dramc LK handoff shim must stay disabled")

    for compatible in ("mediatek,scp", "mediatek,adsp_common"):
        matches = [
            path
            for path, props in nodes.items()
            if path.startswith("/lk-handoff-shims/")
            and has_compatible(props, compatible)
        ]
        if len(matches) != 1:
            failures.append(
                "expected exactly one disabled {} shim under "
                "/lk-handoff-shims, got {}".format(
                    compatible, matches or "none"
                )
            )
            continue
        if nodes[matches[0]].get("status") != b"disabled\0":
            failures.append(matches[0] + " must stay disabled")

    earlycon_paths = [
        "{}/{}".format(path, prop)
        for path, props in nodes.items()
        for prop, value in props.items()
        if b"earlycon" in value
    ]
    if earlycon_paths:
        failures.append(
            "earlycon found in: " + ", ".join(earlycon_paths)
        )

    if failures:
        for failure in failures:
            print("[FATAL] " + failure)
        return 1

    print(
        "[ok] merged atom DTB keeps an empty LK bootargs seed, "
        "disabled vendor/LK handoff targets and no earlycon"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
