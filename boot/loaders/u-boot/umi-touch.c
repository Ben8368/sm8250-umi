// SPDX-License-Identifier: GPL-2.0-only
/*
 * Xiaomi Umi CSOT FTS521 input for U-Boot, using resident controller firmware.
 * The reset, ID and FIFO protocol follow the project's umi-st-fts Linux
 * candidate. The driver does not write controller firmware or configuration.
 */

#include <asm/gpio.h>
#include <dm.h>
#include <dm/device-internal.h>
#include <i2c.h>
#include <linux/delay.h>
#include <linux/err.h>
#include <power/regulator.h>

#include "umi-touch.h"

#define FTS_EVENT_SIZE		8
#define FTS_READY		0x03
#define FTS_ENTER		0x13
#define FTS_MOVE		0x23
#define FTS_LEAVE		0x33
#define FTS_READ_EVENT		0x86
#define FTS_ID_HIGH		0x36
#define FTS_ID_LOW		0x39

struct umi_fts {
	struct gpio_desc *irq;
	u16 addr;
};

struct umi_fts_plat {
	const char *stage;
};

static int fts_read(struct udevice *dev, u8 *cmd, int cmd_len, u8 *buf, int len)
{
	struct umi_fts *fts = dev_get_priv(dev);
	struct i2c_msg msgs[] = {
		{ .addr = fts->addr, .len = cmd_len, .buf = cmd },
		{ .addr = fts->addr, .flags = I2C_M_RD, .len = len, .buf = buf },
	};

	return dm_i2c_xfer(dev, msgs, ARRAY_SIZE(msgs));
}

static int fts_read_event(struct udevice *dev, u8 *buf)
{
	u8 cmd = FTS_READ_EVENT;

	return fts_read(dev, &cmd, sizeof(cmd), buf, FTS_EVENT_SIZE);
}

static int fts_start(struct udevice *dev, struct gpio_desc *reset)
{
	struct umi_fts *fts = dev_get_priv(dev);
	struct umi_fts_plat *plat = dev_get_plat(dev);
	u8 read_id[] = { 0xfa, 0x20, 0, 0, 0 };
	u8 scan[] = { 0xa0, 0, 1 };
	struct i2c_msg scan_msg = {
		.addr = fts->addr, .len = sizeof(scan), .buf = scan,
	};
	u8 event[FTS_EVENT_SIZE], id[2];
	int i, ret;

	plat->stage = "reset";
	ret = dm_gpio_set_value(reset, 1);
	if (ret)
		return ret;
	mdelay(10);
	ret = dm_gpio_set_value(reset, 0);
	if (ret)
		return ret;

	plat->stage = "controller ready";
	for (i = 0; i < 30; i++) {
		mdelay(10);
		ret = fts_read_event(dev, event);
		if (ret && ret != -EREMOTEIO)
			return ret;
		if (!ret && event[0] == FTS_READY)
			break;
	}
	if (i == 30)
		return -ETIMEDOUT;

	plat->stage = "controller ID";
	ret = fts_read(dev, read_id, sizeof(read_id), id, sizeof(id));
	if (ret)
		return ret;
	if (id[0] != FTS_ID_HIGH || id[1] != FTS_ID_LOW)
		return -ENODEV;

	plat->stage = "enable scanning";
	return dm_i2c_xfer(dev, &scan_msg, 1);
}

static int fts_probe(struct udevice *dev)
{
	static const char *const supplies[] = {
		"vdd-supply", "avdd-supply", "boost-supply",
	};
	struct umi_fts *fts = dev_get_priv(dev);
	struct umi_fts_plat *plat = dev_get_plat(dev);
	struct udevice *rails[ARRAY_SIZE(supplies)];
	bool enabled[ARRAY_SIZE(supplies)] = {};
	struct gpio_desc *reset;
	int i, ret;

	plat->stage = "I2C address";
	fts->addr = dev_read_u32_default(dev, "reg", 0);
	if (fts->addr != 0x49)
		return -EINVAL;

	plat->stage = "IRQ GPIO";
	fts->irq = devm_gpiod_get(dev, "irq", GPIOD_IS_IN);
	if (IS_ERR(fts->irq))
		return PTR_ERR(fts->irq);
	plat->stage = "reset GPIO";
	reset = devm_gpiod_get(dev, "reset", GPIOD_IS_OUT);
	if (IS_ERR(reset))
		return PTR_ERR(reset);

	for (i = 0; i < ARRAY_SIZE(supplies); i++) {
		plat->stage = supplies[i];
		ret = device_get_supply_regulator(dev, supplies[i], &rails[i]);
		if (ret)
			goto unwind;
		ret = regulator_get_enable(rails[i]);
		if (ret < 0)
			goto unwind;
		if (ret)
			continue;
		ret = regulator_set_enable(rails[i], true);
		if (ret)
			goto unwind;
		enabled[i] = true;
	}
	ret = fts_start(dev, reset);
	if (!ret)
		return 0;

unwind:
	while (i--)
		if (enabled[i])
			regulator_set_enable(rails[i], false);
	return ret;
}

int umi_touch_read(struct udevice *dev, struct umi_touch_event *event)
{
	struct umi_fts *fts = dev_get_priv(dev);
	u8 data[FTS_EVENT_SIZE];
	int ret;

	ret = dm_gpio_get_value(fts->irq);
	if (ret <= 0)
		return ret;
	ret = fts_read_event(dev, data);
	if (ret)
		return ret;

	event->slot = data[1] >> 4;
	event->x = data[2] | ((data[3] & 0x0f) << 8);
	event->y = (data[3] >> 4) | (data[4] << 4);
	switch (data[0]) {
	case FTS_ENTER:
		event->type = UMI_TOUCH_DOWN;
		break;
	case FTS_MOVE:
		event->type = UMI_TOUCH_MOVE;
		break;
	case FTS_LEAVE:
		event->type = UMI_TOUCH_UP;
		break;
	case FTS_READY:
		event->type = UMI_TOUCH_CANCEL;
		return 1;
	default:
		return data[0] ? -EAGAIN : 0;
	}

	return event->slot < 10 ? 1 : -EAGAIN;
}

static const struct udevice_id umi_fts_ids[] = {
	{ .compatible = "st,fts" },
	{ }
};

U_BOOT_DRIVER(umi_fts) = {
	.name = "umi_fts",
	.id = UCLASS_MISC,
	.of_match = umi_fts_ids,
	.probe = fts_probe,
	.plat_auto = sizeof(struct umi_fts_plat),
	.priv_auto = sizeof(struct umi_fts),
};

int umi_touch_get(struct udevice **devp, const char **stage)
{
	struct udevice *dev;
	struct uclass *uc;
	int ret;

	*stage = "FTS device";
	ret = uclass_get(UCLASS_MISC, &uc);
	if (ret)
		return ret;

	uclass_foreach_dev(dev, uc) {
		struct umi_fts_plat *plat;

		if (dev->driver != DM_DRIVER_GET(umi_fts))
			continue;

		plat = dev_get_plat(dev);
		plat->stage = "I2C bus probe";
		ret = device_probe(dev);
		*stage = plat->stage;
		if (!ret)
			*devp = dev;
		return ret;
	}

	return -ENODEV;
}
