/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef UMI_TOUCH_H
#define UMI_TOUCH_H

struct udevice;

enum umi_touch_event_type {
	UMI_TOUCH_CANCEL,
	UMI_TOUCH_DOWN,
	UMI_TOUCH_MOVE,
	UMI_TOUCH_UP,
};

struct umi_touch_event {
	enum umi_touch_event_type type;
	unsigned int slot;
	unsigned int x;
	unsigned int y;
};

#define UMI_TOUCH_WIDTH	1080
#define UMI_TOUCH_HEIGHT	2340

int umi_touch_get(struct udevice **devp, const char **stage);
int umi_touch_read(struct udevice *dev, struct umi_touch_event *event);

#endif
