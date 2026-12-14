// SPDX-License-Identifier: GPL-2.0
/*
 * Minimal power-key blank helper for the atom recovery initramfs.
 *
 * It listens for KEY_POWER on the MT6359 PMIC key device and toggles the
 * panel backlight through sysfs.  This is deliberately not a full power
 * manager: it gives the minimal initramfs a usable screen blank/restore
 * action until a real userspace power manager is available.
 */

#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <linux/input.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define DEFAULT_BRIGHTNESS 2047
#define PATH_SIZE 256

static void copy_string(char *destination, size_t size, const char *source)
{
	if (!size)
		return;
	strncpy(destination, source, size - 1);
	destination[size - 1] = '\0';
}

static int read_int(const char *path, int *value)
{
	FILE *file;
	int ret;

	file = fopen(path, "r");
	if (!file)
		return -1;
	ret = fscanf(file, "%d", value);
	fclose(file);
	return ret == 1 ? 0 : -1;
}

static int write_int(const char *path, int value)
{
	FILE *file;
	int ret;

	file = fopen(path, "w");
	if (!file)
		return -1;
	ret = fprintf(file, "%d\n", value);
	if (fclose(file) != 0)
		return -1;
	return ret > 0 ? 0 : -1;
}

static int has_power_key(int fd)
{
	unsigned long keybits[(KEY_MAX / (8 * sizeof(unsigned long))) + 1];
	unsigned int index = KEY_POWER / (8 * sizeof(unsigned long));
	unsigned int bit = KEY_POWER % (8 * sizeof(unsigned long));

	memset(keybits, 0, sizeof(keybits));
	if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(keybits)), keybits) < 0)
		return 0;
	return !!(keybits[index] & (1UL << bit));
}

static int find_input(char *path, size_t path_size)
{
	glob_t matches;
	int fallback_fd = -1;
	char fallback_path[PATH_SIZE] = "";
	size_t i;

	if (glob("/dev/input/event*", GLOB_NOSORT, NULL, &matches) != 0)
		return -1;

	for (i = 0; i < matches.gl_pathc; i++) {
		char name[128] = "";
		int fd = open(matches.gl_pathv[i], O_RDONLY | O_NONBLOCK);

		if (fd < 0)
			continue;
		if (ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name) < 0) {
			close(fd);
			continue;
		}

		if (strstr(name, "mtk-pmic-keys") ||
		    strstr(name, "pmic-keys")) {
			copy_string(path, path_size, matches.gl_pathv[i]);
			globfree(&matches);
			if (fallback_fd >= 0)
				close(fallback_fd);
			return fd;
		}

		if (fallback_fd < 0 && has_power_key(fd)) {
			fallback_fd = fd;
			copy_string(fallback_path, sizeof(fallback_path),
				    matches.gl_pathv[i]);
			continue;
		}
		close(fd);
	}
	globfree(&matches);

	if (fallback_fd >= 0) {
		copy_string(path, path_size, fallback_path);
		return fallback_fd;
	}
	return -1;
}

static int find_backlight(char *path, size_t path_size)
{
	glob_t matches;
	size_t i;

	if (glob("/sys/class/backlight/*/brightness", GLOB_NOSORT, NULL,
		 &matches) != 0)
		return -1;
	for (i = 0; i < matches.gl_pathc; i++) {
		int value;

		if (read_int(matches.gl_pathv[i], &value) == 0) {
			copy_string(path, path_size, matches.gl_pathv[i]);
			globfree(&matches);
			return 0;
		}
	}
	globfree(&matches);
	return -1;
}

static void drain_events(int fd)
{
	struct input_event event;

	while (read(fd, &event, sizeof(event)) == sizeof(event))
		;
}

int main(void)
{
	char input_path[PATH_SIZE] = "";
	char backlight_path[PATH_SIZE] = "";
	struct pollfd pollfd;
	struct input_event event;
	int input_fd;
	int saved = DEFAULT_BRIGHTNESS;
	int blanked = 0;
	int value;

	input_fd = find_input(input_path, sizeof(input_path));
	if (input_fd < 0) {
		fprintf(stderr, "powerkey_blank=no_input\n");
		return 1;
	}
	if (find_backlight(backlight_path, sizeof(backlight_path)) < 0) {
		fprintf(stderr, "powerkey_blank=no_backlight\n");
		close(input_fd);
		return 1;
	}

	if (read_int(backlight_path, &value) == 0 && value > 0)
		saved = value;
	else if (write_int(backlight_path, saved) < 0) {
		fprintf(stderr, "powerkey_blank=restore_failed\n");
		close(input_fd);
		return 1;
	}

	drain_events(input_fd);
	fprintf(stderr,
		"powerkey_blank=ready input=%s backlight=%s brightness=%d\n",
		input_path, backlight_path, saved);
	fflush(stderr);

	pollfd.fd = input_fd;
	pollfd.events = POLLIN;
	for (;;) {
		int ret = poll(&pollfd, 1, -1);

		if (ret < 0) {
			if (errno == EINTR)
				continue;
			fprintf(stderr, "powerkey_blank=poll_failed:%d\n", errno);
			break;
		}
		if (!(pollfd.revents & POLLIN))
			continue;

		while (read(input_fd, &event, sizeof(event)) == sizeof(event)) {
			if (event.type != EV_KEY || event.code != KEY_POWER ||
			    event.value != 1)
				continue;

			if (!blanked) {
				if (write_int(backlight_path, 0) < 0) {
					fprintf(stderr,
						"powerkey_blank=blank_failed\n");
					continue;
				}
				blanked = 1;
				fprintf(stderr, "powerkey_blank=blanked saved=%d\n",
					saved);
			} else {
				if (write_int(backlight_path, saved) < 0) {
					fprintf(stderr,
						"powerkey_blank=restore_failed\n");
					continue;
				}
				blanked = 0;
				fprintf(stderr, "powerkey_blank=restored=%d\n",
					saved);
			}
			fflush(stderr);
		}
	}

	close(input_fd);
	return 0;
}
