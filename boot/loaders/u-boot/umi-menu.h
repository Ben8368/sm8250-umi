/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef UMI_MENU_H
#define UMI_MENU_H

#include "umi-ui.h"

enum menu_action {
	BOOT_FNOS, BOOT_RECOVERY, SHOW_EFI, BOOT_USB, BOOT_INTERNAL, CONSOLE, MAIN_MENU,
};

#ifdef UMI_RECOVERY_MENU
static const struct umi_item main_items[] = {
	{ "Boot fnOS", UMI_DISK, BOOT_FNOS },
	{ "Umi Recovery", UMI_SHIELD, BOOT_RECOVERY },
	{ "Standard EFI Boot", UMI_USB, SHOW_EFI },
};

static const struct umi_page main_page = {
	"Umi U-Boot", main_items, ARRAY_SIZE(main_items),
};
#endif

static const struct umi_item efi_items[] = {
	{ "Boot USB EFI", UMI_USB, BOOT_USB },
	{ "Boot internal EFI", UMI_DISK, BOOT_INTERNAL },
	{ "U-Boot console", UMI_CONSOLE, CONSOLE },
#ifdef UMI_RECOVERY_MENU
	{ "Back", UMI_BACK, MAIN_MENU },
#endif
};

static const struct umi_page efi_page = {
#ifdef UMI_RECOVERY_MENU
	"Standard EFI Boot",
#else
	"Umi U-Boot",
#endif
	efi_items, ARRAY_SIZE(efi_items),
};

#define UMI_KEYS "Volume keys" UMI_SEP "Power"
#define UMI_TOUCH_KEYS "Touch" UMI_SEP UMI_KEYS

#endif
