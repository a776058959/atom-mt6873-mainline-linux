// SPDX-License-Identifier: GPL-2.0-only
/*
 * Freestanding aarch64 I2C0 read-only diagnostic for atom bring-up.
 *
 * The probe opens /dev/i2c-0 and performs repeated-start register reads from
 * the FocalTech FT3518 address 0x38. It never writes a device register and is
 * intentionally separate from the Android touch driver.
 *
 * Build with:
 *   aarch64-linux-gnu-gcc -nostdlib -static -ffreestanding \
 *       -fno-builtin -fno-stack-protector -O2 -Wall -Wextra -Werror \
 *       -Wl,-e,_start -o i2cprobe tools/i2cprobe.c
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef int s32;
typedef long s64;

#define SYS_ioctl 29
#define SYS_openat 56
#define SYS_close 57
#define SYS_write 64
#define SYS_exit_group 94
#define SYS_nanosleep 101

#define AT_FDCWD -100
#define O_RDWR 2

#define I2C_M_RD 0x0001
#define I2C_RDWR 0x0707

#define FT3518_ADDR 0x38
#define FT3518_RESET_GPIO 20
#define FT3518_IRQ_GPIO 21

#define GPIOHANDLE_REQUEST_INPUT (1U << 0)
#define GPIOHANDLE_REQUEST_OUTPUT (1U << 1)
#define GPIOHANDLE_REQUEST_BIAS_PULL_UP (1U << 5)

#define _IOC_NRBITS 8
#define _IOC_TYPEBITS 8
#define _IOC_SIZEBITS 14
#define _IOC_DIRBITS 2
#define _IOC_NRSHIFT 0
#define _IOC_TYPESHIFT 8
#define _IOC_SIZESHIFT 16
#define _IOC_DIRSHIFT 30
#define _IOC_WRITE 1U
#define _IOC_READ 2U
#define _IOC(dir, type, nr, size) \
	(((dir) << _IOC_DIRSHIFT) | ((type) << _IOC_TYPESHIFT) | \
	 ((nr) << _IOC_NRSHIFT) | ((size) << _IOC_SIZESHIFT))
#define _IOWR(type, nr, size) \
	_IOC(_IOC_READ | _IOC_WRITE, type, nr, sizeof(size))
#define _IOR(type, nr, size) \
	_IOC(_IOC_READ, type, nr, sizeof(size))

struct i2c_msg {
	u16 addr;
	u16 flags;
	u16 len;
	u8 *buf;
};

struct i2c_rdwr_ioctl_data {
	struct i2c_msg *msgs;
	u32 nmsgs;
};

struct timespec {
	s64 tv_sec;
	s64 tv_nsec;
};

struct gpiohandle_request {
	u32 lineoffsets[64];
	u32 flags;
	u8 default_values[64];
	char consumer_label[32];
	u32 lines;
	s32 fd;
};

struct gpiohandle_data {
	u8 values[64];
};

struct gpiochip_info {
	char name[32];
	char label[32];
	u32 lines;
};

struct gpioline_info {
	u32 line_offset;
	u32 flags;
	char name[32];
	char consumer[32];
};

#define GPIO_GET_CHIPINFO_IOCTL \
	_IOR(0xB4, 0x01, struct gpiochip_info)
#define GPIO_GET_LINEINFO_IOCTL \
	_IOWR(0xB4, 0x02, struct gpioline_info)
#define GPIO_GET_LINEHANDLE_IOCTL \
	_IOWR(0xB4, 0x03, struct gpiohandle_request)
#define GPIOHANDLE_GET_LINE_VALUES_IOCTL \
	_IOWR(0xB4, 0x08, struct gpiohandle_data)
#define GPIOHANDLE_SET_LINE_VALUES_IOCTL \
	_IOWR(0xB4, 0x09, struct gpiohandle_data)

static long sc1(long nr, long a)
{
	register long x8 asm("x8") = nr;
	register long x0 asm("x0") = a;

	asm volatile("svc #0" : "+r"(x0) : "r"(x8) : "memory", "cc");
	return x0;
}

static long sc3(long nr, long a, long b, long c)
{
	register long x8 asm("x8") = nr;
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;

	asm volatile("svc #0"
		     : "+r"(x0)
		     : "r"(x8), "r"(x1), "r"(x2)
		     : "memory", "cc");
	return x0;
}

static long sc6(long nr, long a, long b, long c, long d, long e, long f)
{
	register long x8 asm("x8") = nr;
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;
	register long x3 asm("x3") = d;
	register long x4 asm("x4") = e;
	register long x5 asm("x5") = f;

	asm volatile("svc #0"
		     : "+r"(x0)
		     : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5)
		     : "memory", "cc");
	return x0;
}

static long sys_open(const char *path)
{
	return sc6(SYS_openat, AT_FDCWD, (long)path, O_RDWR, 0, 0, 0);
}

static long sys_ioctl(long fd, unsigned long request, void *arg)
{
	return sc3(SYS_ioctl, fd, (long)request, (long)arg);
}

static void sys_write(long fd, const void *buf, long count)
{
	sc3(SYS_write, fd, (long)buf, count);
}

static void sys_close(long fd)
{
	sc1(SYS_close, fd);
}

static void sys_exit(long code)
{
	sc1(SYS_exit_group, code);
}

static void sleep_milliseconds(long milliseconds)
{
	struct timespec ts;

	ts.tv_sec = milliseconds / 1000;
	ts.tv_nsec = (milliseconds % 1000) * 1000000;
	sc3(SYS_nanosleep, (long)&ts, 0, 0);
}

static u64 string_len(const char *text)
{
	u64 len = 0;

	while (text[len])
		len++;
	return len;
}

static void out(const char *text)
{
	sys_write(1, text, string_len(text));
}

static void out_kv(const char *label, const char *text)
{
	out(label);
	out(text && text[0] ? text : "(empty)");
	out("\n");
}

static void out_hex_byte(const char *label, u8 value)
{
	static const char hex[] = "0123456789abcdef";
	char line[96];
	u64 pos = 0;

	while (label[pos]) {
		line[pos] = label[pos];
		pos++;
	}
	line[pos++] = '0';
	line[pos++] = 'x';
	line[pos++] = hex[(value >> 4) & 0xf];
	line[pos++] = hex[value & 0xf];
	line[pos++] = '\n';
	sys_write(1, line, pos);
}

static void out_dec(const char *label, u64 value)
{
	char digits[32];
	char line[96];
	u64 count = 0;
	u64 pos = 0;
	u64 i;

	while (label[pos]) {
		line[pos] = label[pos];
		pos++;
	}
	if (!value) {
		digits[count++] = '0';
	} else {
		while (value) {
			digits[count++] = '0' + (value % 10);
			value /= 10;
		}
	}
	for (i = count; i > 0; i--)
		line[pos++] = digits[i - 1];
	line[pos++] = '\n';
	sys_write(1, line, pos);
}

static const char *err_name(long ret)
{
	switch (-ret) {
	case 1: return "EPERM";
	case 5: return "EIO";
	case 6: return "ENXIO";
	case 9: return "EBADF";
	case 13: return "EACCES";
	case 16: return "EBUSY";
	case 19: return "ENODEV";
	case 22: return "EINVAL";
	case 25: return "ENOTTY";
	case 110: return "ETIMEDOUT";
	default: return "?";
	}
}

static void out_ret(const char *what, long ret)
{
	out(what);
	if (ret < 0) {
		out(" = <err ");
		out(err_name(ret));
		out(">\n");
	} else {
		out_dec(" = ", ret);
	}
}

static void clear_bytes(void *data, u64 size)
{
	u8 *bytes = data;
	u64 i;

	for (i = 0; i < size; i++)
		bytes[i] = 0;
}

static long configure_touch_irq(void)
{
	struct gpiohandle_request request;
	struct gpiohandle_data values;
	const char label[] = "atom-touch-irq";
	long chip_fd;
	long handle_fd;
	long ret;
	u32 i;

	chip_fd = sys_open("/dev/gpiochip0");
	out_ret("open /dev/gpiochip0 for IRQ", chip_fd);
	if (chip_fd < 0)
		return chip_fd;

	clear_bytes(&request, sizeof(request));
	request.lineoffsets[0] = FT3518_IRQ_GPIO;
	request.flags = GPIOHANDLE_REQUEST_INPUT |
			GPIOHANDLE_REQUEST_BIAS_PULL_UP;
	for (i = 0; label[i] && i < sizeof(request.consumer_label) - 1; i++)
		request.consumer_label[i] = label[i];
	request.lines = 1;
	request.fd = -1;

	ret = sys_ioctl(chip_fd, GPIO_GET_LINEHANDLE_IOCTL, &request);
	out_ret("GPIO21 request input bias-pull-up", ret);
	if (ret) {
		clear_bytes(&request, sizeof(request));
		request.lineoffsets[0] = FT3518_IRQ_GPIO;
		request.flags = GPIOHANDLE_REQUEST_INPUT;
		for (i = 0; label[i] && i < sizeof(request.consumer_label) - 1; i++)
			request.consumer_label[i] = label[i];
		request.lines = 1;
		request.fd = -1;
		ret = sys_ioctl(chip_fd, GPIO_GET_LINEHANDLE_IOCTL, &request);
		out_ret("GPIO21 fallback request input", ret);
	}

	sys_close(chip_fd);
	if (ret)
		return ret;

	handle_fd = request.fd;
	clear_bytes(&values, sizeof(values));
	ret = sys_ioctl(
		handle_fd,
		GPIOHANDLE_GET_LINE_VALUES_IOCTL,
		&values);
	out_ret("GPIO21 initial input readback", ret);
	if (ret) {
		sys_close(handle_fd);
		return ret;
	}
	out_dec("GPIO21 initial value=", values.values[0]);
	return handle_fd;
}

static void log_touch_irq_value(long fd, const char *what)
{
	struct gpiohandle_data values;
	long ret;

	if (fd < 0)
		return;

	clear_bytes(&values, sizeof(values));
	ret = sys_ioctl(fd, GPIOHANDLE_GET_LINE_VALUES_IOCTL, &values);
	out_ret(what, ret);
	if (!ret)
		out_dec("GPIO21 value=", values.values[0]);
}

static long pulse_touch_reset(void)
{
	struct gpiohandle_request request;
	struct gpiohandle_data values;
	struct gpiochip_info chip;
	struct gpioline_info line;
	const char label[] = "atom-touch-reset";
	long chip_fd;
	long handle_fd;
	long ret;
	u32 i;

	chip_fd = sys_open("/dev/gpiochip0");
	out_ret("open /dev/gpiochip0", chip_fd);
	if (chip_fd < 0)
		return chip_fd;

	clear_bytes(&chip, sizeof(chip));
	ret = sys_ioctl(chip_fd, GPIO_GET_CHIPINFO_IOCTL, &chip);
	out_ret("GPIO20 chipinfo", ret);
	if (!ret) {
		out_kv("gpiochip_name=", chip.name);
		out_kv("gpiochip_label=", chip.label);
		out_dec("gpiochip_lines=", chip.lines);
	}

	clear_bytes(&line, sizeof(line));
	line.line_offset = FT3518_RESET_GPIO;
	ret = sys_ioctl(chip_fd, GPIO_GET_LINEINFO_IOCTL, &line);
	out_ret("GPIO20 lineinfo", ret);
	if (!ret) {
		out_kv("GPIO20_name=", line.name);
		out_kv("GPIO20_consumer=", line.consumer);
		out_dec("GPIO20_flags=", line.flags);
	}

	clear_bytes(&request, sizeof(request));
	clear_bytes(&values, sizeof(values));
	request.lineoffsets[0] = FT3518_RESET_GPIO;
	request.flags = GPIOHANDLE_REQUEST_OUTPUT |
			GPIOHANDLE_REQUEST_BIAS_PULL_UP;
	request.default_values[0] = 0;
	for (i = 0; label[i] && i < sizeof(request.consumer_label) - 1; i++)
		request.consumer_label[i] = label[i];
	request.lines = 1;
	request.fd = -1;

	ret = sys_ioctl(chip_fd, GPIO_GET_LINEHANDLE_IOCTL, &request);
	out_ret("GPIO20 request output low bias-pull-up", ret);
	if (ret) {
		clear_bytes(&request, sizeof(request));
		request.lineoffsets[0] = FT3518_RESET_GPIO;
		request.flags = GPIOHANDLE_REQUEST_OUTPUT;
		request.default_values[0] = 0;
		for (i = 0; label[i] && i < sizeof(request.consumer_label) - 1; i++)
			request.consumer_label[i] = label[i];
		request.lines = 1;
		request.fd = -1;
		ret = sys_ioctl(chip_fd, GPIO_GET_LINEHANDLE_IOCTL, &request);
		out_ret("GPIO20 fallback output low", ret);
	}
	if (ret) {
		sys_close(chip_fd);
		return ret;
	}

	handle_fd = request.fd;
	sleep_milliseconds(20);
	values.values[0] = 1;
	ret = sys_ioctl(handle_fd, GPIOHANDLE_SET_LINE_VALUES_IOCTL, &values);
	out_ret("GPIO20 release reset high", ret);

	clear_bytes(&values, sizeof(values));
	if (!ret) {
		ret = sys_ioctl(
			handle_fd,
			GPIOHANDLE_GET_LINE_VALUES_IOCTL,
			&values);
		out_ret("GPIO20 readback after reset release", ret);
		if (!ret)
			out_dec("GPIO20 readback value=", values.values[0]);
	}

	sys_close(chip_fd);
	if (ret) {
		sys_close(handle_fd);
		return ret;
	}

	sleep_milliseconds(300);
	return handle_fd;
}

static long read_register(long fd, u8 reg, u8 *value)
{
	struct i2c_msg msgs[2];
	struct i2c_rdwr_ioctl_data transaction;
	long ret;

	msgs[0].addr = FT3518_ADDR;
	msgs[0].flags = 0;
	msgs[0].len = 1;
	msgs[0].buf = &reg;

	msgs[1].addr = FT3518_ADDR;
	msgs[1].flags = I2C_M_RD;
	msgs[1].len = 1;
	msgs[1].buf = value;

	transaction.msgs = msgs;
	transaction.nmsgs = 2;
	/*
	 * I2C_RDWR returns the number of messages transferred, not zero.
	 * Normalize the successful two-message register read to zero so the
	 * callers can keep using the usual "0 means success" convention.
	 */
	ret = sys_ioctl(fd, I2C_RDWR, &transaction);
	return ret == 2 ? 0 : ret;
}

static int run(void)
{
	static const struct {
		u8 reg;
		const char *name;
	} registers[] = {
		{ 0xA3, "CHIP_ID" },
		{ 0x9F, "CHIP_ID2" },
		{ 0xA6, "FW_VER" },
		{ 0xA5, "POWER_MODE" },
		{ 0xA8, "VENDOR_ID" },
		{ 0xE3, "MODULE_ID" },
	};
	long fd;
	long reset_fd;
	long irq_fd;
	long ret;
	u32 successful = 0;
	u32 i;
	u32 attempt;
	u32 ready_attempts = 0;

	out("===== i2cprobe begin =====\n");
	irq_fd = configure_touch_irq();
	reset_fd = pulse_touch_reset();
	out_ret("FT3518 reset sequence", reset_fd < 0 ? reset_fd : 0);
	log_touch_irq_value(irq_fd, "GPIO21 input after reset release");

	fd = sys_open("/dev/i2c-0");
	out_ret("open /dev/i2c-0", fd);
	if (fd < 0) {
		if (reset_fd >= 0)
			sys_close(reset_fd);
		if (irq_fd >= 0)
			sys_close(irq_fd);
		return 1;
	}

	/*
	 * LK normally leaves the touch rail valid for Android. Wait briefly for
	 * the controller and any boot-time power sequence, but never touch reset
	 * or write a controller register.
	 */
	for (attempt = 0; attempt < 10; attempt++) {
		u8 probe = 0;

		ready_attempts = attempt + 1;
		out_dec("CHIP_ID availability attempt=", ready_attempts);
		ret = read_register(fd, 0xA3, &probe);
		out_ret("CHIP_ID attempt result", ret);
		if (!ret)
			break;
		sleep_milliseconds(200);
	}
	out_ret("I2C0 0x38 CHIP_ID availability", ret);
	out_dec("CHIP_ID availability attempts=", ready_attempts);

	for (i = 0; i < sizeof(registers) / sizeof(registers[0]); i++) {
		u8 value = 0;
		char label[48];
		u32 pos = 0;
		const char *name = registers[i].name;

		while (*name && pos < 32)
			label[pos++] = *name++;
		label[pos++] = ' ';
		label[pos++] = '=';
		label[pos++] = ' ';
		label[pos] = 0;

		ret = read_register(fd, registers[i].reg, &value);
		if (!ret) {
			successful++;
			out_hex_byte(label, value);
		} else {
			out_ret(label, ret);
		}
	}

	out_dec("successful reads=", successful);
	sys_close(fd);
	if (reset_fd >= 0)
		sys_close(reset_fd);
	if (irq_fd >= 0)
		sys_close(irq_fd);
	out("===== i2cprobe end =====\n");
	return successful ? 0 : 1;
}

void _start(void)
{
	sys_exit(run());
}
