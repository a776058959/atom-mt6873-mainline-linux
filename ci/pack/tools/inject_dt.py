#!/usr/bin/env python3
"""
inject_dt.py — 在 CI 里把「主线能用」的东西注入到厂商底座设备树里。

背景（2026-10-21 实测，见 mainline/FINDINGS-2026-10-21.md）：
  这台机器的 LK 拿 boot.img 头里的 DT 当底座，再把 dtbo 分区那张表当 overlay 叠上去。
  底座里没有 __symbols__ 时 overlay 失败，LK 会在 bootargs.c:106 ASSERT 崩掉。
  所以不能换一棵自己的树，只能在厂商底座上做加法。

已核对过的内核事实（v6.18.59 源码；相关驱动匹配表与 v6.12 一致）：
  * 8250_mtk：of_match 只有 "mediatek,mt6577-uart"（厂商底座本来就是这个），
    probe 需要 clock "baud"（必需）+ "bus"（必需且会 enable）；
    dma-names 有两个字符串时会尝试申请 DMA，但申请失败只是 warn 并退回 PIO，
    控制台端口本身也禁止 DMA —— 所以不去动 dmas/dma-names。
  * mtk-sd：of_match **没有** mt8192，mt8192 的 DTS 用的是
    compatible = "mediatek,mt8192-mmc", "mediatek,mt8183-mmc"，所以别名要用
    "mediatek,mt8183-mmc"。probe 需要 clock "source" 和 "hclk"（必需）、"bus_clk"（可选），
    并且 vmmc-supply / vcore-supply 指向的厂商 regulator 主线没驱动，会让 probe 一直
    -EPROBE_DEFER —— 所以 stage=storage 时必须删掉这两个属性。

stage:
  uart     只动串口（安全，用来验证「主线第一次真正驱动起一个外设」）
  pmic     归一化 MT6873 pinctrl、PWRAP/MT6359 compatible、PMIC IRQ
           和 PWRAP 最小时钟集合
  uart-pmic 同时执行 uart 与 pmic，用于下一步上机诊断
  ufs      把厂商 UFS host/M-PHY 节点归一化成主线可匹配的最小资源集合
  uart-pmic-ufs
           同时执行 uart、pmic 与 ufs，用于保留已通过启动链的 UFS probe 测试
  usb      把 MT6873 xHCI/TPHY 归一化成主线 ABI，并禁用会争用 IPPC 的 mtu3
  uart-pmic-ufs-usb
           在已通过诊断链上追加 host-only USB/xHCI 最小探针
  uart-pmic-ufs-usb-device-i2c5-mt6360
           在完整诊断链上切换到 MTU3 peripheral-only，并禁用 xHCI 以避免 IPPC 争用；
           同时按原厂 reverse Type-C 证据配置 USB switch/redriver GPIO
  i2c5-mt6360
           在已知启动链上追加 I2C5、MT6360 MFD、充电器和 TCPC 探针
  uart-pmic-i2c5-mt6360
           保留 UART、PMIC 并追加 I2C5/MT6360 探针
  uart-pmic-ufs-usb-i2c5-mt6360
           保留 UART、PMIC、UFS、USB 并追加 I2C5/MT6360 探针
  storage  额外动 eMMC（实验性）
"""
import argparse
import os
import re
import struct
import subprocess


# MT6873 vendor DTS clock IDs confirmed against the downstream clock header and
# the register offsets used by clk-mt6873.c. Keep these explicit so the
# generated node can be checked after text injection.
INFRACFG_AO_UNIPRO_SYSCLK_CG = 0x42
INFRACFG_AO_UFS_MP_SAP_BCLK_CG = 0x44
INFRACFG_AO_UFS_CG = 0x53
INFRACFG_AO_SSUSB_CG = 0x39
INFRACFG_AO_SSUSB_XHCI_CG = 0x56

TOP_MUX_USB_TOP = 0x2B
TOP_MUX_SSUSB_XHCI = 0x2C
TOP_UNIVPLL_D5_D4 = 0x60

APMIXED_USBPLL = 0x0C

# Values from include/dt-bindings/phy/phy.h, as used by the upstream
# MT8192 xHCI node and consumed by the generic T-PHY V2 driver.
PHY_TYPE_USB2 = 0x03
PHY_TYPE_USB3 = 0x04

# Function zero maps these pins to GPIO mode. The three pin numbers and active
# states come from the vendor atom DTS reverse-orientation path.
PINMUX_GPIO111_GPIO = 111 << 8
PINMUX_GPIO112_GPIO = 112 << 8
PINMUX_GPIO113_GPIO = 113 << 8

# MT6873 vendor clock IDs used by the I2C5/MT6360 chain.
CLK_INFRA_AO_AP_DMA_CG = 0x81
CLK_IMP_IIC_WRAP_W_AP_I2C5_CG_RO = 0x01

PINMUX_GPIO202_SCL5 = (202 << 8) | 1
PINMUX_GPIO203_SDA5 = (203 << 8) | 1

IRQ_TYPE_EDGE_FALLING = 0x02
MT6360_PD_IRQ_GPIO = 0x19


def run(cmd):
    print("+ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def node_span(text, node):
    m = re.search(
        r"^[ \t]*(?:[A-Za-z0-9_-]+:\s*)?"
        + re.escape(node)
        + r"\s*\{",
        text,
        re.M,
    )
    if not m:
        raise SystemExit("[FATAL] 找不到节点 " + node)
    i = text.index("{", m.start())
    depth, j = 0, i
    while j < len(text):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return m.start(), text.index(";", j) + 1
        j += 1
    raise SystemExit("[FATAL] 节点没闭合: " + node)


def add_label(text, node, label):
    m = re.search(
        r"^([ \t]*)(?:[A-Za-z0-9_-]+:\s*)?"
        + re.escape(node)
        + r"\s*\{",
        text,
        re.M,
    )
    if not m:
        raise SystemExit("[FATAL] 找不到节点 " + node)
    line = text[m.start():m.end()]
    if re.match(r"^[ \t]*[A-Za-z0-9_-]+:", line):
        return text
    replacement = m.group(1) + label + ": " + node + " {"
    return text[:m.start()] + replacement + text[m.end():]


def set_prop(text, node, prop, newline, add_if_missing=True, indent="\t\t"):
    s, e = node_span(text, node)
    block = text[s:e]
    pat = re.compile(r"^[ \t]*" + re.escape(prop) + r"\s*=.*?;[ \t]*$", re.M | re.S)
    nb, cnt = pat.subn(indent + newline, block, count=1)
    if cnt == 0:
        if not add_if_missing:
            print("  [i] %s 没有 %s，跳过" % (node, prop))
            return text
        first_nl = nb.index("\n") + 1
        nb = nb[:first_nl] + indent + newline + "\n" + nb[first_nl:]
        print("  [i] %s 新增 %s" % (node, prop))
    else:
        print("  [i] %s 替换 %s" % (node, prop))
    return text[:s] + nb + text[e:]


def ensure_flag(text, node, prop, indent="\t\t"):
    s, e = node_span(text, node)
    block = text[s:e]
    if has_direct_prop(block, prop):
        print("  [i] %s 已有 flag %s" % (node, prop))
        return text

    first_nl = block.index("\n") + 1
    block = (
        block[:first_nl]
        + indent
        + prop
        + ";\n"
        + block[first_nl:]
    )
    print("  [i] %s 新增 flag %s" % (node, prop))
    return text[:s] + block + text[e:]


def del_prop(text, node, prop):
    s, e = node_span(text, node)
    block = text[s:e]
    pat = re.compile(
        r"^[ \t]*" + re.escape(prop) + r"(?:\s*=.*?)?;[ \t]*\n",
        re.M | re.S,
    )
    nb, cnt = pat.subn("", block, count=1)
    print("  [i] %s 删除 %s (%d)" % (node, prop, cnt))
    return text[:s] + nb + text[e:]


def inject_pmic(text):
    text = add_label(text, "infracfg_ao@10001000", "atom_infracfg_ao")
    text = set_prop(
        text,
        "mt6359-pmic",
        "compatible",
        'compatible = "mediatek,mt6359";',
        indent="\t\t\t",
    )

    node = "pwrap@10026000"
    text = set_prop(
        text,
        node,
        "clocks",
        "clocks = <&atom_infracfg_ao 0x02>, <&atom_infracfg_ao 0x01>;",
    )
    text = set_prop(
        text,
        node,
        "clock-names",
        'clock-names = "spi", "wrap";',
    )
    text = del_prop(text, node, "assigned-clocks")
    text = del_prop(text, node, "assigned-clock-parents")
    return text


def inject_mt6359_vusb_container(text):
    s, e = node_span(text, "ldo_vusb")
    vusb = text[s:e]
    vusb, count = re.subn(
        r'^[ \t]*compatible\s*=\s*"regulator-fixed";[ \t]*\n',
        "",
        vusb,
        count=1,
        flags=re.M,
    )
    if count != 1:
        raise SystemExit("[FATAL] ldo_vusb 缺少预期的 fixed regulator 标记")

    text = text[:s] + text[e:]
    s, e = node_span(text, "mt6359-pmic")
    close = text.rfind("};", s, e)
    if close < 0:
        raise SystemExit("[FATAL] 找不到 mt6359-pmic 节点结尾")
    text = (
        text[:close]
        + "\n\t\t\tregulators {\n"
        + vusb.rstrip()
        + "\n"
        + "\t\t\t};\n"
        + text[close:]
    )

    old_path = "/pwrap@10026000/mt6359-pmic/mt6359regulator/ldo_vusb"
    new_path = "/pwrap@10026000/mt6359-pmic/regulators/ldo_vusb"
    s, e = node_span(text, "__symbols__")
    symbols = text[s:e]
    if symbols.count(old_path) != 1:
        raise SystemExit("[FATAL] VUSB __symbols__ 路径不是预期的一项")
    symbols = symbols.replace(old_path, new_path)
    text = text[:s] + symbols + text[e:]
    print("  [i] 将 ldo_vusb 移入上游 regulators 容器")
    return text


def inject_pinctrl(text):
    text = add_label(text, "pinctrl", "atom_pio")
    node = "pinctrl"
    text = set_prop(
        text,
        node,
        "reg",
        "reg = <0x00 0x10005000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11c20000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11d10000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11d30000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11d40000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11e20000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11e70000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11ea0000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11f20000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11f30000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x1000b000 0x00 0x1000>;",
    )
    text = set_prop(
        text,
        node,
        "reg-names",
        'reg-names = "iocfg0", "iocfg_rm", "iocfg_bm", '
        '"iocfg_bl", "iocfg_br",\n'
        '\t\t      "iocfg_lm", "iocfg_lb", "iocfg_rt", '
        '"iocfg_lt", "iocfg_tl",\n'
        '\t\t      "eint";',
    )
    text = set_prop(
        text,
        node,
        "#interrupt-cells",
        "#interrupt-cells = <0x02>;",
    )
    text = del_prop(text, node, "reg_bases")
    text = del_prop(text, node, "reg_base_eint")
    text = del_prop(text, node, "pins-are-numbered")

    pmic = "mt6359-pmic"
    text = del_prop(text, pmic, "interrupt-parent")
    text = del_prop(text, pmic, "interrupts")
    text = set_prop(
        text,
        pmic,
        "interrupts-extended",
        "interrupts-extended = <&atom_pio 0xd6 0x04>;",
        indent="\t\t\t",
    )
    return text


def direct_node_lines(node):
    depth = 0
    for line in node.splitlines():
        if depth == 1:
            yield line
        depth += line.count("{") - line.count("}")


def has_direct_prop(node, prop):
    return any(
        re.match(r"^[ \t]*" + re.escape(prop) + r"(?:\s*=|\s*;)", line)
        for line in direct_node_lines(node)
    )


def require_prop(node, prop):
    if not has_direct_prop(node, prop):
        raise SystemExit("[FATAL] 注入后缺少属性 " + prop)


def validate_pmic_chain(text):
    s, e = node_span(text, "pinctrl")
    pinctrl = text[s:e]
    require_prop(pinctrl, "reg")
    require_prop(pinctrl, "reg-names")
    if not any(
        re.match(
            r"^[ \t]*#interrupt-cells\s*=\s*<0x02>;",
            line,
        )
        for line in direct_node_lines(pinctrl)
    ):
        raise SystemExit("[FATAL] pinctrl 未转换为 2-cell interrupt ABI")
    for prop in ("reg_bases", "reg_base_eint", "pins-are-numbered"):
        if has_direct_prop(pinctrl, prop):
            raise SystemExit("[FATAL] pinctrl 仍包含旧属性 " + prop)

    s, e = node_span(text, "mt6359-pmic")
    pmic = text[s:e]
    require_prop(pmic, "interrupts-extended")
    if not any(
        re.match(
            r"^[ \t]*interrupts-extended\s*=\s*"
            r"<&atom_pio 0xd6 0x04>;",
            line,
        )
        for line in direct_node_lines(pmic)
    ):
        raise SystemExit("[FATAL] PMIC EINT 214 未连接到 atom_pio")
    for prop in ("interrupt-parent", "interrupts"):
        if has_direct_prop(pmic, prop):
            raise SystemExit("[FATAL] PMIC 仍包含旧属性 " + prop)
    print("  [ok] pinctrl 2-cell ABI 与 PMIC EINT 214 注入断言通过")


def inject_ufs(text):
    text = add_label(text, "infracfg_ao@10001000", "atom_infracfg_ao")
    text = add_label(text, "ufs_mphy@11fa0000", "atom_ufs_phy")

    if "atom_ufs_vcc:" not in text:
        idx = text.rstrip().rfind("};")
        if idx < 0:
            raise SystemExit("[FATAL] 找不到根节点结尾")
        text = text[:idx] + (
            "\n\tatom_ufs_vcc: regulator-ufs-vcc {\n"
            "\t\tcompatible = \"regulator-fixed\";\n"
            "\t\tregulator-name = \"atom-ufs-vcc\";\n"
            "\t\tregulator-min-microvolt = <0x2dc6c0>;\n"
            "\t\tregulator-max-microvolt = <0x2dc6c0>;\n"
            "\t\tregulator-boot-on;\n"
            "\t\tregulator-always-on;\n"
            "\t};\n"
        ) + text[idx:]
        print("  [i] 加入 3.0V always-on VEMC 探针代理")

    host = "ufshci@11270000"
    text = set_prop(
        text,
        host,
        "compatible",
        'compatible = "mediatek,mt6873-ufshci", '
        '"mediatek,mt8183-ufshci";',
    )
    text = set_prop(
        text,
        host,
        "clocks",
        "clocks = <&atom_infracfg_ao 0x%02x>;"
        % INFRACFG_AO_UFS_CG,
    )
    text = set_prop(text, host, "clock-names", 'clock-names = "ufs";')
    text = set_prop(
        text,
        host,
        "freq-table-hz",
        "freq-table-hz = <0x00 0x00>;",
    )
    text = ensure_flag(text, host, "mediatek,ufs-disable-mcq")
    text = set_prop(text, host, "phys", "phys = <&atom_ufs_phy>;")
    text = set_prop(text, host, "vcc-supply", "vcc-supply = <&atom_ufs_vcc>;")
    for prop in (
        "vcc-fixed-regulator",
        "vcc-voltage",
        "vcc-voltage-plus",
        "mediatek,auto-hibern8-timer",
        "mediatek,spm-level",
        "mediatek,rpm-enable",
        "mediatek,rpm-autosuspend-delay",
        "mediatek,rpm-level",
        "mediatek,perf-crypto-vcore",
    ):
        text = del_prop(text, host, prop)

    phy = "ufs_mphy@11fa0000"
    text = set_prop(
        text,
        phy,
        "compatible",
        'compatible = "mediatek,mt6873-ufsphy", '
        '"mediatek,mt8183-ufsphy";',
    )
    text = set_prop(
        text,
        phy,
        "clocks",
        "clocks = <&atom_infracfg_ao 0x%02x>, "
        "<&atom_infracfg_ao 0x%02x>;"
        % (
            INFRACFG_AO_UNIPRO_SYSCLK_CG,
            INFRACFG_AO_UFS_MP_SAP_BCLK_CG,
        ),
    )
    text = set_prop(
        text,
        phy,
        "clock-names",
        'clock-names = "unipro", "mp";',
    )
    text = set_prop(text, phy, "#phy-cells", "#phy-cells = <0x00>;")
    return text


def validate_ufs_chain(text):
    host_name = "ufshci@11270000"
    s, e = node_span(text, host_name)
    host = text[s:e]
    required_host_props = (
        "compatible",
        "reg",
        "interrupts",
        "clocks",
        "clock-names",
        "freq-table-hz",
        "mediatek,ufs-disable-mcq",
        "phys",
        "vcc-supply",
    )
    for prop in required_host_props:
        require_prop(host, prop)

    expected_host = (
        r'^[ \t]*compatible\s*=\s*"mediatek,mt6873-ufshci",\s*'
        r'"mediatek,mt8183-ufshci";'
    )
    if not any(
        re.match(expected_host, line)
        for line in direct_node_lines(host)
    ):
        raise SystemExit("[FATAL] UFS host compatible fallback 未写入")
    if not any(
        re.match(
            r"^[ \t]*clocks\s*=\s*<&atom_infracfg_ao 0x53>;",
            line,
        )
        for line in direct_node_lines(host)
    ):
        raise SystemExit("[FATAL] UFS host 未只保留 UFS_CG")
    if not any(
        re.match(r"^[ \t]*phys\s*=\s*<&atom_ufs_phy>;", line)
        for line in direct_node_lines(host)
    ):
        raise SystemExit("[FATAL] UFS host 未引用 atom_ufs_phy")
    if not any(
        re.match(
            r"^[ \t]*vcc-supply\s*=\s*<&atom_ufs_vcc>;",
            line,
        )
        for line in direct_node_lines(host)
    ):
        raise SystemExit("[FATAL] UFS host 未引用 atom_ufs_vcc")
    if not has_direct_prop(host, "mediatek,ufs-disable-mcq"):
        raise SystemExit("[FATAL] UFS host 未启用 single-doorbell quirk")

    vendor_props = (
        "vcc-fixed-regulator",
        "vcc-voltage",
        "vcc-voltage-plus",
        "mediatek,auto-hibern8-timer",
        "mediatek,spm-level",
        "mediatek,rpm-enable",
        "mediatek,rpm-autosuspend-delay",
        "mediatek,rpm-level",
        "mediatek,perf-crypto-vcore",
    )
    for prop in vendor_props:
        if has_direct_prop(host, prop):
            raise SystemExit("[FATAL] UFS host 仍包含厂商私有属性 " + prop)

    phy_name = "ufs_mphy@11fa0000"
    s, e = node_span(text, phy_name)
    phy = text[s:e]
    for prop in (
        "compatible",
        "reg",
        "clocks",
        "clock-names",
        "#phy-cells",
    ):
        require_prop(phy, prop)
    expected_phy = (
        r'^[ \t]*compatible\s*=\s*"mediatek,mt6873-ufsphy",\s*'
        r'"mediatek,mt8183-ufsphy";'
    )
    if not any(
        re.match(expected_phy, line)
        for line in direct_node_lines(phy)
    ):
        raise SystemExit("[FATAL] UFS PHY compatible fallback 未写入")

    s, e = node_span(text, "regulator-ufs-vcc")
    fixed = text[s:e]
    required_fixed_props = (
        "compatible",
        "regulator-name",
        "regulator-min-microvolt",
        "regulator-max-microvolt",
        "regulator-boot-on",
        "regulator-always-on",
    )
    for prop in required_fixed_props:
        require_prop(fixed, prop)
    if not any(
        re.match(
            r'^[ \t]*compatible\s*=\s*"regulator-fixed";',
            line,
        )
        for line in direct_node_lines(fixed)
    ):
        raise SystemExit("[FATAL] atom_ufs_vcc 不是 fixed regulator")
    print(
        "  [ok] UFS host/PHY 最小资源、single-doorbell quirk "
        "与 fallback 注入断言通过"
    )


def inject_usb(text):
    text = inject_mt6359_vusb_container(text)
    text = add_label(text, "topckgen@10000000", "atom_topckgen")
    text = add_label(text, "apmixed@1000c000", "atom_apmixed")
    text = add_label(text, "infracfg_ao@10001000", "atom_infracfg_ao")
    text = add_label(text, "ldo_vusb", "atom_vusb")

    phy_node = "usb0phy@11e40000"
    s, e = node_span(text, phy_node)
    tphy = """\tatom_tphy: t-phy@11e40000 {
\t\tcompatible = "mediatek,mt6873-tphy", "mediatek,generic-tphy-v2";
\t\t#address-cells = <0x01>;
\t\t#size-cells = <0x01>;
\t\tranges = <0x00 0x00 0x11e40000 0x10000>;

\t\tatom_u2phy: usb-phy@0 {
\t\t\treg = <0x00 0x700>;
\t\t\tclocks = <&clk26m>;
\t\t\tclock-names = "ref";
\t\t\tmediatek,eye-src = <0x04>;
\t\t\tmediatek,eye-vrt = <0x02>;
\t\t\tmediatek,eye-term = <0x02>;
\t\t\tmediatek,intr = <0x1e>;
\t\t\tmediatek,discth = <0x07>;
\t\t\tmediatek,pre-emphasis = <0x01>;
\t\t\t#phy-cells = <0x01>;
\t\t};

\t\tatom_u3phy: usb-phy@700 {
\t\t\treg = <0x700 0x900>;
\t\t\tclocks = <&clk26m>;
\t\t\tclock-names = "ref";
\t\t\t#phy-cells = <0x01>;
\t\t};
\t};"""
    text = text[:s] + tphy + text[e:]
    text = set_prop(
        text,
        "__symbols__",
        "usb0phy",
        'usb0phy = "/t-phy@11e40000";',
    )

    mtu3 = "mtu3_0@11200000"
    text = set_prop(text, mtu3, "status", 'status = "disabled";')
    text = set_prop(
        text,
        mtu3,
        "phys",
        "phys = <&atom_u2phy 0x%02x>, <&atom_u3phy 0x%02x>;"
        % (PHY_TYPE_USB2, PHY_TYPE_USB3),
    )

    # The vendor usb3 node has no upstream driver and shares the same register
    # window as the host-only xHCI node. Keep it out of this test.
    text = set_prop(
        text,
        "usb3@11200000",
        "status",
        'status = "disabled";',
    )

    xhci = "usb_xhci@11200000"
    text = set_prop(
        text,
        xhci,
        "compatible",
        'compatible = "mediatek,mt6873-xhci", "mediatek,mtk-xhci";',
    )
    text = set_prop(
        text,
        xhci,
        "reg",
        "reg = <0x00 0x11200000 0x00 0x1000>,\n"
        "\t\t      <0x00 0x11203e00 0x00 0x100>;",
    )
    text = set_prop(
        text,
        xhci,
        "reg-names",
        'reg-names = "mac", "ippc";',
    )
    text = set_prop(
        text,
        xhci,
        "interrupt-names",
        'interrupt-names = "host";',
    )
    text = set_prop(
        text,
        xhci,
        "assigned-clocks",
        "assigned-clocks = <&atom_topckgen 0x%02x>, "
        "<&atom_topckgen 0x%02x>;"
        % (TOP_MUX_USB_TOP, TOP_MUX_SSUSB_XHCI),
    )
    text = set_prop(
        text,
        xhci,
        "assigned-clock-parents",
        "assigned-clock-parents = <&atom_topckgen 0x%02x>, "
        "<&atom_topckgen 0x%02x>;"
        % (TOP_UNIVPLL_D5_D4, TOP_UNIVPLL_D5_D4),
    )
    text = set_prop(
        text,
        xhci,
        "clocks",
        "clocks = <&atom_infracfg_ao 0x%02x>, "
        "<&atom_apmixed 0x%02x>,\n"
        "\t\t\t  <&clk26m>, <&clk26m>,\n"
        "\t\t\t  <&atom_infracfg_ao 0x%02x>;"
        % (
            INFRACFG_AO_SSUSB_CG,
            APMIXED_USBPLL,
            INFRACFG_AO_SSUSB_XHCI_CG,
        ),
    )
    text = set_prop(
        text,
        xhci,
        "clock-names",
        'clock-names = "sys_ck", "ref_ck", "mcu_ck", '
        '"dma_ck", "xhci_ck";',
    )
    text = set_prop(
        text,
        xhci,
        "phys",
        "phys = <&atom_u2phy 0x%02x>, <&atom_u3phy 0x%02x>;"
        % (PHY_TYPE_USB2, PHY_TYPE_USB3),
    )
    text = set_prop(
        text,
        xhci,
        "phy-names",
        'phy-names = "u2phy0", "u3phy0";',
    )
    text = set_prop(
        text,
        xhci,
        "vusb33-supply",
        "vusb33-supply = <&atom_vusb>;",
    )
    text = set_prop(text, xhci, "status", 'status = "okay";')
    return text


def validate_usb_chain(text):
    if "usb0phy@11e40000" in text:
        raise SystemExit("[FATAL] 厂商 USB PHY 节点未转换")

    phy_name = "t-phy@11e40000"
    s, e = node_span(text, phy_name)
    tphy = text[s:e]
    for prop in (
        "compatible",
        "#address-cells",
        "#size-cells",
        "ranges",
    ):
        require_prop(tphy, prop)
    if not any(
        re.match(
            r'^[ \t]*compatible\s*=\s*"mediatek,mt6873-tphy",\s*'
            r'"mediatek,generic-tphy-v2";',
            line,
        )
        for line in direct_node_lines(tphy)
    ):
        raise SystemExit("[FATAL] MT6873 TPHY fallback 未写入")
    for child in ("usb-phy@0", "usb-phy@700"):
        if child not in tphy:
            raise SystemExit("[FATAL] TPHY 缺少子节点 " + child)

    u2_s, u2_e = node_span(tphy, "usb-phy@0")
    u2 = tphy[u2_s:u2_e]
    expected_u2_props = {
        "mediatek,eye-src": "0x04",
        "mediatek,eye-vrt": "0x02",
        "mediatek,eye-term": "0x02",
        "mediatek,intr": "0x1e",
        "mediatek,discth": "0x07",
        "mediatek,pre-emphasis": "0x01",
    }
    for prop, value in expected_u2_props.items():
        expected = (
            r"^[ \t]*"
            + re.escape(prop)
            + r"\s*=\s*<"
            + re.escape(value)
            + r">;"
        )
        if not any(
            re.match(expected, line)
            for line in direct_node_lines(u2)
        ):
            raise SystemExit(
                "[FATAL] TPHY U2 调节属性错误或缺失: "
                + prop
                + "="
                + value
            )
    for prop in ("mediatek,force-mode",):
        if has_direct_prop(u2, prop):
            raise SystemExit(
                "[FATAL] TPHY U2 不应猜测未确认属性: " + prop
            )

    s, e = node_span(text, "usb_xhci@11200000")
    xhci = text[s:e]
    for prop in (
        "compatible",
        "reg",
        "reg-names",
        "interrupts",
        "interrupt-names",
        "assigned-clocks",
        "assigned-clock-parents",
        "clocks",
        "clock-names",
        "phys",
        "vusb33-supply",
        "status",
    ):
        require_prop(xhci, prop)
    expected = (
        r'^[ \t]*compatible\s*=\s*"mediatek,mt6873-xhci",\s*'
        r'"mediatek,mtk-xhci";'
    )
    if not any(re.match(expected, line) for line in direct_node_lines(xhci)):
        raise SystemExit("[FATAL] xHCI fallback 未写入")
    if "0x11203e00" not in xhci or "ippc" not in xhci:
        raise SystemExit("[FATAL] xHCI 未引用 IPPC")
    if not any(
        re.match(
            r'^[ \t]*phys\s*=\s*<&atom_u2phy 0x03>,\s*'
            r'<&atom_u3phy 0x04>;',
            line,
        )
        for line in direct_node_lines(xhci)
    ):
        raise SystemExit("[FATAL] xHCI USB2/USB3 PHY type 参数错误")
    for token in ("0x39", "0x0c", "0x56"):
        if token not in xhci:
            raise SystemExit("[FATAL] xHCI 时钟 ID 缺失 " + token)
    for token in ("0x2b", "0x2c", "0x60"):
        if token not in xhci:
            raise SystemExit("[FATAL] xHCI USB mux/父时钟 ID 缺失 " + token)
    if not any(
        re.match(
            r'^[ \t]*vusb33-supply\s*=\s*<&atom_vusb>;',
            line,
        )
        for line in direct_node_lines(xhci)
    ):
        raise SystemExit("[FATAL] xHCI 未连接 MT6359 VUSB 3.0V supply")
    if has_direct_prop(xhci, "vbus-supply"):
        raise SystemExit("[FATAL] host-only 测试不应把 VUSB 当成 OTG 5V VBUS")

    s, e = node_span(text, "mt6359-pmic")
    pmic = text[s:e]
    rs, re_ = node_span(pmic, "regulators")
    regulators = pmic[rs:re_]
    if "ldo_vusb" not in regulators:
        raise SystemExit("[FATAL] ldo_vusb 不在上游 regulators 容器中")
    vs, ve = node_span(regulators, "ldo_vusb")
    vusb = regulators[vs:ve]
    for prop in (
        "regulator-name",
        "regulator-min-microvolt",
        "regulator-max-microvolt",
    ):
        require_prop(vusb, prop)
    if has_direct_prop(vusb, "compatible"):
        raise SystemExit("[FATAL] MT6359 ldo_vusb 不应再声明 compatible")
    for value in ("0x2dc6c0",):
        if vusb.count(value) < 2:
            raise SystemExit("[FATAL] MT6359 ldo_vusb 的 3.0V 范围不完整")
    vs, ve = node_span(pmic, "mt6359regulator")
    vendor_container = pmic[vs:ve]
    if "ldo_vusb" in vendor_container:
        raise SystemExit("[FATAL] 旧 mt6359regulator 容器仍包含 ldo_vusb")

    s, e = node_span(text, "mtu3_0@11200000")
    mtu3 = text[s:e]
    if not any(
        re.match(r'^[ \t]*status\s*=\s*"disabled";', line)
        for line in direct_node_lines(mtu3)
    ):
        raise SystemExit("[FATAL] host-only 测试未禁用 mtu3")

    s, e = node_span(text, "__symbols__")
    symbols = text[s:e]
    if not any(
        re.match(
            r'^[ \t]*usb0phy\s*=\s*"/t-phy@11e40000";',
            line,
        )
        for line in direct_node_lines(symbols)
    ):
        raise SystemExit("[FATAL] __symbols__ 未更新 TPHY 路径")
    if (
        "/pwrap@10026000/mt6359-pmic/regulators/ldo_vusb" not in symbols
        or "/pwrap@10026000/mt6359-pmic/mt6359regulator/ldo_vusb"
        in symbols
    ):
        raise SystemExit("[FATAL] __symbols__ 的 VUSB 路径未更新")
    print("  [ok] host-only xHCI、TPHY V2 与 USB 时钟链注入断言通过")


def inject_usb_device_mode(text):
    xhci = "usb_xhci@11200000"
    text = set_prop(text, xhci, "status", 'status = "disabled";')

    mtu3 = "mtu3_0@11200000"
    # The vendor 0x3000 MAC range ends inside the separately described IPPC
    # range at 0x11203e00. The upstream MT8183 MTU3 node uses 0x2e00, which is
    # both large enough for the register map and exclusive with IPPC.
    text = set_prop(
        text,
        mtu3,
        "reg",
        "reg = <0x00 0x11201000 0x00 0x2e00 "
        "0x00 0x11203e00 0x00 0x100>;",
    )
    text = set_prop(
        text,
        mtu3,
        "compatible",
        'compatible = "mediatek,mt6873-mtu3", "mediatek,mtu3";',
    )
    text = set_prop(text, mtu3, "interrupt-names",
                    'interrupt-names = "device";')
    text = set_prop(
        text,
        mtu3,
        "clocks",
        "clocks = <&atom_infracfg_ao 0x%02x>, "
        "<&atom_infracfg_ao 0x%02x>;"
        % (INFRACFG_AO_SSUSB_CG, INFRACFG_AO_SSUSB_XHCI_CG),
    )
    text = set_prop(text, mtu3, "clock-names",
                    'clock-names = "sys_ck", "ref_ck";')
    text = set_prop(
        text,
        mtu3,
        "phys",
        "phys = <&atom_u2phy 0x%02x>, <&atom_u3phy 0x%02x>;"
        % (PHY_TYPE_USB2, PHY_TYPE_USB3),
    )
    text = set_prop(text, mtu3, "vusb33-supply",
                    "vusb33-supply = <&atom_vusb>;")
    text = set_prop(text, mtu3, "dr_mode", 'dr_mode = "peripheral";')
    # v30 asked for super-speed-plus. The generic MTU3 driver then enabled
    # USB3_EN without issuing the USB2 SOFT_CONN that pulls up D+. This target
    # still lacks a validated Type-C SuperSpeed mux, so isolate the USB2 path.
    text = set_prop(
        text,
        mtu3,
        "maximum-speed",
        'maximum-speed = "high-speed";',
    )
    text = set_prop(text, mtu3, "status", 'status = "okay";')
    for prop in ("phy-cells", "phy-names", "extcon", "vbus-supply"):
        text = del_prop(text, mtu3, prop)
    text = inject_mtu3_usbc_reverse_pinctrl(text)
    return text


def inject_mtu3_usbc_reverse_pinctrl(text):
    if re.search(r"^\s*atom_mtu3_usbc_reverse_pins:", text, re.M):
        raise SystemExit(
            "[FATAL] 已存在 atom_mtu3_usbc_reverse_pins，拒绝覆盖现有引脚组"
        )

    s, e = node_span(text, "pinctrl")
    close = text.rfind("};", s, e)
    if close < 0:
        raise SystemExit("[FATAL] 找不到 pinctrl 节点结尾")

    # Vendor atom DTS reverse orientation:
    #   GPIO111 = switch_sel2, high
    #   GPIO113 = redriver C1, high
    #   GPIO112 = redriver C2, high-Z
    # MTK paris implements input-schmitt-enable by programming direction to
    # input, unlike input-enable which only controls the input buffer.
    group = (
        "\n\t\tatom_mtu3_usbc_reverse_pins: mainline-mtu3-usbc-reverse-pins {\n"
        "\t\t\tpins-switch-sel {\n"
        "\t\t\t\tpinmux = <0x%04x 0x%04x>;\n"
        "\t\t\t\toutput-high;\n"
        "\t\t\t};\n"
        "\t\t\tpins-c2-highz {\n"
        "\t\t\t\tpinmux = <0x%04x>;\n"
        "\t\t\t\tinput-schmitt-enable;\n"
        "\t\t\t\tbias-disable;\n"
        "\t\t\t};\n"
        "\t\t};\n"
        % (
            PINMUX_GPIO111_GPIO,
            PINMUX_GPIO113_GPIO,
            PINMUX_GPIO112_GPIO,
        )
    )
    text = text[:close] + group + text[close:]

    mtu3 = "mtu3_0@11200000"
    text = set_prop(
        text,
        mtu3,
        "pinctrl-names",
        'pinctrl-names = "default";',
    )
    text = set_prop(
        text,
        mtu3,
        "pinctrl-0",
        "pinctrl-0 = <&atom_mtu3_usbc_reverse_pins>;",
    )
    print("  [i] 加入 MTU3 USB-C reverse switch/redriver GPIO111/112/113")
    return text


def validate_usb_device_chain(text):
    s, e = node_span(text, "usb_xhci@11200000")
    xhci = text[s:e]
    if not any(
        re.match(r'^[ \t]*status\s*=\s*"disabled";', line)
        for line in direct_node_lines(xhci)
    ):
        raise SystemExit("[FATAL] peripheral-only 测试未禁用 xHCI")

    s, e = node_span(text, "mtu3_0@11200000")
    mtu3 = text[s:e]
    for prop in (
        "compatible",
        "reg",
        "reg-names",
        "interrupts",
        "interrupt-names",
        "clocks",
        "clock-names",
        "phys",
        "vusb33-supply",
        "dr_mode",
        "maximum-speed",
        "pinctrl-names",
        "pinctrl-0",
        "status",
    ):
        require_prop(mtu3, prop)
    expected = (
        r'^[ \t]*compatible\s*=\s*"mediatek,mt6873-mtu3",\s*'
        r'"mediatek,mtu3";'
    )
    if not any(re.match(expected, line) for line in direct_node_lines(mtu3)):
        raise SystemExit("[FATAL] MTU3 generic fallback 未写入")
    if not any(
        re.match(r'^[ \t]*dr_mode\s*=\s*"peripheral";', line)
        for line in direct_node_lines(mtu3)
    ):
        raise SystemExit("[FATAL] MTU3 未切换为 peripheral-only")
    if not any(
        re.match(r'^[ \t]*maximum-speed\s*=\s*"high-speed";', line)
        for line in direct_node_lines(mtu3)
    ):
        raise SystemExit(
            "[FATAL] MTU3 尚未限制到 high-speed，SuperSpeed 路径不会拉起 USB2 D+"
        )
    if not any(
        re.match(
            r'^[ \t]*reg\s*=\s*<0x00 0x11201000 0x00 0x2e00\s+'
            r'0x00 0x11203e00 0x00 0x100>;',
            line,
        )
        for line in direct_node_lines(mtu3)
    ):
        raise SystemExit("[FATAL] MTU3 MAC/IPPC 资源仍重叠或格式错误")
    if not any(
        re.match(
            r'^[ \t]*phys\s*=\s*<&atom_u2phy 0x03>,\s*'
            r'<&atom_u3phy 0x04>;',
            line,
        )
        for line in direct_node_lines(mtu3)
    ):
        raise SystemExit("[FATAL] MTU3 USB2/USB3 PHY type 参数错误")
    for token in ("0x39", "0x56"):
        if token not in mtu3:
            raise SystemExit("[FATAL] MTU3 时钟 ID 缺失 " + token)
    for forbidden in ("extcon", "usb-role-switch", "phy-cells", "phy-names"):
        if has_direct_prop(mtu3, forbidden):
            raise SystemExit("[FATAL] MTU3 peripheral-only 不应包含 " + forbidden)
    if not any(
        re.match(
            r'^[ \t]*pinctrl-names\s*=\s*"default";',
            line,
        )
        for line in direct_node_lines(mtu3)
    ):
        raise SystemExit("[FATAL] MTU3 未引用 USB-C reverse pinctrl 状态")
    if not any(
        re.match(
            r'^[ \t]*pinctrl-0\s*=\s*'
            r'<&atom_mtu3_usbc_reverse_pins>;',
            line,
        )
        for line in direct_node_lines(mtu3)
    ):
        raise SystemExit("[FATAL] MTU3 USB-C reverse pinctrl phandle 错误")

    ps, pe = node_span(text, "mainline-mtu3-usbc-reverse-pins")
    pins_text = text[ps:pe]
    expected_pinconf = (
        r"pinmux\s*=\s*<0x6f00\s+0x7100>;\s*"
        r"output-high;\s*\};\s*"
        r"pins-c2-highz\s*\{\s*"
        r"pinmux\s*=\s*<0x7000>;\s*"
        r"input-schmitt-enable;\s*"
        r"bias-disable;"
    )
    if not re.search(expected_pinconf, pins_text, re.S):
        raise SystemExit(
            "[FATAL] USB-C reverse 引脚未配置为 GPIO111/113 high、GPIO112 high-Z"
        )
    print(
        "  [ok] MTU3 peripheral-only high-speed、xHCI 禁用、IPPC 独占与 "
        "USB-C reverse GPIO 注入断言通过"
    )


def inject_mt6360_pinctrl(text):
    if re.search(r"^\s*atom_i2c5_pins:", text, re.M):
        raise SystemExit("[FATAL] 已存在 atom_i2c5_pins，拒绝覆盖现有引脚组")

    s, e = node_span(text, "pinctrl")
    close = text.rfind("};", s, e)
    if close < 0:
        raise SystemExit("[FATAL] 找不到 pinctrl 节点结尾")
    group = (
        "\n\t\tatom_i2c5_pins: mainline-i2c5-pins {\n"
        "\t\t\tpins-bus {\n"
        "\t\t\t\tpinmux = <0x%04x 0x%04x>;\n"
        "\t\t\t};\n"
        "\t\t};\n"
        % (PINMUX_GPIO202_SCL5, PINMUX_GPIO203_SDA5)
    )
    text = text[:close] + group + text[close:]

    node = "i2c5@11e00000"
    text = set_prop(
        text,
        node,
        "pinctrl-names",
        'pinctrl-names = "default";',
    )
    text = set_prop(
        text,
        node,
        "pinctrl-0",
        "pinctrl-0 = <&atom_i2c5_pins>;",
    )
    print("  [i] 加入 GPIO202/203 的 SCL5/SDA5 pinmux")
    return text


def inject_mt6360(text):
    if not re.search(r"^[ \t]*(?:[A-Za-z0-9_-]+:\s*)?ulposc\s*\{", text, re.M):
        idx = text.rstrip().rfind("};")
        if idx < 0:
            raise SystemExit("[FATAL] 找不到根节点结尾")
        text = text[:idx] + (
            "\n\tulposc: ulposc {\n"
            "\t\tcompatible = \"fixed-clock\";\n"
            "\t\t#clock-cells = <0x00>;\n"
            "\t\tclock-frequency = <260000000>;\n"
            "\t};\n"
        ) + text[idx:]
        print("  [i] 加入 ulposc 固定时钟（260MHz，AXI mux 父时钟之一）")

    text = inject_mt6360_pinctrl(text)

    text = add_label(text, "imp_iic_wrap_w@11e01000", "atom_imp_iic_wrap_w")
    text = set_prop(
        text,
        "imp_iic_wrap_w@11e01000",
        "compatible",
        'compatible = "mediatek,mt6873-imp_iic_wrap_w";',
    )
    text = set_prop(
        text,
        "imp_iic_wrap_w@11e01000",
        "#clock-cells",
        "#clock-cells = <0x01>;",
    )
    text = set_prop(
        text,
        "imp_iic_wrap_w@11e01000",
        "status",
        'status = "okay";',
    )

    node = "i2c5@11e00000"
    text = set_prop(
        text,
        node,
        "compatible",
        'compatible = "mediatek,mt6873-i2c", '
        '"mediatek,mt8192-i2c";',
    )
    text = set_prop(
        text,
        node,
        "clocks",
        "clocks = <&atom_imp_iic_wrap_w 0x%02x>, "
        "<&atom_infracfg_ao 0x%02x>;"
        % (CLK_IMP_IIC_WRAP_W_AP_I2C5_CG_RO, CLK_INFRA_AO_AP_DMA_CG),
    )
    text = set_prop(
        text,
        node,
        "clock-names",
        'clock-names = "main", "dma";',
    )
    text = set_prop(text, node, "clock-div", "clock-div = <0x03>;")
    text = set_prop(text, node, "#address-cells", "#address-cells = <0x01>;")
    text = set_prop(text, node, "#size-cells", "#size-cells = <0x00>;")
    text = set_prop(text, node, "status", 'status = "okay";')
    for prop in (
        "id",
        "scl-gpio-id",
        "sda-gpio-id",
        "gpio_start",
        "mem_len",
        "eh_cfg",
        "pu_cfg",
        "rsel_cfg",
        "aed",
    ):
        text = del_prop(text, node, prop)

    s, e = node_span(text, node)
    if re.search(r"^[ \t]*pmic@34\s*\{", text[s:e], re.M):
        raise SystemExit("[FATAL] I2C5 中已有 pmic@34，拒绝覆盖现有节点")

    close = text.rfind("};", s, e)
    if close < 0:
        raise SystemExit("[FATAL] 找不到 I2C5 节点结尾")
    mt6360 = """

		atom_mt6360: pmic@34 {
			compatible = "mediatek,mt6360";
			reg = <0x34>;
			wakeup-source;
			interrupts-extended = <&atom_pio 0x18 0x%02x>;
			interrupt-names = "IRQB";
			interrupt-controller;
			#interrupt-cells = <0x01>;

			charger {
				compatible = "mediatek,mt6360-chg";

				usb-otg-vbus-regulator {
					regulator-name = "usb-otg-vbus";
					regulator-min-microvolt = <4425000>;
					regulator-max-microvolt = <5825000>;
				};
			};

			tcpc {
				compatible = "mediatek,mt6360-tcpc";
				interrupts-extended = <&atom_pio 0x%02x 0x%02x>;
				interrupt-names = "PD_IRQB";

				connector {
					compatible = "usb-c-connector";
					label = "USB-C";
					data-role = "dual";
					power-role = "dual";
					try-power-role = "sink";
					source-pdos = <0x19096>;
					sink-pdos = <0x1912c>;
					op-sink-microwatt = <15000000>;
				};
			};
		};
	""" % (
        IRQ_TYPE_EDGE_FALLING,
        MT6360_PD_IRQ_GPIO,
        IRQ_TYPE_EDGE_FALLING,
    )
    text = text[:close] + mt6360 + text[close:]
    return text


def validate_mt6360_chain(text):
    s, e = node_span(text, "imp_iic_wrap_w@11e01000")
    imp = text[s:e]
    if not any(
        re.match(
            r'^[ \t]*compatible\s*=\s*'
            r'"mediatek,mt6873-imp_iic_wrap_w";',
            line,
        )
        for line in direct_node_lines(imp)
    ):
        raise SystemExit("[FATAL] IMP_IIC_WRAP_W compatible 未归一化")
    require_prop(imp, "#clock-cells")

    s, e = node_span(text, "i2c5@11e00000")
    i2c = text[s:e]
    for prop in (
        "compatible",
        "reg",
        "interrupts",
        "clocks",
        "clock-names",
        "clock-div",
        "pinctrl-names",
        "pinctrl-0",
        "#address-cells",
        "#size-cells",
        "status",
    ):
        require_prop(i2c, prop)
    if not any(
        re.match(
            r'^[ \t]*compatible\s*=\s*"mediatek,mt6873-i2c",\s*'
            r'"mediatek,mt8192-i2c";',
            line,
        )
        for line in direct_node_lines(i2c)
    ):
        raise SystemExit("[FATAL] I2C5 compatible fallback 未写入")
    if not any(
        re.match(
            r'^[ \t]*clocks\s*=\s*<&atom_imp_iic_wrap_w 0x01>,\s*'
            r'<&atom_infracfg_ao 0x81>;',
            line,
        )
        for line in direct_node_lines(i2c)
    ):
        raise SystemExit("[FATAL] I2C5 main/dma 时钟引用错误")
    if not any(
        re.match(r'^[ \t]*clock-div\s*=\s*<0x03>;', line)
        for line in direct_node_lines(i2c)
    ):
        raise SystemExit("[FATAL] I2C5 clock-div 不等于厂商值 3")
    if not any(
        re.match(r'^[ \t]*pinctrl-0\s*=\s*<&atom_i2c5_pins>;', line)
        for line in direct_node_lines(i2c)
    ):
        raise SystemExit("[FATAL] I2C5 未引用 GPIO202/203 引脚组")

    s, e = node_span(text, "mainline-i2c5-pins")
    pins = text[s:e]
    if not re.search(
        r"pinmux\s*=\s*<0xca01\s+0xcb01>;",
        pins,
    ):
        raise SystemExit("[FATAL] I2C5 pinmux 不是厂商 SCL5/SDA5 功能 1")

    s, e = node_span(text, "pmic@34")
    pmic = text[s:e]
    for prop in (
        "compatible",
        "reg",
        "wakeup-source",
        "interrupts-extended",
        "interrupt-names",
        "interrupt-controller",
        "#interrupt-cells",
    ):
        require_prop(pmic, prop)
    if not any(
        re.match(
            r'^[ \t]*interrupts-extended\s*=\s*'
            r'<&atom_pio 0x18 0x02>;',
            line,
        )
        for line in direct_node_lines(pmic)
    ):
        raise SystemExit("[FATAL] MT6360 IRQB 未配置为 GPIO24 下降沿")
    if not re.search(
        r"usb-otg-vbus-regulator\s*\{.*?"
        r'regulator-name\s*=\s*"usb-otg-vbus";.*?'
        r"regulator-min-microvolt\s*=\s*<4425000>;.*?"
        r"regulator-max-microvolt\s*=\s*<5825000>;",
        pmic,
        re.S,
    ):
        raise SystemExit("[FATAL] MT6360 charger OTG regulator 缺少绑定示例约束")

    s, e = node_span(text, "tcpc")
    tcpc = text[s:e]
    if not any(
        re.match(
            r'^[ \t]*interrupts-extended\s*=\s*'
            r'<&atom_pio 0x19 0x02>;',
            line,
        )
        for line in direct_node_lines(tcpc)
    ):
        raise SystemExit("[FATAL] MT6360 TCPC 未连接原厂 GPIO25 下降沿 IRQ")
    if any(
        re.match(r'^[ \t]*interrupts\s*=\s*<0x40>;', line)
        for line in direct_node_lines(tcpc)
    ):
        raise SystemExit("[FATAL] MT6360 TCPC 仍误连内部 USBID IRQ 64")

    s, e = node_span(tcpc, "connector")
    connector = tcpc[s:e]
    for prop in (
        "compatible",
        "label",
        "data-role",
        "power-role",
        "try-power-role",
        "source-pdos",
        "sink-pdos",
        "op-sink-microwatt",
    ):
        require_prop(connector, prop)
    for expected in (
        r'compatible\s*=\s*"usb-c-connector";',
        r'label\s*=\s*"USB-C";',
        r'data-role\s*=\s*"dual";',
        r'power-role\s*=\s*"dual";',
        r'try-power-role\s*=\s*"sink";',
        r"source-pdos\s*=\s*<0x19096>;",
        r"sink-pdos\s*=\s*<0x1912c>;",
        r"op-sink-microwatt\s*=\s*<15000000>;",
    ):
        if not any(
            re.match(r"^[ \t]*" + expected, line)
            for line in direct_node_lines(connector)
        ):
            raise SystemExit(
                "[FATAL] MT6360 Type-C connector 属性不符合原厂证据: "
                + expected
            )

    s, e = node_span(text, "ulposc")
    ulposc = text[s:e]
    if not any(
        re.match(r'^[ \t]*clock-frequency\s*=\s*<260000000>;', line)
        for line in direct_node_lines(ulposc)
    ):
        raise SystemExit("[FATAL] ulposc 固定时钟频率不是 260MHz")
    print("  [ok] I2C5 pinmux/时钟链、MT6360 MFD、charger 与 TCPC 注入断言通过")


def inject(src, dst, stage):
    t = open(src, encoding="utf-8", errors="replace").read()

    if stage != "none" and "clk-26m" not in t:
        idx = t.rstrip().rfind("};")
        if idx < 0:
            raise SystemExit("[FATAL] 找不到根节点结尾")
        t = t[:idx] + (
            "\n\tclk26m: clk-26m {\n"
            "\t\tcompatible = \"fixed-clock\";\n"
            "\t\t#clock-cells = <0x00>;\n"
            "\t\tclock-frequency = <0x18cba80>;\n"
            "\t};\n"
        ) + t[idx:]
        print("  [i] 加入 clk26m 固定时钟（26MHz，根节点末尾）")

    if stage == "fit":
        # 只测一个变量：树的大小。加 clk26m(+72B) 的同时删掉 UART 的 dmas/dma-names(-86B)，
        # 让总大小不超过原厂树，验证「LK 是不是对 DT 大小/字节数敏感」。
        for node in ("serial@11002000", "serial@11003000"):
            t = del_prop(t, node, "dmas")
            t = del_prop(t, node, "dma-names")

    if stage in (
        "pmic",
        "uart-pmic",
        "uart-pmic-ufs",
        "uart-pmic-ufs-usb",
        "uart-pmic-ufs-usb-device-i2c5-mt6360",
        "i2c5-mt6360",
        "uart-pmic-i2c5-mt6360",
        "uart-pmic-ufs-usb-i2c5-mt6360",
    ):
        t = inject_pinctrl(t)
        t = inject_pmic(t)
        validate_pmic_chain(t)

    if stage in (
        "uart",
        "uart-pmic",
        "uart-pmic-ufs",
        "uart-pmic-ufs-usb",
        "uart-pmic-ufs-usb-device-i2c5-mt6360",
        "uart-pmic-i2c5-mt6360",
        "uart-pmic-ufs-usb-i2c5-mt6360",
        "storage",
        "both",
    ):
        for node in ("serial@11002000", "serial@11003000"):
            t = set_prop(t, node, "clocks", "clocks = <&clk26m>, <&clk26m>;")
            t = set_prop(t, node, "clock-names", 'clock-names = "baud", "bus";')
            t = set_prop(t, node, "status", 'status = "okay";')

    if stage in ("storage", "both"):
        node = "msdc@11f60000"
        t = set_prop(t, node, "compatible",
                     'compatible = "mediatek,mt8183-mmc", "mediatek,msdc";')
        t = set_prop(t, node, "clocks", "clocks = <&clk26m>, <&clk26m>, <&clk26m>;")
        t = set_prop(t, node, "clock-names",
                     'clock-names = "source", "hclk", "bus_clk";')
        t = del_prop(t, node, "vmmc-supply")
        t = del_prop(t, node, "vcore-supply")

    if stage in (
        "ufs",
        "uart-pmic-ufs",
        "uart-pmic-ufs-usb",
        "uart-pmic-ufs-usb-device-i2c5-mt6360",
        "uart-pmic-ufs-usb-i2c5-mt6360",
    ):
        t = inject_ufs(t)
        validate_ufs_chain(t)

    if stage in (
        "usb",
        "uart-pmic-ufs-usb",
        "uart-pmic-ufs-usb-device-i2c5-mt6360",
        "uart-pmic-ufs-usb-i2c5-mt6360",
    ):
        t = inject_usb(t)
        validate_usb_chain(t)
        if stage == "uart-pmic-ufs-usb-device-i2c5-mt6360":
            t = inject_usb_device_mode(t)
            validate_usb_device_chain(t)

    if stage in (
        "i2c5-mt6360",
        "uart-pmic-i2c5-mt6360",
        "uart-pmic-ufs-usb-device-i2c5-mt6360",
        "uart-pmic-ufs-usb-i2c5-mt6360",
    ):
        t = inject_mt6360(t)
        validate_mt6360_chain(t)

    open(dst, "w", encoding="utf-8").write(t)
    print("  [ok] %s (%d 字节)" % (dst, len(t)))


def mkdtbtable(fdt_path, out_path):
    fdt = open(fdt_path, "rb").read()
    if fdt[:4] != b"\xd0\x0d\xfe\xed":
        raise SystemExit("[FATAL] 不是 FDT: " + fdt_path)
    total = 64 + len(fdt)
    # Android dt_table uses big-endian fields. The magic bytes are d7 b7 ab 1e.
    hdr = struct.pack(">IIIIIIII", 0xD7B7AB1E, total, 32, 32, 1, 32, 2048, 0)
    ent = struct.pack(">IIIIIIII", len(fdt), 64, 0, 0, 0, 0, 0, 0)
    open(out_path, "wb").write(hdr + ent + fdt)
    print("  [ok] dt_table %s (%d 字节, payload %d)" % (out_path, total, len(fdt)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--workdir", default="dtwork")
    ap.add_argument(
        "--stage",
        default="uart",
        choices=[
            "none",
            "node",
            "fit",
            "uart",
            "pmic",
            "uart-pmic",
            "ufs",
            "uart-pmic-ufs",
            "usb",
            "uart-pmic-ufs-usb",
            "uart-pmic-ufs-usb-device-i2c5-mt6360",
            "i2c5-mt6360",
            "uart-pmic-i2c5-mt6360",
            "uart-pmic-ufs-usb-i2c5-mt6360",
            "storage",
            "both",
        ],
    )
    a = ap.parse_args()

    os.makedirs(a.workdir, exist_ok=True)
    base_dts = os.path.join(a.workdir, "base.dts")
    patched = os.path.join(a.workdir, "injected.dts")
    out_dtb = os.path.join(a.workdir, "injected.dtb")
    out_tab = os.path.join(a.workdir, "injected-table.bin")

    run(["dtc", "-I", "dtb", "-O", "dts", "-o", base_dts, a.base])
    print("[1/4] 反编译 OK: %s" % base_dts)
    inject(base_dts, patched, a.stage)
    run(["dtc", "-I", "dts", "-O", "dtb", "-o", out_dtb, patched])
    print("[3/4] 重编 OK: %s (%d 字节)" % (out_dtb, os.path.getsize(out_dtb)))
    mkdtbtable(out_dtb, out_tab)
    blob = open(out_dtb, "rb").read()
    if b"__symbols__" not in blob:
        raise SystemExit("[FATAL] 丢了 __symbols__，LK 的 overlay 会失败")
    print("[4/4] __symbols__ 保留 OK；stage=%s" % a.stage)


if __name__ == "__main__":
    main()
