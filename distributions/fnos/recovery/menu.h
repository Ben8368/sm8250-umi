/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef UMI_RECOVERY_MENU_H
#define UMI_RECOVERY_MENU_H

#include "umi-ui.h"

enum recovery_action { INVENTORY, TOPOLOGY, RESTART };

static const struct umi_item recovery_items[] = {
	{ "List block devices", UMI_DISK, INVENTORY },
	{ "Storage topology", UMI_TREE, TOPOLOGY },
	{ "Reboot", UMI_RESTART, RESTART },
};

static const struct umi_page recovery_page = {
	"Umi Recovery", recovery_items, sizeof(recovery_items) / sizeof(recovery_items[0]),
};

#define RECOVERY_KEYS "Volume keys" UMI_SEP "Power"

#endif
