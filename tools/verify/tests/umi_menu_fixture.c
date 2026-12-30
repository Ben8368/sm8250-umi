// SPDX-License-Identifier: GPL-2.0-only
/* Exercise the exact menu definitions and rotated pixel layout on the host. */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#define UMI_RECOVERY_MENU
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#include "umi-menu.h"
#include "menu.h"

#define STRIDE (UMI_HEIGHT + 8)
static unsigned int frame[UMI_WIDTH][STRIDE];
static struct umi_screen screen = { &frame[0][0], STRIDE, 0 };

static void check(const struct umi_page *page, int active)
{
	int x, y;

	memset(frame, 0, sizeof(frame));
	umi_draw(&screen, page, active, UMI_TOUCH_KEYS, "");
	for (x = 0; x < UMI_WIDTH; x++) {
		for (y = UMI_HEIGHT; y < STRIDE; y++)
			assert(!frame[x][y]);
	}
	for (y = 0; y < UMI_HEIGHT; y++) {
		int hit = umi_hit(page, y, UMI_WIDTH / 2);
		unsigned int color = frame[UMI_WIDTH / 2][y];

		if (hit >= 0)
			assert(color == (hit == active ? 0xff3168e6 : 0xff202937));
		else
			assert(color != 0xff3168e6 && color != 0xff202937);
	}
}

int main(int argc, char **argv)
{
	int x, y;

	check(&main_page, 0);
	check(&efi_page, 3);
	check(&recovery_page, 1);
	assert(umi_hit(&main_page, 308, 72) == -1);
	assert(umi_hit(&main_page, 393, 71) == -1);
	assert(umi_hit(&main_page, 393, 72) == 0);
	assert(umi_hit(&main_page, 393, UMI_WIDTH - 72) == -1);
	assert(umi_hit(&main_page, 484, 1100) == -1);
	assert(umi_hit(&main_page, 601, 1100) == 1);
	assert(umi_hit(&main_page, 809, 1100) == 2);
	assert(umi_hit(&efi_page, 839, 1100) == 3);
	assert(umi_hit(&efi_page, UMI_HEIGHT, 200) == -1);
	assert(main_page.items[2].action == SHOW_EFI);
	assert(efi_page.items[3].action == MAIN_MENU);
	screen.bgr = 1;
	umi_draw(&screen, &main_page, 0, UMI_KEYS, "Touch unavailable");
	assert(frame[1100][393] == 0xffe66831);
	if (argc == 1)
		return 0;

	screen.bgr = 0;
	if (!strcmp(argv[1], "boot"))
		umi_draw(&screen, &main_page, 0, UMI_TOUCH_KEYS, "");
	else if (!strcmp(argv[1], "efi"))
		umi_draw(&screen, &efi_page, 0, UMI_TOUCH_KEYS, "");
	else if (!strcmp(argv[1], "recovery"))
		umi_draw(&screen, &recovery_page, 0, RECOVERY_KEYS, "");
	else
		return 1;
	printf("P6\n%d %d\n255\n", UMI_WIDTH, UMI_HEIGHT);
	for (y = 0; y < UMI_HEIGHT; y++) {
		for (x = UMI_WIDTH - 1; x >= 0; x--) {
			unsigned int pixel = frame[x][y];

			putchar(pixel >> 16 & 255);
			putchar(pixel >> 8 & 255);
			putchar(pixel & 255);
		}
	}
	return 0;
}
