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

#include "umi-menu.h"
#include "umi-touch.h"

#define FIFO_DEPTH	32

struct umi_tap {
	unsigned int contacts;
	int item;
};

static int track_tap(struct umi_tap *tap, const struct umi_touch_event *event,
		     const struct umi_page *page)
{
	unsigned int contact = BIT(event->slot);
	int item = umi_hit(page, event->x, event->y);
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

static void draw_menu(struct udevice *video, const struct umi_page *page,
		      int selected, bool touch, const char *status)
{
	struct video_priv *display = dev_get_uclass_priv(video);
	struct umi_screen screen = {
		.pixels = display->fb,
		.stride = display->line_length / 4,
		.bgr = display->format == VIDEO_X8B8G8R8,
	};

	umi_draw(&screen, page, selected, touch ? UMI_TOUCH_KEYS : UMI_KEYS, status);
	video_damage(video, 0, 0, display->xsize, display->ysize);
	video_sync(video, true);
}

static int boot_from(const char *source)
{
#ifdef UMI_RECOVERY_MENU
	if (!strcmp(source, "fnos"))
		return run_command("run umi_default", 0);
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
	struct video_priv *display;
	const char *stage = "FTS";
	char touch_status[64] = "";
	const char *message = touch_status;
	int selected = 0;
	int ret;
#ifdef UMI_RECOVERY_MENU
	const struct umi_page *page = &main_page;
	ulong menu_start;
	bool auto_boot = true;
#else
	const struct umi_page *page = &efi_page;
#endif

	ret = uclass_first_device_err(UCLASS_VIDEO_CONSOLE, &console);
	if (ret) {
		printf("Umi menu: no video console (%d)\n", ret);
		return CMD_RET_FAILURE;
	}
	video = dev_get_parent(console);
	display = dev_get_uclass_priv(video);
	if (!display->fb || display->rot != 3 || display->bpix != VIDEO_BPP32 ||
	    display->xsize != UMI_HEIGHT || display->ysize != UMI_WIDTH ||
	    display->line_length < 4 * UMI_HEIGHT || display->line_length % 4 ||
	    display->line_length > display->fb_size / UMI_WIDTH ||
	    (display->format != VIDEO_X8R8G8B8 && display->format != VIDEO_X8B8G8R8)) {
		printf("Umi menu: unsupported framebuffer\n");
		return CMD_RET_FAILURE;
	}

	ret = umi_touch_get(&touch, &stage);
	if (ret)
		snprintf(touch_status, sizeof(touch_status),
			 "Touch unavailable: %s (%d)", stage, ret);

	draw_menu(video, page, selected, touch != NULL, message);
#ifdef UMI_RECOVERY_MENU
	menu_start = get_timer(0);
#endif
	for (;;) {
		int key = cli_ch_process(&keys, tstc() ? getchar() : 0);
		int picked = -1;
		bool redraw = false;
		unsigned int i;

		if (key == 'q' || key == CTL_CH('c'))
			break;
		if (key == CTL_CH('p') || key == 'k') {
			selected = (selected + page->count - 1) % page->count;
			redraw = true;
		} else if (key == CTL_CH('n') || key == 'j') {
			selected = (selected + 1) % page->count;
			redraw = true;
		} else if (key == '\n') {
			picked = selected;
		}

#ifdef UMI_RECOVERY_MENU
		if (key)
			auto_boot = false;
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
				message = touch_status;
				redraw = true;
				break;
			}
#ifdef UMI_RECOVERY_MENU
			if (event.type == UMI_TOUCH_DOWN)
				auto_boot = false;
#endif
			picked = track_tap(&tap, &event, page);
		}
#ifdef UMI_RECOVERY_MENU
		if (auto_boot && get_timer(menu_start) >= 5000) {
			auto_boot = false;
			picked = 0;
		}
#endif
		if (picked >= 0) {
			int action = page->items[picked].action;
			const char *source, *progress;

			tap = (struct umi_tap){ .item = -1 };
			if (action == CONSOLE)
				break;
#ifdef UMI_RECOVERY_MENU
			if (action == SHOW_EFI || action == MAIN_MENU) {
				page = action == SHOW_EFI ? &efi_page : &main_page;
				selected = action == SHOW_EFI ? 0 : main_page.count - 1;
				message = touch_status;
				draw_menu(video, page, selected, touch != NULL, message);
				continue;
			}
#endif
			switch (action) {
			case BOOT_FNOS:
				source = "fnos";
				progress = "Starting fnOS...";
				break;
			case BOOT_RECOVERY:
				source = "recovery";
				progress = "Starting Umi Recovery...";
				break;
			default:
				source = action == BOOT_USB ? "usb" : "scsi";
				progress = "Scanning for EFI...";
				break;
			}
			selected = picked;
			draw_menu(video, page, selected, touch != NULL, progress);
			ret = boot_from(source);
			printf("Umi menu: %s EFI returned (%d)\n", source, ret);
			message = ret == -ENODEV ? "No EFI boot entry found" :
				  "Boot returned. See serial log";
			redraw = true;
		}
		if (redraw)
			draw_menu(video, page, selected, touch != NULL, message);
		mdelay(10);
	}
	vidconsole_clear_and_reset(console);
	return CMD_RET_SUCCESS;
}

U_BOOT_CMD(umi_menu, 1, 0, do_umi_menu,
	   "open the Xiaomi Umi touch and button EFI menu", "");
