// SPDX-License-Identifier: GPL-2.0
/*
 * MediaTek MT6873 (Dimensity 820) / MT6875 platform setup.
 *
 * LK hands over to this payload already on EL2 with the display fully running:
 * the panel (s6e8fc01) is in DSI video mode, the OVL layers are enabled and the
 * framebuffer is reserved across the handover.  That makes the LCD the cheapest
 * liveness probe available, and unlike the UART it needs no host-side tooling.
 *
 * The bytes below paint colour bands into LK's framebuffer.  Nothing here
 * touches a clock, a PHY, a power domain or the driver model, so the paint
 * either lands or it does not -- and either answer is useful.
 */

#include <clk.h>
#include <dm.h>
#include <fdtdec.h>
#include <ram.h>
#include <asm/arch/misc.h>
#include <asm/armv8/mmu.h>
#include <asm/sections.h>
#include <asm/system.h>
#include <dm/uclass.h>
#include <linux/io.h>
#include <linux/types.h>
#include <linux/sizes.h>

DECLARE_GLOBAL_DATA_PTR;

/* Defined further down; used by the early ram_top probe. */
void atom_mark(int slot, u32 colour);
void atom_print(int line, const char *tag, u64 value);
void atom_logbuf(const char *tag, u64 value);

/*
 * ramoops-backed log.
 *
 * LK owns expdb and only its own LK_LOG_STORE writes there, so U-Boot output
 * never lands in it -- a dump of the whole 20 MiB partition after a boot shows
 * no "[atom]" or "DRAM:" anywhere.  There is no UART header either, so until
 * now the panel was the only channel and it can only show "how far", never a
 * value.
 *
 * LK passes the ramoops window on the kernel command line:
 *
 *   ramoops.mem_address=0x4d010000 ramoops.mem_size=0xe0000
 *   ramoops.pmsg_size=0x10000 ramoops.console_size=0x40000
 *
 * and /sys/fs/pstore/console-ramoops is plain text from offset 0 (verified:
 * the file starts with "[    0.000000] -(0)[0:swapper/0]...", no pstore
 * header).  So writing text into that window from U-Boot gives a real log
 * channel: boot back into Android and read it with
 *
 *   su -c 'cat /sys/fs/pstore/console-ramoops'
 *
 * The writer targets the tail of the console area, far from where the kernel
 * ring buffer is currently appending, and prefixes every line with "UBOOT|"
 * so its output is trivial to grep out of the kernel noise.
 */
#define ATOM_RAMOOPS_BASE	0x4D010000UL
#define ATOM_CONSOLE_OFF	0x10000UL	/* console area starts after pmsg */
#define ATOM_CONSOLE_SIZE	0x40000UL
#define ATOM_LOG_MARGIN		0x1000UL	/* stay clear of the very end */

static char *atom_log_ptr;

static void atom_log_putc(char c)
{
	if (!atom_log_ptr)
		atom_log_ptr = (char *)(ATOM_RAMOOPS_BASE + ATOM_CONSOLE_OFF +
					ATOM_CONSOLE_SIZE - ATOM_LOG_MARGIN);
	*atom_log_ptr++ = c;
}

static void atom_log_puts(const char *s)
{
	while (*s)
		atom_log_putc(*s++);
}

static void atom_log_hex(u64 v)
{
	static const char digits[] = "0123456789abcdef";
	char buf[16];
	int n = 0, i;

	if (!v) {
		atom_log_putc('0');
		return;
	}

	atom_log_putc('0');
	atom_log_putc('x');

	while (v) {
		buf[n++] = digits[v & 0xf];
		v >>= 4;
	}
	for (i = n - 1; i >= 0; i--)
		atom_log_putc(buf[i]);
}

/* One log line: "UBOOT|<tag> <value>\n" */
void atom_log(const char *tag, u64 value)
{
	atom_log_puts("UBOOT|");
	atom_log_puts(tag);
	atom_log_putc(' ');
	atom_log_hex(value);
	atom_log_putc('\r');
	atom_log_putc('\n');
}

/*
 * Do NOT clamp gd->ram_top here.
 *
 * setup_reloc() computes gd->reloc_off = gd->relocaddr - CONFIG_TEXT_BASE in
 * unsigned arithmetic.  CONFIG_TEXT_BASE is 0x4c000000, so capping ram_top at
 * 0x46000000 put relocaddr at 0x45b80000 -- below TEXT_BASE -- and reloc_off
 * underflowed to a huge value.  jump_to_copy() then copied the image to a
 * garbage address, which is exactly where the board died: the probe at slot 5
 * appeared and board_init never did.
 *
 * There was nothing to protect against anyway.  LK's data all sits below
 * 0x4d400000:
 *
 *   kernel    0x40080000 + 124 MiB
 *   ramdisk   0x47c80000 +  64 MiB
 *   FDT       0x4bc80000 + 512 KiB
 *   boottag   0x4d300000 +   1 MiB
 *
 * while the decoded top is the end of the first memory bank, roughly 1.8 GiB
 * higher.  U-Boot relocates far above LK's window on its own.
 *
 * The marker stays so this stage remains observable.
 */
/* eBGRA8888 in little-endian memory is 0xAARRGGBB through a 32-bit write. */
#define ATOM_COL_RED		0xFFFF0000
#define ATOM_COL_GREEN		0xFF00FF00
#define ATOM_COL_BLUE		0xFF0000FF
#define ATOM_COL_WHITE		0xFFFFFFFF
#define ATOM_COL_BLACK		0xFF000000
#define ATOM_COL_CYAN		0xFF00FFFF
#define ATOM_COL_YELLOW		0xFFFFFF00
#define ATOM_COL_MAGENTA	0xFFFF00FF
#define ATOM_COL_ORANGE		0xFFFF8000

/*
 * Two more probes for the stretch between relocation_return and board_init_r.
 *
 * Neither touches gd: atom_mark() writes to the compile-time framebuffer
 * address only, so they stay valid across the BSS clear that wipes gd's
 * neighbours.
 *
 *   atom_bringup_vbar()     c_runtime_cpu_setup returned (vbar_el2 written)
 *   atom_bringup_bssdone()  the BSS clear finished, board_init_r is next
 */
void atom_bringup_vbar(void)
{
	atom_mark(12, ATOM_COL_YELLOW);
}

void atom_bringup_bssdone(void)
{
	atom_mark(13, ATOM_COL_MAGENTA);
}

/*
 * Called from crt0_64.S at relocation_return, i.e. after relocate_code() has
 * copied the image and applied the .rela.dyn fixups, and after the return
 * address was patched to point into the relocated copy.
 *
 * This is the last point before c_runtime_cpu_setup() and the BSS clear, so a
 * marker here proves the relocation itself completed.  If it never appears
 * while clear_bss (slot 10) does, the failure is inside relocate_code().
 */
void atom_reloc_done(void)
{
	atom_mark(11, ATOM_COL_CYAN);
	atom_print(10, "relocdone", (u64)gd->relocaddr);
	atom_print(11, "gdnew", (u64)(ulong)gd);
}

/*
 * Reserve headroom above the relocation point.
 *
 * U-Boot reserves mon_len + malloc + stack + tlb upward from relocaddr, so
 * returning ram_top unchanged pushed the malloc pool past the end of the
 * declared memory.  Measured on the device: ram_top = 0xc0000000 and
 * reloc_off = 0x73f8b000 put relocaddr at 0xbff8b000, only 468 KiB below the
 * top, so the pool began at 0xc03f6480 -- 4.1 MiB beyond the last declared
 * byte at 0xbfffffff.  init_sequence_f never touches that area, which is why
 * every probe up to clear_bss printed fine; the first malloc in board_r
 * (initr_of_live, initr_dm) faulted and board_init never ran.
 *
 * 8 MiB is comfortable: 439 KiB image + 4 MiB malloc + 64 KiB stack +
 * 12 KiB tlb is 4.5 MiB.
 */
#define ATOM_RAM_TOP_RESERVE	(8 * 1024 * 1024)

phys_addr_t board_get_usable_ram_top(phys_size_t total_size)
{
	phys_addr_t top = gd->ram_top - ATOM_RAM_TOP_RESERVE;

	atom_mark(5, ATOM_COL_ORANGE);
	atom_print(2, "top", (u64)gd->ram_top);
	atom_print(3, "base", (u64)gd->ram_base);
	atom_print(4, "size", (u64)gd->ram_size);

	return top;
}

/*
 * Display, as reported by LK in its own log:
 *
 *   [LK_DDP/OVL]ovl1, layer=0, en=1, addr=0x7ae10000, pitch=4352,
 *                fmt=eBGRA8888, dst(0, 0, 1080, 2400)
 *   mblock_reserve-R start: 0x7ae10000, sz: 0x1df0000 map:1 name:framebuffer
 *
 * The pitch is 4352 bytes, not 1080*4 = 4320: the stride is padded to 1088
 * pixels.  Using 4320 would skew the image, so the padded value is what the
 * paint below uses.
 */
#define ATOM_FB_ADDR		0x7AE10000UL
#define ATOM_FB_PITCH		4352
#define ATOM_FB_WIDTH		1080
#define ATOM_FB_HEIGHT		2400

/*
 * Stage markers, in execution order along init_sequence_f and init_sequence_r:
 *
 *   slot 0  green    board_early_init_f      (board_f.c, before relocation)
 *   slot 1  cyan     board_postclk_init      (board_f.c, after timer_init)
 *   slot 2  yellow   EVT_MISC_INIT_F spy     (board_f.c, near dram_init)
 *   slot 3  white    board_init              (board_r.c:636, after relocation)
 *   slot 4  magenta  board_early_init_r      (board_r.c:668)
 *
 * Note board_init runs before board_early_init_r, so the white marker appears
 * first once relocation has succeeded.
 */

/*
 * Paint one horizontal band.  Only the visible 1080 pixels of each padded
 * 4352-byte line are touched, and the row cursor follows the real pitch.
 *
 * writel() is used rather than a 32-bit memset: U-Boot has no memset32(), and
 * the framebuffer must be written through the same accessor the video drivers
 * use so the store ordering stays sane.
 */
static void atom_fb_band(int y_start, int y_end, u32 colour)
{
	int y, x;

	for (y = y_start; y < y_end; y++) {
		void __iomem *line = (void __iomem *)(ATOM_FB_ADDR +
						      (ulong)y * ATOM_FB_PITCH);

		for (x = 0; x < ATOM_FB_WIDTH; x++)
			writel(colour, line + x * 4);
	}
}


/*
 * Progress markers.  Each board hook paints its own slot once reached, so a
 * hang leaves the last reached stage visible on the panel and no serial port
 * or host tooling is needed to read the result.
 *
 * Slots are 90 px apart and 60 px tall -- the earlier 50 px spacing made two
 * adjacent markers look like one long bar, which cost a round trip.
 *
 * The slot number is chosen so the markers appear in execution order; see the
 * table in atom_mark_slot() below.  Exported (no static) so
 * board/mediatek/mt6873 can call it after relocation.
 */

/*
 * On-screen text.
 *
 * expdb is LK-exclusive (a full 20 MiB dump after a boot holds no "[atom]",
 * "uboot alive" or "DRAM:"), the ramoops console area gets overwritten by the
 * kernel ring buffer on every boot (tried it: the file grew to 264929 bytes
 * and held zero UBOOT lines), and there is no UART header.  So the panel
 * renders text and prints real values instead of marker colours.
 *
 * Full 8x8 uppercase font.  Lowercase input is folded to uppercase by
 * atom_font_lookup(), so every diagnostic label renders -- the old 21-glyph
 * table had no p/h/y/g/etc. and those labels came out blank.
 */
static const u8 atom_font8[][8] = {
	{ 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 }, /* space */
	{ 0x00, 0x00, 0x00, 0x7e, 0x00, 0x00, 0x00, 0x00 }, /* - */
	{ 0x00, 0x00, 0x00, 0x00, 0x00, 0x18, 0x18, 0x00 }, /* . */
	{ 0x3c, 0x66, 0x6e, 0x76, 0x66, 0x66, 0x3c, 0x00 }, /* 0 */
	{ 0x18, 0x38, 0x18, 0x18, 0x18, 0x18, 0x7e, 0x00 }, /* 1 */
	{ 0x3c, 0x66, 0x06, 0x0c, 0x18, 0x30, 0x7e, 0x00 }, /* 2 */
	{ 0x3c, 0x66, 0x06, 0x1c, 0x06, 0x66, 0x3c, 0x00 }, /* 3 */
	{ 0x0c, 0x1c, 0x3c, 0x6c, 0x7e, 0x0c, 0x0c, 0x00 }, /* 4 */
	{ 0x7e, 0x60, 0x7c, 0x06, 0x06, 0x66, 0x3c, 0x00 }, /* 5 */
	{ 0x1c, 0x30, 0x60, 0x7c, 0x66, 0x66, 0x3c, 0x00 }, /* 6 */
	{ 0x7e, 0x66, 0x0c, 0x18, 0x18, 0x18, 0x18, 0x00 }, /* 7 */
	{ 0x3c, 0x66, 0x66, 0x3c, 0x66, 0x66, 0x3c, 0x00 }, /* 8 */
	{ 0x3c, 0x66, 0x66, 0x3e, 0x06, 0x0c, 0x38, 0x00 }, /* 9 */
	{ 0x00, 0x00, 0x7e, 0x00, 0x7e, 0x00, 0x00, 0x00 }, /* = */
	{ 0x18, 0x3c, 0x66, 0x66, 0x7e, 0x66, 0x66, 0x00 }, /* A */
	{ 0x7c, 0x66, 0x66, 0x7c, 0x66, 0x66, 0x7c, 0x00 }, /* B */
	{ 0x3c, 0x66, 0x60, 0x60, 0x60, 0x66, 0x3c, 0x00 }, /* C */
	{ 0x78, 0x6c, 0x66, 0x66, 0x66, 0x6c, 0x78, 0x00 }, /* D */
	{ 0x7e, 0x60, 0x60, 0x7c, 0x60, 0x60, 0x7e, 0x00 }, /* E */
	{ 0x7e, 0x60, 0x60, 0x7c, 0x60, 0x60, 0x60, 0x00 }, /* F */
	{ 0x3c, 0x66, 0x60, 0x6e, 0x66, 0x66, 0x3e, 0x00 }, /* G */
	{ 0x66, 0x66, 0x66, 0x7e, 0x66, 0x66, 0x66, 0x00 }, /* H */
	{ 0x7e, 0x18, 0x18, 0x18, 0x18, 0x18, 0x7e, 0x00 }, /* I */
	{ 0x06, 0x06, 0x06, 0x06, 0x66, 0x66, 0x3c, 0x00 }, /* J */
	{ 0x66, 0x6c, 0x78, 0x70, 0x78, 0x6c, 0x66, 0x00 }, /* K */
	{ 0x60, 0x60, 0x60, 0x60, 0x60, 0x60, 0x7e, 0x00 }, /* L */
	{ 0x66, 0x7e, 0x7e, 0x7e, 0x66, 0x66, 0x66, 0x00 }, /* M */
	{ 0x66, 0x76, 0x7e, 0x7e, 0x6e, 0x66, 0x66, 0x00 }, /* N */
	{ 0x3c, 0x66, 0x66, 0x66, 0x66, 0x66, 0x3c, 0x00 }, /* O */
	{ 0x7c, 0x66, 0x66, 0x7c, 0x60, 0x60, 0x60, 0x00 }, /* P */
	{ 0x3c, 0x66, 0x66, 0x66, 0x76, 0x6c, 0x36, 0x00 }, /* Q */
	{ 0x7c, 0x66, 0x66, 0x7c, 0x70, 0x6c, 0x66, 0x00 }, /* R */
	{ 0x3e, 0x60, 0x60, 0x3c, 0x06, 0x06, 0x7c, 0x00 }, /* S */
	{ 0x7e, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x00 }, /* T */
	{ 0x66, 0x66, 0x66, 0x66, 0x66, 0x66, 0x3c, 0x00 }, /* U */
	{ 0x66, 0x66, 0x66, 0x66, 0x66, 0x3c, 0x18, 0x00 }, /* V */
	{ 0x66, 0x66, 0x66, 0x7e, 0x7e, 0x7e, 0x66, 0x00 }, /* W */
	{ 0x66, 0x66, 0x3c, 0x18, 0x3c, 0x66, 0x66, 0x00 }, /* X */
	{ 0x66, 0x66, 0x3c, 0x18, 0x18, 0x18, 0x18, 0x00 }, /* Y */
	{ 0x7e, 0x06, 0x0c, 0x18, 0x30, 0x60, 0x7e, 0x00 }, /* Z */
};

static const char atom_font_idx[] = " -.0123456789=ABCDEFGHIJKLMNOPQRSTUVWXYZ";

#define ATOM_GLYPH_SCALE	4
#define ATOM_GLYPH_W		(8 * ATOM_GLYPH_SCALE)

static int atom_font_lookup(char c)
{
	int i;

	if (c >= 'a' && c <= 'z')
		c -= 'a' - 'A';
	for (i = 0; atom_font_idx[i]; i++)
		if (atom_font_idx[i] == c)
			return i;
	return 0;
}

static void atom_glyph(int x0, int y0, char c, u32 colour)
{
	const u8 *bits = atom_font8[atom_font_lookup(c)];
	int row, col, dy, dx;

	for (row = 0; row < 8; row++) {
		u8 mask = bits[row];

		if (!mask)
			continue;
		for (col = 0; col < 8; col++) {
			if (!(mask & (0x80 >> col)))
				continue;
			for (dy = 0; dy < ATOM_GLYPH_SCALE; dy++) {
				void __iomem *line =
					(void __iomem *)(ATOM_FB_ADDR +
					(ulong)(y0 + row * ATOM_GLYPH_SCALE + dy) *
					ATOM_FB_PITCH);

				for (dx = 0; dx < ATOM_GLYPH_SCALE; dx++)
					writel(colour, line +
					       (x0 + col * ATOM_GLYPH_SCALE + dx) * 4);
			}
		}
	}
}

/*
 * Single-number progress display.
 *
 * Called from the global INITCALL macro with the source line of each initcall.
 * Shows one big decimal number in the middle of the panel, overwriting the
 * previous one, so the user only has to report a single number.  The number is
 * the source line in board_f.c (4 digits, init_sequence_f) or board_r.c
 * (3 digits, initcall_run_r), giving an exact mapping to the initcall that hung.
 *
 * Reads no gd and uses no malloc -- safe in every initcall, before and after
 * relocation.  Only writes to the compile-time framebuffer address.
 */
#define ATOM_STEP_SCALE	10
#define ATOM_STEP_W	(8 * ATOM_STEP_SCALE)
#define ATOM_STEP_H	(8 * ATOM_STEP_SCALE)

/* draw one glyph at an arbitrary scale (atom_glyph is fixed at 4) */
static void atom_glyph_big(int x0, int y0, char c, int scale, u32 colour)
{
	const u8 *bits = atom_font8[atom_font_lookup(c)];
	int row, col, dy, dx;

	for (row = 0; row < 8; row++) {
		u8 mask = bits[row];

		if (!mask)
			continue;
		for (col = 0; col < 8; col++) {
			if (!(mask & (0x80 >> col)))
				continue;
			for (dy = 0; dy < scale; dy++) {
				void __iomem *line =
					(void __iomem *)(ATOM_FB_ADDR +
					(ulong)(y0 + row * scale + dy) * ATOM_FB_PITCH);
				for (dx = 0; dx < scale; dx++)
					writel(colour, line + (x0 + col * scale + dx) * 4);
			}
		}
	}
}

void atom_step(int line)
{
	char buf[8];
	int n = 0, i;
	int x, total_w;
	int y = 900;
	int v = line;

	/* clear a wide black strip for the digits */
	for (i = 0; i < 4; i++) {
		int yy;
		for (yy = y; yy < y + ATOM_STEP_H; yy++) {
			void __iomem *l = (void __iomem *)(ATOM_FB_ADDR +
						(ulong)yy * ATOM_FB_PITCH);
			int xx;
			for (xx = 100; xx < 980; xx++)
				writel(ATOM_COL_BLACK, l + xx * 4);
		}
	}

	if (v == 0) {
		buf[n++] = '0';
	} else {
		while (v) {
			buf[n++] = '0' + (v % 10);
			v /= 10;
		}
	}
	/* reverse into display order */
	total_w = n * ATOM_STEP_W;
	x = 540 - total_w / 2;
	for (i = n - 1; i >= 0; i--) {
		atom_glyph_big(x, y, buf[i], ATOM_STEP_SCALE, ATOM_COL_GREEN);
		x += ATOM_STEP_W;
	}
}



/*
 * Shared DRAM log buffer.
 *
 * This is the buffer every stage on this platform writes to, which is why
 * expdb contains preloader, LK, GenieZone (EL2) and early-kernel output
 * interleaved:
 *
 *   LK_LOG_STORE: dram pl/lk log buff mapping start addr = 0x7ffbf000,
 *                 size = 0x40000
 *   LK_LOG_STORE: sram buff header 0x11df00, current log header 0x11df34,
 *                 sig 0xcdab3412, buff_size 0x40000,
 *                 pl log size 0xad11@0x400, lk log size 0x0@0x400
 *
 * So the header lives at offset 0 and the preloader log starts at 0x400.
 * Writing from 0x30000 keeps clear of both, and the whole 256 KiB window is
 * flushed to expdb afterwards, so "UBOOT|..." lines become readable with
 *
 *   dd if=/dev/block/by-name/expdb ... ; grep UBOOT
 *
 * The panel still renders the same values (atom_print), so a hang shows up
 * on screen immediately and the numbers are also recoverable from expdb.
 */
#define ATOM_LOGBUF_BASE	0x7FFBF000UL
#define ATOM_LOGBUF_SIZE	0x40000UL
#define ATOM_LOGBUF_OFF		0xB200UL

static char *atom_buf_ptr;

static void atom_buf_putc(char c)
{
	if (!atom_buf_ptr)
		atom_buf_ptr = (char *)(ATOM_LOGBUF_BASE + ATOM_LOGBUF_OFF);
	if ((ulong)atom_buf_ptr < ATOM_LOGBUF_BASE + ATOM_LOGBUF_SIZE)
		*atom_buf_ptr++ = c;
}

static void atom_buf_puts(const char *s)
{
	while (*s)
		atom_buf_putc(*s++);
}

static void atom_buf_hex(u64 v)
{
	static const char digits[] = "0123456789abcdef";
	char tmp[16];
	int n = 0, i;

	atom_buf_putc('0');
	atom_buf_putc('x');
	if (!v) {
		atom_buf_putc('0');
		return;
	}
	while (v) {
		tmp[n++] = digits[v & 0xf];
		v >>= 4;
	}
	for (i = n - 1; i >= 0; i--)
		atom_buf_putc(tmp[i]);
}

/* Log "UBOOT|<tag> = 0x<hex>" to the shared buffer. */
void atom_logbuf(const char *tag, u64 value)
{
	atom_buf_puts("UBOOT|");
	atom_buf_puts(tag);
	atom_buf_puts(" = ");
	atom_buf_hex(value);
	atom_buf_putc('\n');
}

/*
 * Print "<tag> = 0x<hex>" on one screen line.  Lines start at y=1000, below
 * the marker column, so markers and values are both readable.
 */
void atom_print(int line, const char *tag, u64 value)
{
	static const char digits[] = "0123456789ABCDEF";
	int x = 40;
	int y = 1000 + line * 40;
	char buf[16];
	int n = 0, i;

	while (*tag) {
		atom_glyph(x, y, *tag++, ATOM_COL_YELLOW);
		x += ATOM_GLYPH_W;
	}

	atom_glyph(x, y, '=', ATOM_COL_YELLOW);
	x += ATOM_GLYPH_W;
	atom_glyph(x, y, '0', ATOM_COL_YELLOW);
	x += ATOM_GLYPH_W;
	atom_glyph(x, y, 'x', ATOM_COL_YELLOW);
	x += ATOM_GLYPH_W;

	if (!value) {
		atom_glyph(x, y, '0', ATOM_COL_WHITE);
		return;
	}

	while (value) {
		buf[n++] = digits[value & 0xf];
		value >>= 4;
	}
	for (i = n - 1; i >= 0; i--) {
		atom_glyph(x, y, buf[i], ATOM_COL_WHITE);
		x += ATOM_GLYPH_W;
	}
}

/*
 * Progress markers.  Each board hook paints its own slot once reached, so a
 * hang leaves the last reached stage visible on the panel and no serial port
 * or host tooling is needed to read the result.
 *
 * Blocks are 400x80 at 100 px spacing: the earlier 200x60 blocks at 90 px were
 * hard to tell apart from the red background band, which cost a round trip.
 * The background is now solid black (see board_early_init_f) so any colour
 * stands out.
 *
 * Exported (no static) so board/mediatek/mt6873 can call it after relocation.
 */
void atom_mark(int slot, u32 colour)
{
	/* colour blocks disabled per user request; diagnostics are text only */
}

/*
 * Runs from init_sequence_f before any driver model device exists.
 *
 * Filling the panel black proves the framebuffer is still live after LK's
 * handover and that this hook actually executes.  The colour bands that used
 * to live here already proved the pitch, the channel order and the full height,
 * so they are gone; a flat black canvas makes every later marker obvious.
 */
int board_early_init_f(void)
{
	atom_fb_band(0, ATOM_FB_HEIGHT, ATOM_COL_BLACK);

	/* Slot 0: this hook ran.  Everything below is later in the sequence. */
	atom_mark(0, ATOM_COL_GREEN);
	atom_print(0, "gd", (u64)(ulong)gd);
	atom_logbuf("gd", (u64)(ulong)gd);
	atom_log("early_f gd", (u64)(ulong)gd);

	return 0;
}

/*
 * Called from init_sequence_f right after timer_init and before env_init, so a
 * cyan marker means timing is up and the failure is in env/serial/console.
 */
int board_postclk_init(void)
{
	atom_mark(1, ATOM_COL_CYAN);
	atom_print(1, "top", (u64)gd->ram_top);
	atom_logbuf("top", (u64)gd->ram_top);
	atom_log("postclk", (u64)gd->ram_top);

	return 0;
}

int dram_init(void)
{
	int ret = fdtdec_setup_mem_size_base();

	/*
	 * Slot 3 (white) if the memory node decoded, slot 4 (magenta) if it
	 * did not.  Without this the only symptom of a bad /memory node is a
	 * silent hang further down.
	 */
	atom_mark(ret ? 4 : 3, ret ? ATOM_COL_MAGENTA : ATOM_COL_WHITE);
	atom_print(5, "dram", (u64)(s64)ret);
	atom_logbuf("dram", (u64)(s64)ret);
	atom_log("dram_ret", (u64)(s64)ret);

	return ret;
}

void reset_cpu(void)
{
	psci_system_reset();
}

int print_cpuinfo(void)
{
	printf("CPU:   MediaTek MT6873\n");
	return 0;
}
