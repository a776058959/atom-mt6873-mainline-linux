/*
 * wmt_wifi_up.c — 触发 MediaTek 连通性子系统的 built-in 模式初始化
 *
 * 背景：驱动以 built-in 方式编进内核时，wmtWifi(adaptor) 与 gen4m 都没有
 * module_init，全部初始化只挂在 /dev/wmtdetect 的 IOCTL 上（Android 侧由
 * wmt_loader 触发）。本工具做的就是那一步。
 *
 * 编译：aarch64-linux-gnu-gcc -O2 -static -o wmt_wifi_up wmt_wifi_up.c
 * 顺序：GET_CHIP_ID → MODULE_CLEANUP → DO_MODULE_INIT
 *       → /dev/stpwmt：先 SET_STP_MODE(默认 0x24=FM_COMM|STP_SDIO)
 *         再按 type 灌 rom patch 表
 *       → write("1") /dev/wmtWifi → 轮询 /sys/class/net/wlan0
 *   必须先 cleanup：开机时 sdio_detect 已用 "mtk_sdio_client" 这个名字注册了
 *   检测驱动，hif_sdio 再用同名注册会 -EBUSY；cleanup 就是 sdio_detect_exit()，
 *   把名字空出来（Android 侧 wmt_loader 也做这一步）。
 *   必须灌 patch 表：表为空时 wmt_ctrl 会退化成给用户态发 "srh_rom_patch"
 *   并等 6 秒回执，Arch 上没有 wmt_loader 必然超时，func_on 失败。
 * 用法：./wmt_wifi_up [--chipid N] [--hif N] [--no-cleanup] [--no-patch]
 *       [--no-power] [--force]          (N 支持 0x 前缀)
 *   --hif N：低 4 位 STP 模式 + 高 4 位 FM 模式，范围 0..255，
 *            默认 0x24 = (FM_COMM<<4)|STP_SDIO。STP 取值见 wmt_dev.h：
 *            1=UART_FULL 2=UART_MAND 3=BTIF_FULL 4=SDIO；FM 段见 wmt_core.h：
 *            1=I2C 2=COMM。这颗芯片连通性走 SDIO，所以是 4 不是 3；
 *            单传 3/4（FM 段为 0）会被内核按 -2 拒。
 *   --force：跳过"wmtWifi 节点是否存在"的判定，无条件做 patch 表和上电。
 * 退出：0 = wlan0 出现
 *       1 = stpwmt 阶段失败（开不了 /dev/stpwmt、SET_STP_MODE 被拒、
 *           或一个 patch type 都没设上）
 *       2 = 上电写入失败（开不了 /dev/wmtWifi 或 write 没写进去）
 *       3 = 其他（wmtdetect 打不开、wmtWifi 节点不存在、wlan0 没出现、参数错）
 *
 * ioctl 定义取自
 * drivers/misc/mediatek/connectivity/common/common_detect/wmt_detect.h 与
 * drivers/misc/mediatek/connectivity/common/core/wmt_dev.h
 */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

#define WMT_DETECT_DEV "/dev/wmtdetect"
#define DEFAULT_CHIP_ID 0x6873UL

#define WMT_DETECT_IOC_MAGIC 'w'
/* 注意：nr=0 是 GET_CHIP_ID，nr=3 是 GET_SOC_CHIP_ID，别搞混 */
#define COMBO_IOCTL_GET_CHIP_ID _IOR(WMT_DETECT_IOC_MAGIC, 0, int)
#define COMBO_IOCTL_DO_MODULE_INIT _IOR(WMT_DETECT_IOC_MAGIC, 4, int)
#define COMBO_IOCTL_MODULE_CLEANUP _IOR(WMT_DETECT_IOC_MAGIC, 5, int)

#define STPWMT_DEV "/dev/stpwmt"
#define WMTWIFI_DEV "/dev/wmtWifi"
#define WMTWIFI_SYS "/sys/class/wmtWifi"
#define FW_DIR "/lib/firmware"

#define WMT_IOCTL_MAGIC 0xa0
/* 内核拿的是 char* 指针，aarch64 下 sizeof(char*)=8 ⇒ 0x4008a01f */
#define WMT_IOCTL_SET_ROM_PATCH_INFO _IOW(WMT_IOCTL_MAGIC, 31, char *)
/* 标量参数，按值传；内核只看 arg & 0xF：1=UART_FULL 3=BTIF_FULL 4=SDIO */
#define WMT_IOCTL_SET_STP_MODE _IOW(WMT_IOCTL_MAGIC, 5, int)

struct wmt_rom_patch_info {
	unsigned int type;
	unsigned char addRess[4];
	unsigned char patchName[256];
};
/* 内核侧同一个结构是 264 字节；ABI 不符就在编译期炸掉，别把垃圾灌进去 */
typedef char wmt_rom_patch_info_size_check[
	sizeof(struct wmt_rom_patch_info) == 264 ? 1 : -1];

/* 同时写 stdout 与 stderr，串口上任何一路重定向都不会丢信息 */
static void say(const char *fmt, ...)
{
	va_list ap;
	char buf[512];

	va_start(ap, fmt);
	vsnprintf(buf, sizeof(buf), fmt, ap);
	va_end(ap);
	fputs(buf, stdout);
	fputs(buf, stderr);
	fflush(stdout);
	fflush(stderr);
}

static void report_nodes(void)
{
	static const char *const paths[] = {
		"/sys/class/wmtWifi",
		"/dev/wmtWifi",
		"/sys/class/net/wlan0",
	};
	size_t i;

	for (i = 0; i < sizeof(paths) / sizeof(paths[0]); i++) {
		struct stat st;

		say("  %-20s %s\n", paths[i],
		    stat(paths[i], &st) == 0 ? "present" : "missing");
	}
}

static int node_exists(const char *path)
{
	struct stat st;

	return stat(path, &st) == 0;
}

static int has_suffix(const char *s, const char *suf)
{
	size_t ls = strlen(s), lf = strlen(suf);

	return ls >= lf && strcmp(s + ls - lf, suf) == 0;
}

/* _hdr.bin 的 48 字节头：
 *   u8 dateTime[16]; u8 ucPLat[4]; u16 hwVer; u16 swVer;
 *   byte25..27 = patchAddr(3B LE); byte31 = patchType（=ENUM_WMTDRV_TYPE_T）;
 * 只用前 32 字节。emiOffset = patchAddr & 0x00FFFF00，驱动再按 3 字节小端用。
 */
static int read_patch_hdr(const char *name, unsigned int *type,
			  unsigned long *offset)
{
	char path[512];
	unsigned char b[32];
	unsigned long patch_addr;
	int fd, n;

	snprintf(path, sizeof(path), FW_DIR "/%s", name);
	fd = open(path, O_RDONLY);
	if (fd < 0) {
		say("  %s: %s, skip\n", path, strerror(errno));
		return -1;
	}
	n = (int)read(fd, b, sizeof(b));
	close(fd);
	if (n < (int)sizeof(b)) {
		say("  %s: short header (%d bytes), skip\n", path, n);
		return -1;
	}
	/* 实测布局（soc2_0_*_hdr.bin，2026-10-22 用真文件核对）：
	 *   byte24     = 0x11，常量
	 *   byte25..27 = 地址，3 字节小端（0xf01d00 / 0x0001c0 / 0xf00000 …）
	 *   byte28..30 = 其他（patch_mcu 里非零，但不是类型）
	 *   byte31     = patchType，取值正好是 ENUM_WMTDRV_TYPE_T：
	 *                0=BT 1=FM 2=GPS 3=WIFI 4=WMT 5=ANT
	 * 另一处（类型）才是 bug：旧代码把 28..31 当 u32 读，得到
	 * 0x03000000 / 0x04000000 这类值，被 ">15" 判定全部跳过 —— 结果只有
	 * ram_bt 生效，WiFi 上电时缺 patch 表，write("/dev/wmtWifi") 直接 EIO。
	 * 地址仍旧按 24..27 整体读 u32（低字节是常量 0x11，正是被掩掉的那位）。
	 */
	patch_addr = (unsigned long)b[24] | ((unsigned long)b[25] << 8) |
		     ((unsigned long)b[26] << 16) | ((unsigned long)b[27] << 24);
	*type = (unsigned int)b[31];
	*offset = patch_addr & 0x00ffff00UL;
	say("  %-32s patchAddr=0x%08lx patchType=%u emiOffset=0x%06lx\n",
	    name, patch_addr, *type, *offset);
	return 0;
}

static int set_rom_patch_table(int hif)
{
	struct wmt_rom_patch_info info;
	struct dirent *de;
	DIR *dir;
	long ret;
	int err;
	int fd, set = 0, bad = 0;

	fd = open(STPWMT_DEV, O_RDWR);
	if (fd < 0) {
		say("open %s: %s\n", STPWMT_DEV, strerror(errno));
		return -1;
	}
	say("%s opened, fd=%d\n", STPWMT_DEV, fd);

	/* 先设 STP 模式：arg 是标量按值传。wmt_lib_set_hif 里低 4 位是 STP
	 * 模式(1=UART_FULL 3=BTIF_FULL 4=SDIO)，高 4 位是 FM 模式(1=I2C
	 * 2=COMM)，FM 段非法直接 -2，所以必须两位一起给：0x24（SDIO）
	 * = (FM_COMM<<4)|BTIF_FULL。一次开机只生效一次，已设过时内核打印
	 * "hif_info had been set!" 并返回 0，同样算通过。
	 */
	errno = 0;
	ret = ioctl(fd, WMT_IOCTL_SET_STP_MODE, (unsigned long)hif);
	err = errno;
	say("ioctl SET_STP_MODE cmd=0x%lx(%ld) arg=%d ret=%ld errno=%d(%s)\n",
	    (unsigned long)WMT_IOCTL_SET_STP_MODE,
	    (long)WMT_IOCTL_SET_STP_MODE, hif, ret, err, strerror(err));
	if (ret != 0) {
		say("FAIL: SET_STP_MODE rejected\n");
		close(fd);
		return -1;
	}
	say("STP mode set (or already set), continue\n");

	dir = opendir(FW_DIR);
	if (!dir) {
		say("opendir %s: %s\n", FW_DIR, strerror(errno));
		close(fd);
		return -1;
	}
	while ((de = readdir(dir)) != NULL) {
		unsigned long offset;
		unsigned int type;

		if (!has_suffix(de->d_name, "_hdr.bin"))
			continue;
		if (read_patch_hdr(de->d_name, &type, &offset) != 0) {
			bad++;
			continue;
		}
		if (type > 15) {
			say("  %s: patchType %u out of range, skip\n",
			    de->d_name, type);
			bad++;
			continue;
		}
		memset(&info, 0, sizeof(info));
		info.type = type;
		info.addRess[0] = (unsigned char)(offset & 0xff);
		info.addRess[1] = (unsigned char)((offset >> 8) & 0xff);
		info.addRess[2] = (unsigned char)((offset >> 16) & 0xff);
		info.addRess[3] = 0;
		snprintf((char *)info.patchName, sizeof(info.patchName), "%s",
			 de->d_name);

		errno = 0;
		ret = ioctl(fd, WMT_IOCTL_SET_ROM_PATCH_INFO, &info);
		err = errno;
		say("ioctl SET_ROM_PATCH_INFO cmd=0x%lx(%ld) type=%u "
		    "addRess=%02x %02x %02x %02x name='%s' ret=%ld errno=%d(%s)\n",
		    (unsigned long)WMT_IOCTL_SET_ROM_PATCH_INFO,
		    (long)WMT_IOCTL_SET_ROM_PATCH_INFO, info.type,
		    (unsigned)info.addRess[0], (unsigned)info.addRess[1],
		    (unsigned)info.addRess[2], (unsigned)info.addRess[3],
		    (const char *)info.patchName, ret, err, strerror(err));
		if (ret != 0)
			bad++;
		else
			set++;
	}
	closedir(dir);
	close(fd);
	say("rom patch table: %d type(s) set, %d problem(s)\n", set, bad);
	if (set == 0) {
		say("no type could be set (first run should never hit this; "
		    "if the table was already filled the driver refuses repeats)\n");
		return -1;
	}
	return 0;
}

/* 用 SET_STP_MODE 的魔数通道触发 mtk_wcn_wmt_func_on(type)：
 * 内核 wmt_dev.c 里 "if (arg >> 4 == 0xBEEF000) bRet = mtk_wcn_wmt_func_on(arg & 0xF);"
 * 也就是 arg = 0xBEEF0000 | type。安卓侧 init 会先做 type(9) 的 consys 自检，
 * 再做 type(3) 的 WiFi 上电；我们之前只做 WiFi，可能缺了前置的核心启动。
 */
static int func_on_via_stp(int type)
{
	int fd, err;
	long ret;

	fd = open(STPWMT_DEV, O_RDWR);
	if (fd < 0) {
		say("func_on(%d): open %s: %s\n", type, STPWMT_DEV, strerror(errno));
		return -1;
	}
	errno = 0;
	ret = ioctl(fd, WMT_IOCTL_SET_STP_MODE, (unsigned long)(0xBEEF0000UL | (unsigned long)(type & 0xF)));
	err = errno;
	say("func_on(%d) via SET_STP_MODE(0x%lx) ret=%ld errno=%d(%s)\n",
	    type, (unsigned long)(0xBEEF0000UL | (unsigned long)(type & 0xF)), ret, err, strerror(err));
	close(fd);
	return ret == 0 ? 0 : -1;
}

static int power_on(void)
{
	int attempt;

	/* 写 "1" 会在 write() 上下文里同步做 WiFi 上电（含 FW 下载）。
	 * 第一次常因 chip 侧刚上电还没就绪而返回 EIO，隔几秒重试是有效的。
	 */
	for (attempt = 1; attempt <= 3; attempt++) {
		long ret;
		int fd, err;

		fd = open(WMTWIFI_DEV, O_RDWR);
		if (fd < 0) {
			say("open %s: %s\n", WMTWIFI_DEV, strerror(errno));
			return -1;
		}
		errno = 0;
		ret = (long)write(fd, "1", 1);
		err = errno;
		say("power-on attempt %d: write(\"1\") ret=%ld errno=%d(%s)\n",
		    attempt, ret, err, strerror(err));
		close(fd);
		if (ret == 1)
			return 0;
		if (attempt < 3) {
			say("retrying in 3s\n");
			sleep(3);
		}
	}
	say("power-on failed after 3 attempts\n");
	return -1;
}

static int wait_wlan0(int seconds)
{
	int i;

	for (i = 0; i <= seconds; i++) {
		struct stat st;

		if (stat("/sys/class/net/wlan0", &st) == 0) {
			say("wlan0 appeared after %d s\n", i);
			return 0;
		}
		if (i < seconds)
			sleep(1);
	}
	say("wlan0 did not appear within %d s\n", seconds);
	return -1;
}

int main(int argc, char **argv)
{
	unsigned long chip = 0;
	int chip_from_arg = 0;
	int do_cleanup = 1;
	int do_patch = 1;
	int do_power = 1;
	int force = 0;
	int hif = 0x24;
	int wmt_pre = 0;	/* (WMT_FM_COMM<<4) | STP_SDIO */
	int fd, i;
	long ret;
	int err;

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "-h") || !strcmp(argv[i], "--help")) {
			printf("usage: %s [--chipid N] [--hif N] [--no-cleanup] "
			       "[--no-patch] [--no-power] [--force]\n", argv[0]);
			return 0;
		}
		if (!strcmp(argv[i], "--chipid") && i + 1 < argc) {
			char *end = NULL;
			unsigned long v;

			errno = 0;
			v = strtoul(argv[++i], &end, 0);
			if (errno || !end || *end || v > 0xffffffffUL) {
				say("bad --chipid value: '%s'\n", argv[i]);
				return 3;
			}
			chip = v;
			chip_from_arg = 1;
			continue;
		}
		if (!strcmp(argv[i], "--no-cleanup")) {
			do_cleanup = 0;
			continue;
		}
		if (!strcmp(argv[i], "--no-patch")) {
			do_patch = 0;
			continue;
		}
		if (!strcmp(argv[i], "--wmt-pre")) {
			wmt_pre = 1;
			continue;
		}
		if (!strcmp(argv[i], "--no-power")) {
			do_power = 0;
			continue;
		}
		if (!strcmp(argv[i], "--force")) {
			force = 1;
			continue;
		}
		if (!strcmp(argv[i], "--hif") && i + 1 < argc) {
			char *end = NULL;
			unsigned long v;

			errno = 0;
			v = strtoul(argv[++i], &end, 0);
			if (errno || !end || *end || v > 0xff) {
				say("bad --hif value: '%s' (0..255)\n", argv[i]);
				return 3;
			}
			hif = (int)v;
			continue;
		}
		say("unknown argument: '%s' (try --help)\n", argv[i]);
		return 3;
	}

	fd = open(WMT_DETECT_DEV, O_RDWR);
	if (fd < 0) {
		say("open %s: %s\n", WMT_DETECT_DEV, strerror(errno));
		return 3;
	}
	say("%s opened, fd=%d\n", WMT_DETECT_DEV, fd);

	/* 1) 取 chip id：内核把 chip id 当返回值，失败为负 */
	errno = 0;
	ret = ioctl(fd, COMBO_IOCTL_GET_CHIP_ID, 0);
	err = errno;
	say("ioctl GET_CHIP_ID  cmd=0x%lx(%ld) ret=%ld errno=%d(%s)\n",
	    (unsigned long)COMBO_IOCTL_GET_CHIP_ID, (long)COMBO_IOCTL_GET_CHIP_ID,
	    ret, err, strerror(err));
	if (ret > 0) {
		chip = (unsigned long)ret;
	} else {
		say("chip id probe unusable, fallback to 0x%lx\n", DEFAULT_CHIP_ID);
		chip = DEFAULT_CHIP_ID;
	}
	if (chip_from_arg)
		say("chip id overridden by --chipid: 0x%lx (%lu)\n", chip, chip);

	/* 2) 注销开机时注册的 sdio_detect 检测驱动，把 "mtk_sdio_client" 这个名字
	 *    空出来，否则 hif_sdio 注册同名驱动会 -EBUSY（内核日志格式：
	 *    "Driver 'mtk_sdio_client' is already registered, aborting"）。
	 *    失败不致命（可能已经被清理过），打警告继续往下走。
	 */
	if (do_cleanup) {
		long cret;

		errno = 0;
		cret = ioctl(fd, COMBO_IOCTL_MODULE_CLEANUP, 0);
		err = errno;
		say("ioctl MODULE_CLEANUP cmd=0x%lx(%ld) ret=%ld errno=%d(%s)\n",
		    (unsigned long)COMBO_IOCTL_MODULE_CLEANUP,
		    (long)COMBO_IOCTL_MODULE_CLEANUP, cret, err, strerror(err));
		if (cret != 0)
			say("warning: cleanup returned %ld, continuing anyway\n",
			    cret);
	} else {
		say("cleanup skipped (--no-cleanup)\n");
	}

	/* 3) 触发模块初始化：chip id 按值走第三参数，不是指针 */
	errno = 0;
	ret = ioctl(fd, COMBO_IOCTL_DO_MODULE_INIT, chip);
	err = errno;
	say("ioctl DO_MODULE_INIT cmd=0x%lx(%ld) arg=0x%lx(%lu) ret=%ld errno=%d(%s)\n",
	    (unsigned long)COMBO_IOCTL_DO_MODULE_INIT,
	    (long)COMBO_IOCTL_DO_MODULE_INIT, chip, chip, ret, err,
	    strerror(err));

	close(fd);

	if (ret != 0)
		say("warning: DO_MODULE_INIT returned %ld errno=%d (kernel return "
		    "likely %d); treat as non-fatal, judge by device node\n",
		    ret, err, -err);
	else
		say("OK: module init request accepted\n");

	/* -16/-EBUSY 是累计返回值（GPS 等子步骤失败也算进去），wlan 自己可能
	 * 已经起来了；以 wmtWifi 节点是否存在为准，别拿返回值当判决。
	 */
	if (force) {
		say("--force: node check bypassed\n");
	} else if (node_exists(WMTWIFI_DEV) || node_exists(WMTWIFI_SYS)) {
		say("wmtWifi node present, continue\n");
	} else {
		say("FAIL: neither %s nor %s exists, wlan driver not up\n",
		    WMTWIFI_DEV, WMTWIFI_SYS);
		report_nodes();
		return 3;
	}

	/* 4) 灌 rom patch 表：内核下载固件前要表里有 patch 信息，表空就会
	 *    退化成给用户态发 "srh_rom_patch" 并等 6 秒回执，必然超时。
	 */
	if (do_patch) {
		if (set_rom_patch_table(hif) != 0) {
			say("FAIL: rom patch table not set\n");
			report_nodes();
			return 1;
		}
	} else {
		say("rom patch table skipped (--no-patch)\n");
	}

	/* 5) 上电：向 /dev/wmtWifi 写 "1" */
	if (wmt_pre) {
		say("--wmt-pre: 先做 consys 自检(type 9) 与 WMT 核心(type 4) 启动\n");
		func_on_via_stp(9);
		func_on_via_stp(4);
	}

	if (do_power) {
		if (power_on() != 0) {
			say("FAIL: power-on write failed\n");
			report_nodes();
			return 2;
		}
	} else {
		say("power-on skipped (--no-power)\n");
	}

	/* 6) 等 wlan0 */
	if (wait_wlan0(60) == 0) {
		report_nodes();
		say("OK: wlan0 is up\n");
		return 0;
	}
	report_nodes();
	return 3;
}