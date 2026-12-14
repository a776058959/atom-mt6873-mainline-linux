// SPDX-License-Identifier: GPL-2.0
/*
 * Redmi 10X 5G (codename atom) board setup.
 *
 * The panel is the only reliable output channel on this board: there is no
 * UART header and no host tooling that survives the handover.  The slot
 * markers painted here continue the sequence started in
 * arch/arm/mach-mediatek/mt6873/init.c.
 *
 * Full sequence, in execution order, as seen on the panel top to bottom:
 *
 *   slot 0  green    board_early_init_f      board_f.c:963
 *   slot 1  cyan     board_postclk_init      board_f.c:974
 *   slot 2  yellow   EVT_MISC_INIT_F spy     board_f.c:997
 *   slot 3  white    dram_init ok            board_f.c:1003
 *   slot 4  magenta  dram_init FAILED        same place, error path
 *   slot 5  blue     board_get_usable_ram_top board_f.c:378
 *   slot 6  white    board_init              board_r.c:636, post-relocation
 *   slot 7  magenta  board_early_init_r      board_r.c:668
 *
 * USB, storage and clocks stay disabled: each would be another way to hang
 * before its own marker is painted.
 */

#include <dm.h>
#include <clk.h>
#include <generic-phy.h>
#include <dm/read.h>
#include <dm/uclass.h>
#include <dm/uclass-internal.h>
#include <dm/device-internal.h>
#include <event.h>

DECLARE_GLOBAL_DATA_PTR;

#define ATOM_COL_WHITE		0xFFFFFFFF
#define ATOM_COL_YELLOW		0xFFFFFF00
#define ATOM_COL_MAGENTA	0xFFFF00FF
#define ATOM_COL_CYAN		0xFF00FFFF
#define ATOM_COL_BLUE		0xFF0000FF
#define ATOM_COL_GREEN		0xFF00FF00
#define ATOM_COL_RED		0xFFFF0000
#define ATOM_COL_ORANGE		0xFFFF8000

/* Implemented in arch/arm/mach-mediatek/mt6873/init.c */
void atom_mark(int slot, u32 colour);
void atom_print(int line, const char *tag, u64 value);

/*
 * Fires from INITCALL_EVT(EVT_MISC_INIT_F) in init_sequence_f, which sits just
 * before dram_init.  A yellow marker therefore means RAM setup is about to be
 * attempted, and the next marker tells whether it worked.
 *
 * EVENT_SPY_SIMPLE takes a no-argument callback (struct evspy_info_simple);
 * the (ctx, ev) form belongs to EVENT_SPY_FULL.
 */
static int atom_misc_init_f(void)
{
	atom_mark(2, ATOM_COL_YELLOW);
	return 0;
}
EVENT_SPY_SIMPLE(EVT_MISC_INIT_F, atom_misc_init_f);

/*
 * Three probes for the tail of init_sequence_f.
 *
 * All six lines currently on the panel come from that sequence (the blue
 * marker is inside setup_ram_config), so nothing proves the relocation was
 * ever reached.  These weak functions sit at the interesting points and are
 * overridden here purely to paint a marker -- each keeps the original
 * behaviour, which is "return 0" in both cases.
 */

/* Runs from setup_dest_addr(), right after setup_ram_config. */
int arch_setup_dest_addr(void)
{
	atom_mark(9, ATOM_COL_BLUE);
	atom_print(8, "dest", (u64)gd->relocaddr);

	return 0;
}

/*
 * Reached after setup_reloc(), so gd->reloc_off is already computed.  ARM64
 * clears .bss from crt0_64.S after relocate_code(), so the weak version here
 * has always been a no-op and staying a no-op is safe.
 */
int clear_bss(void)
{
	atom_mark(10, ATOM_COL_GREEN);
	atom_print(9, "reloff", (u64)gd->reloc_off);

	return 0;
}


/*
 * Fires from drivers/core/root.c once dm_init_and_scan() has finished, i.e.
 * inside initr_dm() and before dm_autoprobe() runs.  board_init sits after
 * initr_dm in init_sequence_r, so this marker separates "scan hung" from
 * "autoprobe hung" -- the two halves of initr_dm.
 */
static int atom_dm_post_init_r(void)
{
	atom_mark(8, ATOM_COL_CYAN);
	atom_print(6, "dm scan", 1);
	return 0;
}
EVENT_SPY_SIMPLE(EVT_DM_POST_INIT_R, atom_dm_post_init_r);

int board_init(void)
{
	/*
	 * board_r runs after the payload copied itself into RAM.  A marker here
	 * means the whole of init_sequence_f, including the relocation,
	 * completed and any later silence is a driver problem.
	 */
	atom_mark(6, ATOM_COL_WHITE);
	atom_print(7, "boardinit", 1);

	return 0;
}

int board_early_init_r(void)
{
	struct udevice *udc = NULL;
	struct udevice *phy = NULL;
	int uret, pret;

	/* Confirms board_r progressed past board_init. */
	atom_mark(7, ATOM_COL_MAGENTA);

	/*
	 * CDC-ACM console diagnostics.
	 *
	 * f_acm's acm_stdio_start() only runs when stdout selects usbacm, and it
	 * needs a UDC from UCLASS_USB_GADGET_GENERIC.  mtu3_peripheral is bound
	 * at runtime by device_bind_driver() from the usb node, so a failed
	 * probe there leaves the class empty and the gadget silent.
	 *
	 * Printed here (not atom_step) because atom_step is overwritten by
	 * run_main_loop later.
	 *   ucls  return of uclass_first_device(UCLASS_USB_GADGET_GENERIC)
	 *   phy   return of uclass_first_device(UCLASS_PHY)
	 */
	uret = uclass_first_device_err(UCLASS_USB_GADGET_GENERIC, &udc);
	pret = uclass_first_device_err(UCLASS_PHY, &phy);
	atom_print(13, "ucls", (u64)(s64)uret);
	atom_print(14, "phy", (u64)(s64)pret);

	/*
	 * Split the -ENODEV: uclass_first_device_err() returns device_probe()'s
	 * error too, so "class empty" and "device present but probe failed"
	 * look identical.  uclass_find_first_device() never probes, so:
	 *
	 *   nop   uclass_get_device_by_name(UCLASS_NOP, "usb@11201000")
	 *           -> mtu3_probe(); if nonzero the parent failed and
	 *              mtu3_glue_bind() never bound the peripheral child
	 *   find  uclass_find_first_device(UCLASS_USB_GADGET_GENERIC) (no probe)
	 *   dev   1 when that device exists, 0 when the class is empty
	 *   prb   device_probe() on it, only when dev == 1
	 */
	{
		struct udevice *nopdev = NULL;
		struct clk_bulk clks;
		struct phy_bulk phys;
		void *ippc;
		int fret, cret, pret;

		/*
		 * uclass_get_device_by_name() probes as a side effect, so its
		 * -19 could be "not bound" OR "mtu3_probe failed".  Use the
		 * non-probing find instead: 0 + nopdev means bound.
		 */
		fret = uclass_find_device_by_name(UCLASS_NOP,
						  "usb@11201000", &nopdev);
		atom_print(15, "sbnd", fret ? (u64)(s64)fret : (nopdev ? 1 : 0));

		if (nopdev) {
			/* step 1 of mtu3_probe: clk_get_bulk() */
			cret = clk_get_bulk(nopdev, &clks);
			atom_print(16, "clkbulk", (u64)(s64)cret);
			atom_print(17, "clkcnt", clks.count);

			/* step 2: dev_remap_addr_name("ippc") */
			ippc = dev_remap_addr_name(nopdev, "ippc");
			atom_print(18, "ippc", ippc ? 1 : 0);

			/* step 3: generic_phy_get_bulk() */
			pret = generic_phy_get_bulk(nopdev, &phys);
			atom_print(19, "phybulk", (u64)(s64)pret);
			atom_print(20, "phycnt", phys.count);
		}

		/* no probe: NULL means the peripheral child was never bound */
		udc = uclass_try_first_device(UCLASS_USB_GADGET_GENERIC);
		atom_print(21, "dev", udc ? 1 : 0);

		/*
		 * Read the MTU3 IPPC power/status registers directly.
		 *
		 * mtu3_device_enable() ends in ssusb_check_clocks(), which
		 * polls PW_STS1 for SYS125_RST_B_STS | REF_RST_B_STS |
		 * SYSPLL_STABLE and then PW_STS2 for U2_MAC_SYS_RST_B_STS.
		 * Those bits are set by the IPPC/MAC clocks actually running,
		 * so they tell us whether the bootloader already configured
		 * them.  U-Boot has no MT6873 clock driver, so it cannot.
		 *
		 *   STS1  PW_STS1  @ ippc + 0x10
		 *   STS2  PW_STS2  @ ippc + 0x14
		 *   CTRL2 PW_CTRL2 @ ippc + 0x08  (bit0 = DEV_PDN)
		 *   CAP   DEV_CAP  @ ippc + 0x28
		 *   VERS  TRUNK_VERS @ ippc + 0x00
		 */
		{
			volatile u32 *ippc = (volatile u32 *)0x11203e00;

			atom_print(22, "vers", ippc[0x00 / 4]);
			atom_print(23, "cap", ippc[0x28 / 4]);
			atom_print(24, "ctrl2", ippc[0x08 / 4]);
			atom_print(25, "sts1", ippc[0x10 / 4]);
			atom_print(26, "sts2", ippc[0x14 / 4]);
		}
	}

	return 0;
}
