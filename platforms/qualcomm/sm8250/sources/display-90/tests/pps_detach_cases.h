// SPDX-License-Identifier: AGPL-3.0-only
/* Simulate the controller and cable state when a detach races a PPS read. */
static void pps_detach_during_online_read(struct power_supply *p,
		enum power_supply_property prop, int *reads_left)
{
	if (p != &pd || prop != POWER_SUPPLY_PROP_ONLINE || !*reads_left ||
	    --*reads_left)
		return;
	p->prop[POWER_SUPPLY_PROP_ONLINE] = 0;
	regs[0x0c] &= ~BIT(7);
	regs[0x0a] &= ~BIT(2);
	regs[0x0d] &= ~BIT(2); /* VBUS-present falls, VBAT-present remains. */
	/* ADCs can retain the last conversion while CHG_EN has already fallen. */
}

static void test_fixed_pd_handoff(void)
{
	for (int event = 0; event < 5; event++) {
		reset();
		pd.prop[POWER_SUPPLY_PROP_ONLINE] = PPS_FIXED;
		tick();
		clock_ms += 80;
		tick();
		assert(!claim_owned && !pps_activations && !suspended);
		clock_ms += 500;
		switch (event) {
		case 0: pd.prop[POWER_SUPPLY_PROP_ONLINE] = 0; break;
		case 1: pd.prop[POWER_SUPPLY_PROP_USB_TYPE] = POWER_SUPPLY_USB_TYPE_PD; break;
		case 2: fail_at = io_count + 1; break;
		case 3: pd.prop[POWER_SUPPLY_PROP_VOLTAGE_NOW] = 9000000; break;
		case 4: assert(!umi_pps_suspend(NULL) && !umi_pps_resume(NULL)); break;
		}
		tick();
		pd.prop[POWER_SUPPLY_PROP_ONLINE] = PPS_FIXED;
		pd.prop[POWER_SUPPLY_PROP_USB_TYPE] = POWER_SUPPLY_USB_TYPE_PD_PPS;
		pd.prop[POWER_SUPPLY_PROP_VOLTAGE_NOW] = 5000000;
		tick();
		clock_ms += UMI_PPS_FIXED_STABLE_MS - 1;
		tick();
		assert(!claim_owned && !pps_activations && !suspended);
		clock_ms++;
		tick();
		assert(c.state == PPS_SETTLE && claim_owned && pps_activations == 1);
	}
}

static void test_falling_vbus(void)
{
	/* Cold plug trace at 328.203 s. BQ stopped before PD ONLINE fell. */
	for (int fault = 0; fault < 10; fault++) {
		reset();
		run();
		regs[0x0c] &= ~BIT(7);
		regs[0x0a] = 0;
		regs[0x0d] = BIT(1);
		adc(1, 6373);
		adc(0, 920);
		adc(4, 4046);
		bms.prop[POWER_SUPPLY_PROP_VOLTAGE_NOW] = 4149000;
		bms.prop[POWER_SUPPLY_PROP_CURRENT_NOW] = 2742000;
		disconnect_after_online_reads = 4;
		switch (fault) {
		case 1: disconnect_after_online_reads = 0; break;
		case 2: smb_present = 1; break;
		case 3: regs[0x11] = BIT(6); break;
		case 4: regs[0x10] = BIT(7); break;
		case 5: regs[0x0d] |= BIT(5); break;
		case 6: adc(1, -1); break;
		case 7: adc(0, -1); break;
		case 8: adc(4, 3499); break;
		case 9: adc(1, c.request_mv + 201); break;
		}
		tick();
		assert(c.state == (fault ? PPS_FAULT : PPS_WAIT_PLUG));
		assert(c.last_error == (fault ? -ERANGE : 0) && smb_fault == !!fault);
		assert(!claim_owned && !c.stop_pending && release_count == 1);
	}
}

static void test_detach_during_request(void)
{
	test_fixed_pd_handoff();
	test_falling_vbus();
	/* The initial ONLINE and battery read succeed, then contract_caps
	 * observes a disconnected port. A live mismatch must still fault.
	 */
	reset();
	run();
	disconnect_after_online_reads = 3;
	tick();
	assert(c.state == PPS_WAIT_PLUG && !c.last_error && !claim_owned);
	reset();
	run();
	pd.prop[POWER_SUPPLY_PROP_VOLTAGE_NOW] -= 20000;
	tick();
	assert(c.state == PPS_FAULT && c.last_error == -EPROTO && !claim_owned);

	reset();
	run();
	disconnect_after_online_reads = 5;
	clock_ms += 200;
	tick();
	assert(c.state == PPS_WAIT_PLUG && c.last_error == 0 && !claim_owned &&
	       !c.stop_pending && !(regs[0x0c] & BIT(7)) && release_count == 1);
	/* A new source can start a new PPS session after clean detach. */
	regs[0x0d] |= BIT(2);
	begin();
	assert(c.state == PPS_SETTLE && enable_count == 1);
	clock_ms += 200;
	tick();
	assert(c.state == PPS_RUN && enable_count == 2);

	/* ONLINE=0 cannot hide a sensor error, a latch, a protection mismatch,
	 * a timeout, or an absolute limit violation from the same control cycle.
	 */
	for (int fault = 0; fault < 6; fault++) {
		reset();
		run();
		disconnect_after_online_reads = 2;
		if (fault == 0) fail_sensor = 1;
		if (fault == 1) regs[0x11] = BIT(6);
		if (fault == 2) bad_readback = 1;
		if (fault == 3) thermal_delay_ms = UMI_PPS_OPERATION_MS;
		if (fault == 4) adc(0, -1);
		if (fault == 5) adc(4, 3499);
		tick();
		assert(c.state == PPS_FAULT && c.last_error < 0 &&
		       !claim_owned && !c.stop_pending && !(regs[0x0c] & BIT(7)));
	}
	/* Stop failure retains exclusive ownership and retries before rearming. */
	reset();
	run();
	disconnect_after_online_reads = 5;
	fail_stop = 1;
	tick();
	assert(c.state == PPS_FAULT && c.stop_pending && claim_owned);
	fail_stop = 0;
	tick();
	assert(c.state == PPS_FAULT && !c.stop_pending && !claim_owned);
	tick();
	assert(c.state == PPS_WAIT_PLUG);
	/* TCPM may report loss while entering PPS or refreshing a RUN request. */
	for (int running = 0; running < 2; running++) {
		reset();
		if (running) run();
		fail_request = 2;
		disconnect_after_online_reads = 4;
		if (running) { clock_ms=c.last_pps_request_ms+UMI_PPS_REFRESH_MS; tick(); } else begin();
		assert(c.state == PPS_WAIT_PLUG && !c.last_error && !claim_owned &&
		       !c.pps && !c.stop_pending && !(regs[0x0c] & BIT(7)));
	}
	reset();
	run();
	fail_request = 2;
	clock_ms=c.last_pps_request_ms+UMI_PPS_REFRESH_MS;
	tick();
	assert(c.state == PPS_FAULT && c.last_error == -ENOTCONN && !claim_owned);
	/* Reproduce 150.775s: battery ONLINE is stale while BQ has stopped.
	 * Only a fresh TCPM offline read makes this a normal detach.
	 */
	for (int offline = 0; offline < 2; offline++) {
		reset();
		run();
		regs[0x0c] &= ~BIT(7);
		regs[0x0a] = 0;
		regs[0x0d] = BIT(1);
		disconnect_after_online_reads = offline ? 4 : 0;
		tick();
		assert(c.state == (offline ? PPS_WAIT_PLUG : PPS_FAULT));
		assert(c.last_error == (offline ? 0 : -ERANGE));
		assert(!claim_owned && !c.stop_pending);
	}
}
