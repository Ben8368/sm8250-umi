// SPDX-License-Identifier: GPL-2.0-only
/* On-screen EFI boot selection for the Xiaomi Umi CSOT phone. */

#include <bootflow.h>
#include <cli.h>
#include <command.h>
#include <console.h>
#include <dm.h>
#include <linux/bitops.h>
#include <linux/delay.h>
#include <time.h>
#include <usb.h>
#include <video_console.h>

#include "umi-touch.h"

#define FIRST_ROW	4
#define ITEM_ROWS	5
#define TAP_ROWS	4
#define FIFO_DEPTH	32

static const struct {
	const char *label;
	const char *source;
} menu_items[] = {
#ifdef UMI_RECOVERY_MENU
	{ "Boot fnOS", "fnos" },
	{ "Umi Recovery", "recovery" },
#endif
	{ "Boot USB EFI", "usb" },
	{ "Boot internal EFI", "scsi" },
	{ "U-Boot console", NULL },
};

struct umi_tap {
	unsigned int contacts;
	int item;
};

static int tap_item(const struct umi_touch_event *event, unsigned int row_height,
		    unsigned int rotation)
{
	unsigned int row;
	unsigned int y;
	unsigned int item;

	if (event->x >= UMI_TOUCH_WIDTH || event->y >= UMI_TOUCH_HEIGHT)
		return -1;

	/* Invert the framebuffer transform used by the video console. */
	switch (rotation) {
	case 0:
		y = event->y;
		break;
	case 1:
		y = UMI_TOUCH_WIDTH - 1 - event->x;
		break;
	case 2:
		y = UMI_TOUCH_HEIGHT - 1 - event->y;
		break;
	case 3:
		y = event->x;
		break;
	default:
		return -1;
	}
	row = y / row_height;
	if (row < FIRST_ROW)
		return -1;
	row -= FIRST_ROW;
	item = row / ITEM_ROWS;
	if (item >= ARRAY_SIZE(menu_items) || row % ITEM_ROWS >= TAP_ROWS)
		return -1;
	return item;
}

static int track_tap(struct umi_tap *tap, const struct umi_touch_event *event,
		     unsigned int row_height, unsigned int rotation)
{
	unsigned int contact = BIT(event->slot);
	int item = tap_item(event, row_height, rotation);
	int picked = -1;

	switch (event->type) {
	case UMI_TOUCH_CANCEL:
		tap->contacts = 0;
		tap->item = -1;
		break;
	case UMI_TOUCH_DOWN:
		tap->item = tap->contacts ? -1 : item;
		tap->contacts |= contact;
		break;
	case UMI_TOUCH_MOVE:
		if (tap->contacts != contact || item != tap->item)
			tap->item = -1;
		break;
	case UMI_TOUCH_UP:
		if (tap->contacts == contact)
			picked = tap->item;
		tap->contacts &= ~contact;
		break;
	}

	return picked;
}

static void draw_line(struct udevice *console, unsigned int row, const char *s)
{
	vidconsole_position_cursor(console, 2, row);
	vidconsole_put_string(console, s);
}

static void draw_menu(struct udevice *console, int selected, bool touch,
		      const char *message, const char *touch_status)
{
	struct vidconsole_colour old;
	unsigned int i;

	vidconsole_clear_and_reset(console);
	draw_line(console, 1, "Xiaomi Mi 10  |  Boot Menu");
	draw_line(console, 2, touch ? "Tap an item or use Vol +/- and Power"
				   : "Use Vol +/- and Power");
	if (!touch)
		draw_line(console, 3, touch_status);
	for (i = 0; i < ARRAY_SIZE(menu_items); i++) {
		unsigned int row = FIRST_ROW + i * ITEM_ROWS + 1;

		if (i == selected) {
			vidconsole_push_colour(console, VID_WHITE, VID_BLUE, &old);
			draw_line(console, row, menu_items[i].label);
			vidconsole_pop_colour(console, &old);
		} else {
			draw_line(console, row, menu_items[i].label);
		}
	}
	draw_line(console, FIRST_ROW + ARRAY_SIZE(menu_items) * ITEM_ROWS + 1, message);
	video_sync(dev_get_parent(console), true);
}

static int boot_from(const char *source)
{
#ifdef UMI_RECOVERY_MENU
	if (!strcmp(source, "fnos"))
		return run_command("run umi_scan && run umi_auto", 0);
	if (!strcmp(source, "recovery"))
		return run_command("run umi_recovery_boot", 0);
#endif
	bool usb = !strcmp(source, "usb");
	struct bootflow_iter iter;
	struct bootflow flow;
	int ret;

	if (usb) {
		ret = usb_init();
		if (ret)
			goto stop_usb;
	}
	ret = bootflow_scan_first(NULL, source, &iter,
				  BOOTFLOWIF_HUNT | BOOTFLOWIF_ONLY_BOOTABLE,
				  &flow);
	bootflow_iter_uninit(&iter);
	if (!ret) {
		ret = bootflow_boot(&flow);
		bootflow_free(&flow);
	}
stop_usb:
	if (usb)
		usb_stop();
	return ret;
}

static int do_umi_menu(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])
{
	struct cli_ch_state keys = {};
	struct umi_tap tap = { .item = -1 };
	struct udevice *video, *console, *touch = NULL;
	struct vidconsole_priv *text;
	struct video_priv *display;
	const char *stage = "framebuffer geometry";
	const char *message = "";
	char touch_status[64] = "";
	int selected = -1;
	int ret;
#ifdef UMI_RECOVERY_MENU
	ulong menu_start = get_timer(0);
	bool auto_boot = true;
#endif

	ret = uclass_first_device_err(UCLASS_VIDEO_CONSOLE, &console);
	if (ret) {
		printf("Umi menu: no video console (%d)\n", ret);
		return CMD_RET_FAILURE;
	}
	video = dev_get_parent(console);
	display = dev_get_uclass_priv(video);
	text = dev_get_uclass_priv(console);
	if (text->rows <= FIRST_ROW + ARRAY_SIZE(menu_items) * ITEM_ROWS + 1 ||
	    text->cols < 39)
		return CMD_RET_FAILURE;

	/* The ABL framebuffer and the FTS521 both use native portrait axes. */
	ret = -EINVAL;
	if (display->xsize == UMI_TOUCH_WIDTH &&
	    display->ysize == UMI_TOUCH_HEIGHT)
		ret = umi_touch_get(&touch, &stage);
	if (ret)
		snprintf(touch_status, sizeof(touch_status),
			 "Touch unavailable: %s (%d)", stage, ret);

	draw_menu(console, selected, touch != NULL, message, touch_status);
	for (;;) {
		int key = cli_ch_process(&keys, tstc() ? getchar() : 0);
		int picked = -1;
		unsigned int i;

		if (key == 'q' || key == CTL_CH('c'))
			return CMD_RET_SUCCESS;
		if (key == CTL_CH('p') || key == 'k')
			selected = selected <= 0 ? ARRAY_SIZE(menu_items) - 1 :
				   selected - 1;
		else if (key == CTL_CH('n') || key == 'j')
			selected = (selected + 1) % ARRAY_SIZE(menu_items);
		else if (key == '\n')
			picked = selected;

#ifdef UMI_RECOVERY_MENU
		if (key)
			auto_boot = false;
		if (auto_boot && get_timer(menu_start) >= 5000) {
			auto_boot = false;
			picked = 0;
		}
#endif

		for (i = 0; touch && picked < 0 && i < FIFO_DEPTH; i++) {
			struct umi_touch_event event;

			ret = umi_touch_read(touch, &event);
			if (!ret)
				break;
			if (ret == -EAGAIN)
				continue;
			if (ret < 0) {
				snprintf(touch_status, sizeof(touch_status),
					 "Touch unavailable: FIFO read (%d)", ret);
				touch = NULL;
				draw_menu(console, selected, false, message, touch_status);
				break;
			}
#ifdef UMI_RECOVERY_MENU
			if (event.type == UMI_TOUCH_DOWN)
				auto_boot = false;
#endif
			picked = track_tap(&tap, &event, text->y_charsize, display->rot);
		}

		if (picked >= 0) {
			const char *source = menu_items[picked].source;

			if (!source)
				return CMD_RET_SUCCESS;
			selected = picked;
			draw_menu(console, selected, touch != NULL, "Scanning for EFI...",
				  touch_status);
			ret = boot_from(source);
			printf("Umi menu: %s EFI returned (%d)\n", source, ret);
			message = ret == -ENODEV ? "No EFI boot entry found" :
				  "EFI boot returned. See serial log";
			tap = (struct umi_tap){ .item = -1 };
			draw_menu(console, selected, touch != NULL, message, touch_status);
		} else if (key == CTL_CH('p') || key == CTL_CH('n') ||
			   key == 'k' || key == 'j') {
			draw_menu(console, selected, touch != NULL, message, touch_status);
		}
		mdelay(10);
	}
}

U_BOOT_CMD(umi_menu, 1, 0, do_umi_menu,
	   "open the Xiaomi Umi touch and button EFI menu", "");
