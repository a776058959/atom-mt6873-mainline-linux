#!/usr/bin/env python3
"""patch-wmt-bringup.py — 6873 WiFi bring-up 用的两处内核容错补丁。

用法: python3 patch-wmt-bringup.py <kernel 根目录>

背景（真机日志，2026-10-22）：
  opfunc_pwr_on -> wmt_core_stp_init -> p_ic_ops->sw_init  下发 connsys patch 时
  命令缓冲区被前一条 srh_patch 占住，返回 -6；紧接着 STP_CONF 也失败 =>
  整个上电回滚 => WIFI func on 恒失败(-3) => /dev/wmtWifi 写入 EIO、永远没有 wlan0。

6873 的 WiFi 数据面是 AXI/WFDMA、固件由 wlan 驱动自己下载，所以 bring-up 阶段
把这两步降级为"报错但继续"，让流程走到 WIFI func on -> opfunc_wlan_probe。

两处改动都是"只加容错、不改逻辑"：
  1) wmt_core_stp_init(): sw_init 失败后不再 return -10
  2) wmt_core_stp_init(): STP_CONF 失败后不再向上返回
"""
import sys
import os

REL = os.path.join("drivers", "misc", "mediatek", "connectivity",
                   "common", "common_main", "core", "wmt_core.c")

OLD1 = ('\t\tWMT_ERR_FUNC("gMtkWmtCtx.p_ic_ops->sw_init fail:%d\\n", iRet);\n'
        "\t\treturn -10;")
NEW1 = ('\t\tWMT_ERR_FUNC("gMtkWmtCtx.p_ic_ops->sw_init fail:%d (p2-bringup: tolerated)\\n", iRet);')

OLD2 = ("\tctrlPa2 = 1;\n"
        "\tiRet = wmt_core_ctrl(WMT_CTRL_STP_CONF, &ctrlPa1, &ctrlPa2);\n"
        "\treturn iRet;")
NEW2 = ("\tctrlPa2 = 1;\n"
        "\tiRet = wmt_core_ctrl(WMT_CTRL_STP_CONF, &ctrlPa1, &ctrlPa2);\n"
        "\t/* p2-bringup: STP 配置失败不再让整个上电失败 */\n"
        "\tif (iRet)\n"
        '\t\tWMT_ERR_FUNC("p2-bringup: stp conf fail %d (tolerated)\\n", iRet);\n'
        "\tiRet = 0;\n"
        "\treturn iRet;")


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    path = os.path.join(root, REL)
    if not os.path.isfile(path):
        sys.exit("[FATAL] 找不到 %s" % path)
    src = open(path, encoding="utf-8", errors="surrogateescape").read()

    n1 = src.count(OLD1)
    print("  [1] sw_init 失败点匹配数 = %d（期望 1）" % n1)
    if n1 == 1:
        src = src.replace(OLD1, NEW1)

    n2 = src.count(OLD2)
    print("  [2] STP_CONF 返回点匹配数 = %d（期望 1）" % n2)
    if n2 == 1:
        src = src.replace(OLD2, NEW2)

    if n1 != 1 or n2 != 1:
        sys.exit("[FATAL] 补丁锚点不匹配，上游可能改过代码 —— 拒绝半打补丁")

    open(path, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("[ok] WMT bring-up 容错补丁已应用")


if __name__ == "__main__":
    main()
