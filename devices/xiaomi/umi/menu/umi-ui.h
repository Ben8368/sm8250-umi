/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef UMI_UI_H
#define UMI_UI_H

/* CSOT in landscape, with the USB port on the left. */
#define UMI_WIDTH 2340
#define UMI_HEIGHT 1080
#define UMI_PAGE_LINES 10
#define UMI_SEP "  \177  " /* Middle dot in the menu font */

enum umi_icon {
	UMI_DISK, UMI_SHIELD, UMI_USB, UMI_CONSOLE,
	UMI_BACK, UMI_TREE, UMI_RESTART, UMI_NEXT,
};

struct umi_screen {
	unsigned int *pixels;
	int stride; /* pixels between native portrait scanlines */
	int bgr;
};

struct umi_item {
	const char *label;
	enum umi_icon icon;
	int action;
};

struct umi_page {
	const char *title;
	const struct umi_item *items;
	int count;
};

void umi_draw(const struct umi_screen *screen, const struct umi_page *page,
	      int selected, const char *hint, const char *status);
int umi_hit(const struct umi_page *page, int native_x, int native_y);
void umi_details(const struct umi_screen *screen, const char *title,
		 const char *const *lines, int count, const char *hint);

#endif
