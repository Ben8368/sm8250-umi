// SPDX-License-Identifier: GPL-2.0-only
/* Local Umi Recovery display. The USB ACM session remains owned by init. */
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <linux/kd.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#include "menu.h"

#define INPUTS 32
#define MAX_LINES 1024
#define REBOOT_REQUEST 20
#define INSTALL_LOCK "/dev/umi-installing"

struct display {
	struct umi_screen screen;
	struct pollfd inputs[INPUTS];
	int count;
	void *fb;
	unsigned int pitch;
	unsigned int length;
};

static unsigned int pixels[UMI_WIDTH * UMI_HEIGHT];

static int open_display(struct display *d)
{
	struct fb_fix_screeninfo fix;
	struct fb_var_screeninfo var;
	int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);

	if (fd < 0)
		return -1;
	if (ioctl(fd, FBIOGET_FSCREENINFO, &fix) || ioctl(fd, FBIOGET_VSCREENINFO, &var) ||
	    fix.type != FB_TYPE_PACKED_PIXELS || fix.visual != FB_VISUAL_TRUECOLOR ||
	    var.xres != UMI_HEIGHT || var.yres != UMI_WIDTH || var.bits_per_pixel != 32 ||
	    var.xoffset || var.yoffset || fix.line_length < UMI_HEIGHT * 4 ||
	    fix.line_length > fix.smem_len / UMI_WIDTH ||
	    var.red.length != 8 || var.green.length != 8 || var.blue.length != 8 ||
	    var.green.offset != 8 || !((var.red.offset == 16 && var.blue.offset == 0) ||
				      (var.red.offset == 0 && var.blue.offset == 16))) {
		close(fd);
		return -1;
	}
	d->pitch = fix.line_length;
	d->length = fix.line_length * UMI_WIDTH;
	d->fb = mmap(NULL, d->length, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	close(fd);
	if (d->fb == MAP_FAILED)
		return -1;
	d->screen = (struct umi_screen){ pixels, UMI_HEIGHT, var.red.offset == 0 };
	return 0;
}

static void present(const struct display *d)
{
	unsigned char *dst = d->fb;
	int i;

	for (i = 0; i < UMI_WIDTH; i++)
		memcpy(dst + i * d->pitch, pixels + i * UMI_HEIGHT, UMI_HEIGHT * 4);
}

static int has_key(const unsigned char *bits, int key)
{
	return bits[key / 8] & (1 << (key % 8));
}

static int open_keys(struct display *d)
{
	int i, volume = 0, power = 0;

	for (i = 0; i < INPUTS; i++) {
		unsigned char bits[(KEY_CNT + 7) / 8] = {};
		char path[48];
		int fd;

		snprintf(path, sizeof(path), "/dev/input/event%d", i);
		fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
		if (fd < 0)
			continue;
		if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(bits)), bits) < 0 ||
		    !(has_key(bits, KEY_VOLUMEUP) || has_key(bits, KEY_VOLUMEDOWN) ||
		      has_key(bits, KEY_POWER))) {
			close(fd);
			continue;
		}
		volume |= has_key(bits, KEY_VOLUMEUP) | has_key(bits, KEY_VOLUMEDOWN);
		power |= has_key(bits, KEY_POWER);
		d->inputs[d->count++] = (struct pollfd){ .fd = fd, .events = POLLIN };
	}
	return volume && power ? 0 : -1;
}

static int next_key(struct display *d, int timeout)
{
	for (;;) {
		int i, ready = poll(d->inputs, d->count, timeout);

		if (ready < 0 && errno == EINTR)
			continue;
		if (ready <= 0)
			return ready;
		for (i = 0; i < d->count; i++) {
			struct pollfd *p = &d->inputs[i];
			struct input_event event;

			if (p->revents & (POLLHUP | POLLERR | POLLNVAL))
				return -1;
			if (!(p->revents & POLLIN))
				continue;
			if (read(p->fd, &event, sizeof(event)) != sizeof(event))
				return -1;
			/* A held key must never confirm the next screen. */
			if (event.type == EV_KEY && event.value == 1 &&
			    (event.code == KEY_VOLUMEUP || event.code == KEY_VOLUMEDOWN ||
			     event.code == KEY_POWER))
				return event.code;
		}
	}
}

/* Use init's existing read-only reports, including its serial protocol markers. */
static int report(struct display *d, const struct umi_item *item)
{
	static char rows[MAX_LINES][47];
	const char *lines[MAX_LINES];
	int count = 0, page = 0, pages;
	FILE *in = popen(item->action == INVENTORY ? "/bin/sh /init inventory" :
			 "/bin/sh /init topology", "r");

	if (!in)
		return -1;
	while (count < MAX_LINES && fgets(rows[count], sizeof(rows[count]), in)) {
		rows[count][strcspn(rows[count], "\r\n")] = 0;
		if (rows[count][0]) {
			lines[count] = rows[count];
			count++;
		}
	}
	if (count == MAX_LINES)
		lines[count - 1] = "Report truncated";
	pclose(in);
	if (!count)
		lines[count++] = "No entries";
	pages = (count + UMI_PAGE_LINES - 1) / UMI_PAGE_LINES;
	for (;;) {
		int first = page * UMI_PAGE_LINES;
		char hint[96];
		int key;

		snprintf(hint, sizeof(hint), "%d / %d" UMI_SEP "Volume to scroll"
			 UMI_SEP "Power to go back", page + 1, pages);
		umi_details(&d->screen, item->label, lines + first, count - first, hint);
		present(d);
		key = next_key(d, -1);
		if (key < 0 || key == KEY_POWER)
			return key < 0 ? -1 : 0;
		page = (page + (key == KEY_VOLUMEUP ? pages - 1 : 1)) % pages;
	}
}

static int menu(struct display *d)
{
	int selected = 0, confirm = 0;

	for (;;) {
		const struct umi_item *item = &recovery_items[selected];
		int key, installing = !access(INSTALL_LOCK, F_OK);
		const char *status = "";

		if (installing) {
			status = "USB install session active. Reboot unavailable.";
			confirm = 0;
		} else if (confirm) {
			status = "Press Power again to reboot or Volume to cancel";
		}
		umi_draw(&d->screen, &recovery_page, selected, RECOVERY_KEYS, status);
		present(d);
		do {
			key = next_key(d, 500);
		} while (!key && installing == !access(INSTALL_LOCK, F_OK));
		if (!key)
			continue;
		if (key < 0)
			return 1;
		if (key != KEY_POWER) {
			int count = recovery_page.count;

			selected = (selected + (key == KEY_VOLUMEUP ? count - 1 : 1)) % count;
			confirm = 0;
		} else if (item->action == RESTART) {
			if (confirm && !mkdir(INSTALL_LOCK, 0700))
				return REBOOT_REQUEST;
			confirm = !installing;
		} else if (report(d, item)) {
			return 1;
		}
	}
}

int main(void)
{
	struct display d = {};
	int tty = open("/dev/tty0", O_RDWR | O_CLOEXEC);
	int attempt, result;

	if (tty < 0)
		return 1;
	/* Allow asynchronous KMS and PMIC probes before falling back to text. */
	for (attempt = 0; attempt < 30; attempt++) {
		if (!open_keys(&d) && !open_display(&d))
			break;
		while (d.count)
			close(d.inputs[--d.count].fd);
		usleep(100000);
	}
	if (attempt == 30 || ioctl(tty, KDSETMODE, KD_GRAPHICS))
		return 1;
	result = menu(&d);
	ioctl(tty, KDSETMODE, KD_TEXT);
	munmap(d.fb, d.length);
	return result;
}
