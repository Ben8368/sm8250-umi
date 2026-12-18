// SPDX-License-Identifier: AGPL-3.0-only
/* Replay the 72% finish-stage sample and model the next ADC conversion. */
static void finish_run(void)
{
	reset();
	bms.prop[POWER_SUPPLY_PROP_CAPACITY] = 72;
	bms.prop[POWER_SUPPLY_PROP_VOLTAGE_NOW] = 4269000;
	adc(4, 4269);
	run();
	assert(c.request_ma == 1100 && c.power.target_mw == 10000);
	c.request_mv = 8820;
	pd.prop[POWER_SUPPLY_PROP_VOLTAGE_NOW] = 8820000;
	bms.prop[POWER_SUPPLY_PROP_CURRENT_NOW] = 1371000;
	adc(4, 4243);
	adc(1, 8589);
	adc(0, 1118);
}

static void test_current_backoff(void)
{
	finish_run();
	int writes = voltage_requests, limits = current_requests;
	ibus_first = 914;
	tick();
	assert(c.state == PPS_RUN && claim_owned && c.request_mv == 8800);
	assert(voltage_requests == writes + 1 && current_requests == limits);
	assert(c.request_ma == 1100 && !fixed_count);

	/* The same correction applies to an excursion first seen after a request. */
	finish_run();
	adc(0, 914);
	ibus_first = 1118;
	ibus_second = 1100;
	vbus_request_drop = 231;
	clock_ms = c.last_pps_request_ms + UMI_PPS_REFRESH_MS;
	tick();
	assert(c.state == PPS_RUN && c.request_mv == 8800 && !ibus_first);
	assert(c.request_ma == 1100 && voltage_requests == writes + 2);

	for (int fault = 0; fault < 10; fault++) {
		finish_run();
		switch (fault) {
		case 0: break; /* IBUS stays high after the single correction. */
		case 1: adc(0, 1170); break; /* Exceeds the 10 W budget. */
		case 2: regs[0x11] |= BIT(6); break;
		case 3: regs[0x0d] |= BIT(4); break;
		case 4: regs[0x0a] |= BIT(5); break;
		case 5: fail_request = 1; break;
		case 6: adc(0, -1); break;
		case 7: pd.prop[POWER_SUPPLY_PROP_VOLTAGE_MIN] = 8820000; break;
		case 8: ibus_first = 914; bus_fault_during_request = BIT(4); break;
		case 9: ibus_first = 914; hot_during_request = 1; break;
		}
		tick();
		assert(c.state == PPS_FAULT && !claim_owned && fixed_count == 1);
		assert(voltage_requests == writes + (fault == 0 || fault == 5 || fault >= 8));
	}
	/* Isolate the inclusive CL accuracy edge from power and absolute limits. */
	for (int delta = 150; delta <= 151; delta++) {
		reset();
		run();
		c.request_ma = 2000;
		pd.prop[POWER_SUPPLY_PROP_CURRENT_NOW] = 2000000;
		adc(0, 2000 + delta);
		ibus_first = 1900;
		clock_ms += 1500;
		tick();
		assert(c.state == (delta == 150 ? PPS_RUN : PPS_FAULT));
		assert(c.request_ma == 2000 && current_requests == limits);
	}
}

static void test_connector_timeout(void)
{
	reset();
	run();
	thermal_fail = 2;
	thermal_errno = -ETIMEDOUT;
	tick();
	assert(c.state == PPS_SENSOR_WAIT && !claim_owned && !smb_fault);
	assert(!(regs[0x0c] & BIT(7)) && fixed_count == 1);
	thermal_fail = 0;
	clock_ms = c.sensor_next_sample_ms - 1;
	tick();
	assert(!c.sensor_good_samples);
	for (int i = 0; i < 3; i++) {
		clock_ms = c.sensor_next_sample_ms;
		tick();
		assert(!claim_owned);
	}
	assert(c.state == PPS_WAIT_PLUG);
	begin();
	assert(c.state == PPS_SETTLE && enable_count == 1);
}

static void test_pump_startup_transient(void)
{
	reset();
	begin();
	clock_ms += 200;
	tick();
	assert(c.state == PPS_RUN && claim_owned && enable_count == 1);
	startup_transient_status = 2;
	startup_transient_control = 2;
	clock_ms += 200;
	tick();
	assert(c.state == PPS_RUN && claim_owned && !fixed_count);

	/* The same raw combination after the bounded window is a fault. */
	reset();
	begin();
	clock_ms += 200;
	tick();
	assert(c.state == PPS_RUN && enable_count == 1);
	startup_transient_status = 2;
	startup_transient_control = 2;
	clock_ms = c.startup_grace_deadline;
	tick();
	assert(c.state == PPS_FAULT && !claim_owned && fixed_count == 1);

	/* A real protection bit is never masked by the startup exception. */
	reset();
	begin();
	clock_ms += 200;
	tick();
	assert(c.state == PPS_RUN && enable_count == 1);
	startup_transient_status = 2;
	startup_transient_control = 2;
	regs[0x10] = BIT(0);
	clock_ms += 200;
	tick();
	assert(c.state == PPS_FAULT && !claim_owned && fixed_count == 1);
}
