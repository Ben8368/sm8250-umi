// SPDX-License-Identifier: GPL-2.0-only
/* Freestanding renderer shared by the Umi bootloader and Linux Recovery. */
#include "umi-ui.h"

struct mask {
	unsigned int offset;
	signed char left, top;
	unsigned char width, height, advance;
};

#include "umi-assets.h"

#define BACKGROUND 0x131926
#define CARD       0x202937
#define FOCUS      0x3168e6
#define WHITE      0xf8fafc
#define MUTED      0xa4adbd
#define DIVIDER    0x394455
#define INSET      72
#define RADIUS     28

static unsigned int native(const struct umi_screen *s, unsigned int rgb)
{
	if (s->bgr)
		rgb = ((rgb >> 16) & 255) | (rgb & 0xff00) | ((rgb & 255) << 16);
	return 0xff000000 | rgb;
}

/* Rotation 3 maps a landscape column onto one contiguous physical row. */
static unsigned int *column(const struct umi_screen *s, int x)
{
	return s->pixels + (UMI_WIDTH - 1 - x) * s->stride;
}

static void box(const struct umi_screen *s, int x, int y, int w, int h,
		unsigned int color)
{
	int i, j;

	color = native(s, color);
	for (i = x; i < x + w; i++) {
		unsigned int *p = column(s, i) + y;

		for (j = 0; j < h; j++)
			*p++ = color;
	}
}

static unsigned int blend(unsigned int fg, unsigned int bg, int a)
{
	unsigned int rb, g;

	rb = (fg & 0xff00ff) * a + (bg & 0xff00ff) * (256 - a);
	g = (fg & 0xff00) * a + (bg & 0xff00) * (256 - a);
	return 0xff000000 | ((rb >> 8) & 0xff00ff) | ((g >> 8) & 0xff00);
}

static void stamp(const struct umi_screen *s, int x, int y,
		  const struct mask *m, unsigned int color, unsigned int bg)
{
	const unsigned char *alpha = coverage + m->offset;
	int i, j;

	x += m->left;
	y += m->top;
	color = native(s, color);
	bg = native(s, bg);
	for (i = 0; i < m->width; i++) {
		unsigned int *p;

		if (x + i < 0 || x + i >= UMI_WIDTH)
			continue;
		p = column(s, x + i);
		for (j = 0; j < m->height; j++) {
			int a = alpha[j * m->width + i];

			if (a && y + j >= 0 && y + j < UMI_HEIGHT)
				p[y + j] = blend(color, bg, a + (a >> 7));
		}
	}
}

static const struct mask *glyph(const struct mask *font, unsigned char ch)
{
	return font + (ch >= 32 && ch <= 127 ? ch : '?');
}

static void text(const struct umi_screen *s, const struct mask *font,
		 int x, int baseline, const char *str, unsigned int fg, unsigned int bg)
{
	const char *p;

	if (x < 0) {
		int width = 0;

		for (p = str; *p; p++)
			width += glyph(font, *p)->advance;
		x = width > UMI_WIDTH - 2 * INSET ? INSET : (UMI_WIDTH - width) / 2;
	}
	for (; *str; str++) {
		const struct mask *m = glyph(font, *str);

		if (x + m->advance > UMI_WIDTH - INSET)
			break;
		stamp(s, x, baseline, m, fg, bg);
		x += m->advance;
	}
}

static int card_height(const struct umi_page *page)
{
	return page->count == 4 ? 130 : 170;
}

static int card_top(const struct umi_page *page, int index)
{
	return page->count == 4 ? 300 + index * 158 : 308 + index * 208;
}

/* Corner pixels use the same circle as the touch boundary. */
static int corner(int x, int y)
{
	int dx = 2 * (RADIUS - x) - 1;
	int dy = 2 * (RADIUS - y) - 1;
	int distance = dx * dx + dy * dy - 4 * RADIUS * RADIUS;

	if (distance >= 4 * RADIUS)
		return 0;
	if (distance <= -4 * RADIUS)
		return 256;
	return 128 - distance * 32 / RADIUS;
}

int umi_hit(const struct umi_page *page, int native_x, int native_y)
{
	int x, i;

	if (native_x < 0 || native_x >= UMI_HEIGHT ||
	    native_y < INSET || native_y >= UMI_WIDTH - INSET)
		return -1;
	x = (native_y < UMI_WIDTH / 2 ? native_y : UMI_WIDTH - 1 - native_y) - INSET;
	for (i = 0; i < page->count; i++) {
		int h = card_height(page);
		int y = native_x - card_top(page, i);

		if (y < 0 || y >= h)
			continue;
		if (y >= h / 2)
			y = h - 1 - y;
		if (x < RADIUS && y < RADIUS && corner(x, y) < 128)
			return -1;
		return i;
	}
	return -1;
}

static void card(const struct umi_screen *s, int top, int height,
		 const struct umi_item *item, int active)
{
	unsigned int bg = active ? FOCUS : CARD;
	int cy = top + height / 2;
	int x, y;

	box(s, INSET, top, UMI_WIDTH - 2 * INSET, height, bg);
	for (x = 0; x < RADIUS; x++) {
		unsigned int *left = column(s, INSET + x) + top;
		unsigned int *right = column(s, UMI_WIDTH - 1 - INSET - x) + top;

		for (y = 0; y < RADIUS; y++) {
			unsigned int c = native(s, blend(bg, BACKGROUND, corner(x, y)));

			left[y] = right[y] = c;
			left[height - 1 - y] = right[height - 1 - y] = c;
		}
	}
	stamp(s, INSET + 76, cy, &icons[item->icon], active ? WHITE : 0xcfd6e1, bg);
	text(s, label, INSET + 138, cy + 19, item->label, WHITE, bg);
	if (active)
		stamp(s, UMI_WIDTH - INSET - 72, cy, &icons[UMI_NEXT], WHITE, bg);
}

static void header(const struct umi_screen *s, const char *title)
{
	box(s, 0, 0, UMI_WIDTH, UMI_HEIGHT, BACKGROUND);
	text(s, heading, -1, 160, title, 0xedeff4, BACKGROUND);
	box(s, INSET, 239, UMI_WIDTH - 2 * INSET, 3, DIVIDER);
}

void umi_draw(const struct umi_screen *s, const struct umi_page *page,
	      int selected, const char *hint, const char *status)
{
	int i;

	header(s, page->title);
	for (i = 0; i < page->count; i++)
		card(s, card_top(page, i), card_height(page), &page->items[i], i == selected);
	if (status && *status)
		text(s, small, -1, 967, status, WHITE, BACKGROUND);
	text(s, small, -1, status && *status ? 1032 : 998, hint, MUTED, BACKGROUND);
}

void umi_details(const struct umi_screen *s, const char *title,
		 const char *const *lines, int count, const char *hint)
{
	int i;

	header(s, title);
	box(s, INSET, 292, UMI_WIDTH - 2 * INSET, 610, CARD);
	for (i = 0; i < count && i < UMI_PAGE_LINES; i++)
		text(s, small, INSET + 38, 347 + 58 * i, lines[i], WHITE, CARD);
	text(s, small, -1, 998, hint, MUTED, BACKGROUND);
}
