// SPDX-License-Identifier: GPL-2.0-only
/*
 * Freestanding aarch64 read-only display-bias probe for atom.
 *
 * Opens /dev/i2c-6 and reads registers from the three addresses that
 * appear on this board's bias candidates. It never writes a device
 * register; the only bytes sent are the register pointer for each read.
 *
 * Build with:
 *   aarch64-linux-gnu-gcc -nostdlib -static -ffreestanding \
 *       -fno-builtin -fno-stack-protector -O2 -Wall -Wextra -Werror \
 *       -Wl,-e,_start -o i2cbias tools/i2cbias.c
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef long s64;

#define SYS_ioctl 29
#define SYS_openat 56
#define SYS_close 57
#define SYS_write 64
#define SYS_exit_group 94

#define AT_FDCWD -100
#define O_RDWR 2

#define I2C_M_RD 0x0001
#define I2C_RDWR 0x0707
#define I2C_SLAVE_FORCE 0x0706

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

static u32 string_len(const char *text)
{
	u32 len = 0;

	while (text[len])
		len++;
	return len;
}

static void out(const char *text)
{
	sys_write(1, text, string_len(text));
}

static void out_hex_byte(u8 value)
{
	static const char hex[] = "0123456789abcdef";
	char text[2];

	text[0] = hex[(value >> 4) & 0xf];
	text[1] = hex[value & 0xf];
	sys_write(1, text, 2);
}

static void out_dec(s64 value)
{
	char digits[24];
	u32 count = 0;
	u32 i;

	if (value < 0) {
		out("-");
		value = -value;
	}
	if (!value) {
		out("0");
		return;
	}
	while (value) {
		digits[count++] = '0' + (value % 10);
		value /= 10;
	}
	for (i = count; i > 0; i--)
		sys_write(1, &digits[i - 1], 1);
}

static void print_result(u8 addr, u8 reg, long ret, u8 value)
{
	out("addr=0x");
	out_hex_byte(addr);
	out(" reg=0x");
	out_hex_byte(reg);
	if (ret < 0) {
		out(" ret=");
		out_dec(ret);
		out("\n");
		return;
	}
	out(" ret=0 value=0x");
	out_hex_byte(value);
	out("\n");
}

static long read_register(long fd, u8 addr, u8 reg, u8 *value)
{
	struct i2c_msg msgs[2];
	struct i2c_rdwr_ioctl_data transaction;

	msgs[0].addr = addr;
	msgs[0].flags = 0;
	msgs[0].len = 1;
	msgs[0].buf = &reg;

	msgs[1].addr = addr;
	msgs[1].flags = I2C_M_RD;
	msgs[1].len = 1;
	msgs[1].buf = value;

	transaction.msgs = msgs;
	transaction.nmsgs = 2;
	return sys_ioctl(fd, I2C_RDWR, &transaction);
}

static void probe_address(long fd, u8 addr)
{
	static const u8 registers[] = {
		0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
		0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f,
		0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17,
	};
	long ret;
	u32 i;

	ret = sys_ioctl(fd, I2C_SLAVE_FORCE, (void *)(long)addr);
	out("address=0x");
	out_hex_byte(addr);
	out(" select_ret=");
	out_dec(ret);
	out("\n");
	if (ret < 0)
		return;

	for (i = 0; i < sizeof(registers); i++) {
		u8 value = 0;

		ret = read_register(fd, addr, registers[i], &value);
		print_result(addr, registers[i], ret, value);
		if (ret < 0)
			break;
	}
}

static int run(void)
{
	long fd;

	out("i2cbias begin\n");
	fd = sys_open("/dev/i2c-6");
	out("open /dev/i2c-6 ret=");
	out_dec(fd);
	out("\n");
	if (fd < 0) {
		out("i2cbias end\n");
		return 1;
	}

	probe_address(fd, 0x3e);
	probe_address(fd, 0x3f);
	probe_address(fd, 0x39);

	sys_close(fd);
	out("i2cbias end\n");
	return 0;
}

void _start(void)
{
	sys_exit(run());
}
