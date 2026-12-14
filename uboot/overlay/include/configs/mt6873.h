/* SPDX-License-Identifier: GPL-2.0+ */
/*
 * Configuration for MT6873 / MT6875 (atom) based boards
 */

#ifndef __MT6873_H
#define __MT6873_H

#include <linux/sizes.h>

/*
 * AP UART0 is the debug and console port, and the device tree describes it at
 * 0x11002000 fed from clk26m.  Note that the mt8183 header points COM1 at
 * 0x11005200, a different instance, so that value must not be copied here.
 */
#define CFG_SYS_NS16550_COM1		0x11002000
#define CFG_SYS_NS16550_CLK		26000000

/* Environment settings */
#include <config_distro_bootcmd.h>

/*
 * There is no SD slot wired on this board and the eMMC controller is unused;
 * keep the distro boot scan on the UFS/LUN path only.
 */
#define BOOT_TARGET_DEVICES(func) \
	func(MMC, mmc, 0)

/*
 * No UART header is exposed on this phone, so the CDC-ACM gadget is the only
 * reachable console.  f_acm.c registers a stdio device named "usbacm"
 * (common/stdio.c:342 calls drv_usbacm_init) and CONFIG_SYS_CONSOLE_IS_IN_ENV
 * makes stdio follow these variables instead of the build-time default.
 * "serial" stays in the list so a debug build with a UART attached still
 * shows output.
 */
#define CFG_EXTRA_ENV_SETTINGS \
	"scriptaddr=0x40000000\0" \
	"stdin=usbacm,serial\0" \
	"stdout=usbacm,serial\0" \
	"stderr=usbacm,serial\0" \
	BOOTENV

#endif
