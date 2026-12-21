/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <errno.h>

#define BQ_WD_TIMEOUT_FLAG (1U << 3)
#define dev_info(...) ((void)0)
#define dev_warn(...) ((void)0)

struct bq25970_sample {
	unsigned int fault, latched, status, watchdog;
	bool hardware_fault, enabled, switching;
};
struct bq25970_device {
	struct bq25970_sample cached;
};

static struct bq25970_sample hardware;
static int read_error, reads;

static int bq25970_read_sample(struct bq25970_device *bq,
			       struct bq25970_sample *sample)
{
	reads++;
	*sample = hardware;
	sample->watchdog |= bq->cached.watchdog & BQ_WD_TIMEOUT_FLAG;
	bq->cached = *sample;
	return read_error;
}

#include "../drivers/power/wired/bq25970-boot-watchdog.h"

static struct bq25970_sample boot = {
	.watchdog = BQ_WD_TIMEOUT_FLAG, .hardware_fault = true,
};

int main(void)
{
	struct bq25970_device bq;
	struct bq25970_sample first;

	bq.cached = first = boot;
	assert(!bq25970_check_boot_watchdog(&bq, &first));
	assert(reads == 1 && !bq.cached.hardware_fault && !bq.cached.watchdog);

	first = boot;
	first.fault = 1;
	bq.cached = first;
	assert(!bq25970_check_boot_watchdog(&bq, &first));
	assert(reads == 1 && bq.cached.hardware_fault);
	first = boot;
	first.latched = 1;
	assert(!bq25970_check_boot_watchdog(&bq, &first));
	first = boot;
	first.status = 1;
	assert(!bq25970_check_boot_watchdog(&bq, &first));
	first = boot;
	first.enabled = true;
	assert(!bq25970_check_boot_watchdog(&bq, &first));
	first = boot;
	first.switching = true;
	assert(!bq25970_check_boot_watchdog(&bq, &first));
	assert(reads == 1);

	first = boot;
	bq.cached = first;
	hardware.hardware_fault = true;
	hardware.fault = 1;
	assert(!bq25970_check_boot_watchdog(&bq, &first));
	assert(bq.cached.fault && bq.cached.hardware_fault && bq.cached.watchdog);
	hardware = (struct bq25970_sample){ .watchdog = BQ_WD_TIMEOUT_FLAG,
		.hardware_fault = true };
	bq.cached = first;
	assert(!bq25970_check_boot_watchdog(&bq, &first));
	assert(bq.cached.hardware_fault && bq.cached.watchdog);
	hardware = (struct bq25970_sample){ .switching = true };
	bq.cached = first;
	assert(bq25970_check_boot_watchdog(&bq, &first) == -EIO);
	assert(bq.cached.hardware_fault && bq.cached.watchdog);
	hardware = (struct bq25970_sample){ 0 };
	read_error = -ENXIO;
	bq.cached = first;
	assert(bq25970_check_boot_watchdog(&bq, &first) == -ENXIO);
	assert(bq.cached.hardware_fault && bq.cached.watchdog);
	return 0;
}
