/* SPDX-License-Identifier: GPL-2.0-only */
/* Acknowledge a consumed watchdog flag only during stopped probe. */
#ifndef UMI_BQ25970_BOOT_WATCHDOG_H
#define UMI_BQ25970_BOOT_WATCHDOG_H

static int bq25970_check_boot_watchdog(struct bq25970_device *bq,
				       const struct bq25970_sample *first)
{
	struct bq25970_sample next;
	int ret;

	/* Other faults and an active pump must retain their original state. */
	if (!(first->watchdog & BQ_WD_TIMEOUT_FLAG) || first->fault ||
	    first->latched || (first->status & 0xcb) || first->enabled ||
	    first->switching) {
		if (first->hardware_fault)
			dev_warn(bq->dev, "BQ25970 fault at probe: %02x/%02x status=%02x watchdog=%02x\n",
				 first->fault, first->latched, first->status, first->watchdog);
		return 0;
	}

	/* Probe has no IRQ or consumer yet. The watchdog flag is read-to-clear.
	 * Re-read hardware without the cached flag and restore it on any failure.
	 */
	bq->cached.watchdog &= ~BQ_WD_TIMEOUT_FLAG;
	bq->cached.hardware_fault = false;
	ret = bq25970_read_sample(bq, &next);
	if (ret || next.hardware_fault || next.enabled || next.switching) {
		bq->cached.watchdog |= BQ_WD_TIMEOUT_FLAG;
		bq->cached.hardware_fault = true;
		dev_warn(bq->dev, "BQ25970 watchdog recheck failed: rc=%d fault=%02x latched=%02x status=%02x\n",
			 ret, bq->cached.fault, bq->cached.latched, bq->cached.status);
		return ret ? ret : (next.enabled || next.switching ? -EIO : 0);
	}
	dev_info(bq->dev, "BQ25970 stopped at probe; cleared historical watchdog flag %02x\n",
		 first->watchdog);
	return 0;
}

#endif
