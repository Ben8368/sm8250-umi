// SPDX-License-Identifier: GPL-2.0-only
/*
 * Umi BQ25970 + mainline TCPM PPS integration.
 * Register encodings / 2:1 tuning adapted from LineageOS
 * android_kernel_xiaomi_sm8250 71b13e62f057a649b77fe4062feb73ee72ad609c.
 * BQ source: Copyright (C) 2017 Texas Instruments; GPL version 2.
 * Policy MODULE_AUTHOR: Fei Jiang <jiangfei1@xiaomi.com>.
 * Policy header credits: a0220433 (Mar 27, 2017). See NOTICE.md.
 * No vendor power_supply ABI, pmic-voter, charger authentication or QC writes.
 */
#include "umi_pps_internal.h"

/* A missing thermal reading stops the pump immediately. Recovery requires
 * fresh complete samples, a cooldown and a bounded number of restarts per
 * physical attachment. Hardware/protection faults never use this path.
 */
#define UMI_PPS_SENSOR_COOLDOWN_MS 5000
#define UMI_PPS_SENSOR_SAMPLE_MS 1000
#define UMI_PPS_SENSOR_GOOD_SAMPLES 3
#define UMI_PPS_SENSOR_MAX_RESTARTS 3

/* Keep one 100 mV margin above the absolute 3.5 V cutoff while
 * transferring load from the buck. Never relax the live pump limits.
 */
#define UMI_PPS_ENTRY_MV (UMI_PPS_MIN_BAT_MV + 100)
#define UMI_PPS_RETRY_MS 10000
#define UMI_PPS_MAX_RETRIES 2

int umi_pps_disable(struct umi_pps *c)
{
	return bq25970_stop(c->chip);
}

/* Always attempt both stop mechanisms; preserve ownership if either fails. */
int umi_pps_stop(struct umi_pps *c, enum umi_pps_state state, int reason)
{
	int pump_ret, pd_ret = 0, ret;

	/* Cleanup retries must retain a previous stop failure's charging block. */
	if (c->stop_pending && c->last_error && !reason)
		reason = c->last_error;
	pump_ret = umi_pps_disable(c);
	if (c->pps) {
		int online;

		pd_ret = umi_pps_get(c->pd, POWER_SUPPLY_PROP_ONLINE, &online);
		if (!pd_ret && online)
			pd_ret = umi_pps_set(c->pd, POWER_SUPPLY_PROP_ONLINE, PPS_FIXED);
		if (!pd_ret)
			pd_ret = umi_pps_get(c->pd, POWER_SUPPLY_PROP_ONLINE, &online);
		if (!pd_ret && online) {
			int mv, ma;

			pd_ret = umi_pps_get(c->pd, POWER_SUPPLY_PROP_VOLTAGE_NOW, &mv);
			if (!pd_ret)
				pd_ret = umi_pps_get(c->pd, POWER_SUPPLY_PROP_CURRENT_NOW, &ma);
			if (!pd_ret && (online != PPS_FIXED || mv != 5000000 ||
					ma < 0 || ma > UMI_CHARGE_USB_ICL_UA))
				pd_ret = -EPROTO;
		}
		if (!pd_ret && online)
			pd_ret = umi_pps_set(c->pd, POWER_SUPPLY_PROP_INPUT_VOLTAGE_LIMIT, 5000000);
		if (!pd_ret)
			c->pps = false;
	}
	ret = pump_ret ? pump_ret : pd_ret;
	if (!ret && c->claimed) {
		ret = umi_smb5_release(c->sw, reason != 0 && reason != -EOPNOTSUPP);
		if (!ret)
			c->claimed = false;
	}
	c->stop_pending = !!ret;
	c->state = ret ? PPS_FAULT : state;
	c->last_error = ret ? ret : reason;
	c->configured = false;
	c->taper_start = 0;
	c->last_raise_ms = 0;
	dev_info(c->dev, "umi-pps state=%u reason=%d stop=%d pd_stop=%d owned=%u\n",
		 c->state, reason, pump_ret, pd_ret, c->claimed);
	return ret;
}

/* BQ25970 may report one known, non-protective register combination while
 * its switched path settles immediately after CHG_EN. Accept it only during
 * a short confirmation window and only after applying the normal absolute
 * measurement limits with the derived hardware-fault bit ignored. */
static bool umi_pps_startup_transient(struct umi_pps *c,
		const struct umi_pps_sample *s)
{
	struct umi_pps_sample safe = *s;

	if (c->state != PPS_RUN || !c->startup_grace_deadline ||
	    umi_pps_now() >= c->startup_grace_deadline ||
	    s->fault_raw || s->latched_raw || (s->watchdog_raw & BIT(3)) ||
	    s->alarm_raw != 0x06 || s->status_raw != 0x02 ||
	    s->control_raw != 0x07)
		return false;
	safe.fault = 0;
	return umi_pps_sample_ok(&safe, c->max_bat_mv, c->request_ma,
				 c->request_mv, false) &&
		s->vbus_mv * s->ibus_ma <= c->power.target_mw * 1000;
}

static int umi_pps_begin(struct umi_pps *c, struct umi_pps_sample *s)
{
	int ret, mv, ma;

	ret = umi_smb5_claim(c->sw, &c->power.stage, &c->claimed);
	if (ret)
		return ret;
	c->power = (struct umi_pps_power){ .stage = c->power.stage };
	ret = umi_smb5_check(c->sw, c->power.stage);
	if (ret == -EBUSY) {
		umi_pps_stop(c, PPS_WAIT_PLUG, 0);
		return 0;
	}
	if (ret < 0)
		return ret;
	c->max_bat_mv = ret / 1000;
	if (!umi_pps_battery_ok(s, c->max_bat_mv))
		return -ERANGE;
	ret = umi_pps_prepare(c);
	if (ret)
		return ret;
	ret = umi_pps_check_deadline(c);
	if (ret)
		return ret;
	/* A failed negotiation may still have changed the source. Always unwind. */
	c->pps = true;
	ret = umi_pps_negotiate(c, POWER_SUPPLY_PROP_ONLINE, PPS_PROGRAMMABLE);
	/* TCPM returns -EOPNOTSUPP before changing the contract when no PPS APDO
	 * was advertised. In that case there is no PPS contract to unwind, and a
	 * second ONLINE write can itself fail and strand SMB5 ownership.
	 */
	if (ret == -EOPNOTSUPP)
		c->pps = false;
	if (!ret)
		ret = umi_pps_check_deadline(c);
	if (!ret)
		ret = umi_pps_negotiate(c, POWER_SUPPLY_PROP_INPUT_VOLTAGE_LIMIT,
					UMI_PPS_MAX_MV * 1000);
	if (!ret)
		ret = umi_pps_caps(c);
	if (ret)
		return ret;
	mv = umi_pps_target(&c->caps, s->vbat_mv);
	umi_pps_power_update(&c->power, s, c->thermal.virtual_mc, umi_pps_now());
	ma = umi_pps_request_current(s, &c->caps, &c->power);
	c->request_ma = ma < 0 ? UMI_PPS_MIN_MA : ma;
	if (mv < 0)
		return -ERANGE;
	/* Start a fresh keep-alive window for every PPS contract. */
	c->last_pps_request_ms = 0;
	ret = umi_pps_request(c, mv);
	if (!ret) {
		c->start_deadline = umi_pps_now() + UMI_PPS_START_MS;
		c->state = ma < 0 ? PPS_THERMAL : PPS_SETTLE;
		dev_info(c->dev, "umi-pps settle request_mv=%d request_ma=%d apdo_min_mv=%d apdo_max_mv=%d apdo_max_ma=%d\n",
			 c->request_mv, c->request_ma, c->caps.min_mv, c->caps.max_mv, c->caps.max_ma);
	}
	return ret;
}

static int umi_pps_validate_cycle(struct umi_pps *c)
{
	int ret = umi_pps_check_deadline(c);

	/* Each successful watchdog-register read refreshes the 30 s window. */
	if (!ret)
		ret = bq25970_check_configuration(c->chip);
	if (!ret)
		ret = umi_pps_check_deadline(c);
	return ret;
}

/* Only the clean loss of RUN's enable/switching bits can be a detach race.
 * Absolute limits, sensor errors and real/latched protections remain faults.
 */
static bool umi_pps_pump_lost(struct umi_pps *c, struct umi_pps_sample *s)
{
	struct umi_pps_sample live = *s;

	if (c->state != PPS_RUN || !s->fault || !s->clean_disabled)
		return false;
	live.online = 1;
	live.fault = 0;
	return umi_pps_sample_ok(&live, c->max_bat_mv, c->request_ma,
				 c->request_mv, false);
}

/* A valid battery temperature outside the charging window permits holding
 * the contract with the pump off, never charging. All other limits still
 * apply; the adjusted copy is used only to validate a paused sample.
 */
static bool umi_pps_pause_sample_ok(struct umi_pps *c,
		const struct umi_pps_sample *s)
{
	struct umi_pps_sample safe = *s;

	if (s->ibat_ma < -UMI_PPS_BAT_MAX_MA || s->ibat_ma > UMI_PPS_BAT_MAX_MA)
		return false;
	if (safe.temp <= UMI_CHARGE_COOL_DECIC)
		safe.temp = UMI_CHARGE_COOL_DECIC + 1;
	if (safe.temp > UMI_CHARGE_WARM_DECIC)
		safe.temp = UMI_CHARGE_WARM_DECIC;
	safe.ibat_ma = min(safe.ibat_ma, safe.thermal_bat_ma);
	return umi_pps_sample_ok(&safe, c->max_bat_mv, c->request_ma,
				 c->request_mv, 0) && !s->alarm && !s->bus_low && !s->bus_high;
}

static void umi_pps_sensor_pause(struct umi_pps *c, int error)
{
	enum umi_pps_state state;

	state = ++c->sensor_restarts > UMI_PPS_SENSOR_MAX_RESTARTS ?
		PPS_FAULT : PPS_SENSOR_WAIT;
	/* A failed stop must retain ownership and its fault block. Only a
	 * successful stop may return charging to the fixed-PD SMB5 path.
	 */
	if (c->claimed || c->pps) {
		if (umi_pps_stop(c, state, 0))
			return;
	} else {
		c->state = state;
	}
	c->last_error = error;
	c->sensor_good_samples = 0;
	c->sensor_next_sample_ms = umi_pps_now() + UMI_PPS_SENSOR_COOLDOWN_MS;
	dev_info(c->dev, "umi-pps thermal unavailable error=%d state=%u interruptions=%u\n",
		 error, c->state, c->sensor_restarts);
}

/* Only a running pump with an isolated IBUS deviation can back off.
 * Keep the actual request, power budget and independent limits intact.
 * The next complete sample must pass the original strict gate.
 */
static bool umi_pps_can_back_off(struct umi_pps *c, const struct umi_pps_sample *s)
{
	int limit = min(c->request_ma + UMI_PPS_CL_ACCURACY_MA, UMI_PPS_MAX_MA);

	limit = min(limit, c->caps.max_ma);
	limit = min(limit, s->control_bat_ma / 2);
	return c->state == PPS_RUN && s->online == PPS_PROGRAMMABLE &&
		s->switching && !s->alarm && !s->bus_low && !s->bus_high &&
		s->ibus_ma > c->request_ma &&
		umi_pps_sample_ok(s, c->max_bat_mv, limit, c->request_mv, 0) &&
		s->vbus_mv * s->ibus_ma <= c->power.target_mw * 1000 &&
		c->request_mv - UMI_PPS_STEP_MV >= c->caps.min_mv;
}

void umi_pps_work(struct work_struct *work)
{
	struct umi_pps *c = container_of(to_delayed_work(work), struct umi_pps, work);
	struct umi_pps_sample s = {};
	u64 now;
	int ret = 0, online, next, control_ma, previous_mv;
	const char *fail_stage = "online";
	bool changed, backed_off = false, contract_mismatch = false;

	mutex_lock(&c->lock);
	c->thermal_read_timeout = false;
	if (c->removing || c->suspended)
		goto out;
	if (c->stop_pending) {
		umi_pps_stop(c, PPS_FAULT, c->last_error);
		goto out;
	}
	ret = umi_pps_get(c->pd, POWER_SUPPLY_PROP_ONLINE, &online);
	if (ret)
		goto fail;
	if (!online) {
		if (c->state == PPS_SETTLE || c->state == PPS_RUN || c->pps || c->claimed)
			umi_pps_stop(c, PPS_WAIT_PLUG, 0);
		if (umi_smb5_wired_detached(c->sw) && !c->stop_pending) {
			c->state = PPS_WAIT_PLUG;
			c->power = (struct umi_pps_power){0};
			c->sensor_restarts = 0;
			c->sensor_good_samples = 0;
			c->sensor_next_sample_ms = 0;
			c->startup_deferrals = 0;
			c->retry_after_ms = 0;
			c->last_error = 0;
		}
		goto out;
	}
	ret = umi_smb5_wireless_rx_state(c->sw);
	if (ret < 0)
		goto fail;
	if (ret)
		goto rx_pause;
	if (c->manual_stop || c->state == PPS_DONE || c->state == PPS_FAULT ||
	    c->state == PPS_OFF)
		goto out;
	if (c->state == PPS_SENSOR_WAIT) {
		if (umi_pps_now() < c->sensor_next_sample_ms)
			goto out;
		fail_stage = "thermal_recovery";
		ret = umi_pps_battery(c, &s);
		c->sensor_next_sample_ms = umi_pps_now() + UMI_PPS_SENSOR_SAMPLE_MS;
		if (ret && !c->thermal_read_timeout)
			goto fail;
		if (ret || !umi_pps_battery_ok(&s, UMI_CHARGE_MAX_UV / 1000)) {
			c->sensor_good_samples = 0;
			goto out;
		}
		if (++c->sensor_good_samples >= UMI_PPS_SENSOR_GOOD_SAMPLES) {
			c->state = PPS_WAIT_PLUG;
			c->last_error = 0;
			dev_info(c->dev, "umi-pps thermal sensors recovered\n");
		}
		goto out;
	}
	if (c->state == PPS_WAIT_PLUG) {
		int usb_type;

		if (c->startup_deferrals > UMI_PPS_MAX_RETRIES ||
		    umi_pps_now() < c->retry_after_ms)
			goto out;
		ret = umi_pps_get(c->pd, POWER_SUPPLY_PROP_USB_TYPE, &usb_type);
		if (ret)
			goto fail;
		/* TCPM reports PD_PPS only when the source advertised a PPS APDO.
		 * A fixed-PD source must stay on SMB5; attempting PPS first claims
		 * and suspends it before TCPM rejects ONLINE=PPS_PROGRAMMABLE.
		 */
		if (usb_type != POWER_SUPPLY_USB_TYPE_PD_PPS)
			goto out;
	}
	c->deadline = umi_pps_now() + UMI_PPS_OPERATION_MS;
	fail_stage = "battery_before_control";
	ret = umi_pps_battery(c, &s);
	if (!ret)
		ret = umi_pps_check_deadline(c);
	if (ret)
		goto fail;
	if (c->state == PPS_WAIT_PLUG) {
		/* Wait without claiming SMB5 until the LOS PPS entry conditions hold. */
		if (!umi_pps_battery_ok(&s, UMI_CHARGE_MAX_UV / 1000) ||
		    s.vbat_mv < UMI_PPS_ENTRY_MV ||
		    s.soc < UMI_PPS_ENTRY_SOC || s.soc >= UMI_CHARGE_END_SOC)
			goto out;
		fail_stage = "begin_pps";
		ret = umi_pps_begin(c, &s);
		if (ret)
			goto fail;
		goto out;
	}
	now = umi_pps_now();
	c->power.stage = umi_pps_max(c->power.stage, umi_pps_soc_stage(s.soc));
	fail_stage = "smb5_limit_check";
	ret = umi_smb5_check(c->sw, c->power.stage);
	if (ret == -EBUSY)
		goto rx_pause;
	if (ret < 0)
		goto fail;
	if (ret / 1000 != c->max_bat_mv) {
		ret = -EPERM;
		goto fail;
	}
	fail_stage = "contract_caps";
	ret = umi_pps_contract(c);
	/* The cable can disappear between ONLINE and the contract reads.
	 * Only this pre-sample check may classify EPROTO as a detach, and
	 * only after TCPM and SMB5 independently confirm loss of input.
	 */
	contract_mismatch = ret == -EPROTO && s.online == PPS_PROGRAMMABLE;
	if (!ret)
		ret = umi_pps_caps(c);
	if (!ret && (c->request_mv < c->caps.min_mv || c->request_mv > c->caps.max_mv ||
		     c->request_ma > c->caps.max_ma))
		ret = -ERANGE;
	if (!ret) {
		fail_stage = "sample_before_control";
		ret = umi_pps_sample(c, &s);
	}
	if (ret)
		goto fail;
	if (s.soc >= UMI_CHARGE_END_SOC) {
		ret = umi_smb5_check(c->sw, UMI_WIRED_BYPASS_STAGE);
		if (ret == -EBUSY)
			goto rx_pause;
		if (ret < 0)
			goto fail;
		c->power.stage = UMI_WIRED_BYPASS_STAGE;
		umi_pps_stop(c, PPS_WAIT_PLUG, 0);
		goto out;
	}
	if (s.vbat_mv >= c->max_bat_mv) {
		umi_pps_stop(c, PPS_DONE, 0);
		goto out;
	}
	if (c->state != PPS_THERMAL &&
	    (s.temp <= UMI_CHARGE_COOL_DECIC || s.temp > UMI_CHARGE_WARM_DECIC)) {
		if (!umi_pps_pause_sample_ok(c, &s) ||
		    (c->state == PPS_RUN && !s.switching) ||
		    (c->state == PPS_SETTLE && s.switching)) {
			ret = -ERANGE;
			goto fail;
		}
		ret = umi_pps_disable(c);
		if (ret)
			goto fail;
		c->state = PPS_THERMAL;
		goto out;
	}
	if (c->state == PPS_THERMAL) {
		if (!umi_pps_pause_sample_ok(c, &s) ||
		    s.switching || s.bus_low || s.bus_high) {
			ret = -ERANGE;
			goto fail;
		}
		umi_pps_power_update(&c->power, &s, c->thermal.virtual_mc, now);
		next = umi_pps_request_current(&s, &c->caps, &c->power);
		if (!umi_pps_battery_ok(&s, c->max_bat_mv) ||
		    s.ibat_ma > s.thermal_bat_ma || next < 0) {
			/* Keep PPS at its minimum current limit while the pump is off.
			 * This is a source limit, not a request to charge the battery.
			 */
			if (c->request_ma != UMI_PPS_MIN_MA) {
				ret = umi_pps_negotiate(c, POWER_SUPPLY_PROP_CURRENT_NOW,
							UMI_PPS_MIN_MA * 1000);
				if (ret)
					goto fail;
				c->request_ma = UMI_PPS_MIN_MA;
				c->last_current_step_ms = c->last_pps_request_ms = umi_pps_now();
			}
			ret = umi_pps_request(c, umi_pps_target(&c->caps, umi_pps_control_vbat(&s)));
			if (ret)
				goto fail;
			goto out;
		}
		/* Cooling recovery must not jump to the newly available limit. */
		if (next > c->request_ma)
			next = min(next, c->request_ma + UMI_PPS_STEP_MA);
		ret = umi_pps_negotiate(c, POWER_SUPPLY_PROP_CURRENT_NOW, next * 1000);
		if (!ret) {
			c->request_ma = next;
			c->last_current_step_ms = c->last_pps_request_ms = umi_pps_now();
			ret = umi_pps_request(c, umi_pps_target(&c->caps, umi_pps_control_vbat(&s)));
		}
		if (ret)
			goto fail;
		c->start_deadline = umi_pps_now() + UMI_PPS_START_MS;
		c->state = PPS_SETTLE;
		goto out;
	}
	if (!umi_pps_sample_ok(&s, c->max_bat_mv, c->request_ma,
			       c->request_mv, c->state == PPS_SETTLE)) {
		if (umi_pps_can_back_off(c, &s))
			goto back_off;
		/* Independent BMS/pump conversions may still reflect the previous
		 * charging path. Wait with the pump OFF for voltage agreement.
		 * Absolute limits, faults and the original 5s deadline still apply;
		 * never enable with a mismatch or wait through an absolute fault.
		 */
		if (c->state == PPS_SETTLE && s.vbus_mv <= c->request_mv + 200 &&
		    umi_pps_sample_limits(&s, c->max_bat_mv, c->request_ma)) {
			ret = umi_pps_check_deadline(c);
			if (ret)
				goto fail;
			dev_info(c->dev, "umi-pps waiting for ADC vbus_mv=%d request_mv=%d vbat_mv=%d pump_vbat_mv=%d\n",
				 s.vbus_mv, c->request_mv, s.vbat_mv, s.pump_vbat_mv);
			goto out;
		}
		if (umi_pps_startup_transient(c, &s)) {
			dev_info(c->dev, "umi-pps waiting for pump startup status status=0x%02x alarm=0x%02x control=0x%02x ibus_ma=%d\n",
				 s.status_raw, s.alarm_raw, s.control_raw, s.ibus_ma);
			goto out;
		}
		if (umi_pps_thermal_only(&s, c->max_bat_mv, c->request_ma, c->request_mv))
			goto thermal_pause;
		dev_err(c->dev, "umi-pps sample rejected stage=before_control online=%d present=%d good=%d temp_decic=%d soc=%d thermal_bat_ma=%d vbus_mv=%d ibus_ma=%d vbat_mv=%d pump_vbat_mv=%d ibat_ma=%d request_mv=%d request_ma=%d\n",
			s.online, s.present, s.good, s.temp, s.soc,
			s.thermal_bat_ma, s.vbus_mv, s.ibus_ma, s.vbat_mv,
			s.pump_vbat_mv, s.ibat_ma, c->request_mv, c->request_ma);
		ret = -ERANGE;
		goto fail;
	}
	/* Only a complete, in-range sample may defer to fixed PD. In particular
	 * never turn a latched fault or an absolute undervoltage into a retry.
	 */
	if (c->state == PPS_SETTLE && !s.switching && !s.alarm &&
	    s.online == PPS_PROGRAMMABLE &&
	    min(s.vbat_mv, s.pump_vbat_mv) < UMI_PPS_ENTRY_MV) {
		ret = umi_pps_validate_cycle(c);
		if (ret)
			goto fail;
		if (umi_pps_stop(c, PPS_WAIT_PLUG, 0))
			goto out;
		c->startup_deferrals++;
		c->retry_after_ms = umi_pps_now() + UMI_PPS_RETRY_MS;
		dev_info(c->dev, "umi-pps fixed fallback vbat_mv=%d pump_vbat_mv=%d deferrals=%u\n",
			 s.vbat_mv, s.pump_vbat_mv, c->startup_deferrals);
		goto out;
	}
	umi_pps_power_update(&c->power, &s, c->thermal.virtual_mc, umi_pps_now());
	/* Control raw current before tightening the source limit. Recovery raises
	 * the limit by one PPS step per second before asking for more voltage. */
	fail_stage = "thermal_current_limit";
	next = umi_pps_request_current(&s, &c->caps, &c->power);
	if (next < 0) {
		ret = umi_pps_disable(c);
		if (ret)
			goto fail;
		c->state = PPS_THERMAL;
		goto out;
	}
	control_ma = min(c->request_ma, next);
	if ((next < c->request_ma && s.ibus_ma <= next - 100) ||
	    (next > c->request_ma && now - c->last_current_step_ms >= UMI_PPS_POWER_RAMP_MS)) {
		if (next > c->request_ma)
			next = min(next, c->request_ma + UMI_PPS_STEP_MA);
		ret = umi_pps_negotiate(c, POWER_SUPPLY_PROP_CURRENT_NOW, next * 1000);
		if (!ret) {
			c->request_ma = next;
			c->last_current_step_ms = c->last_pps_request_ms = umi_pps_now();
			ret = umi_pps_contract(c);
		}
		if (!ret)
			ret = umi_pps_check_deadline(c);
		if (ret)
			goto fail;
	}
	if (c->state == PPS_SETTLE) {
		if (now >= c->start_deadline) {
			ret = -ETIMEDOUT;
			goto fail;
		}
		/* The original target used VBAT under SMB5 charge. With the pump
		 * off, lower a stale target directly and sample the new contract
		 * on the next tick, retaining the original startup deadline.
		 */
		next = umi_pps_target(&c->caps, umi_pps_control_vbat(&s));
		if (next < 0 || s.switching) {
			ret = -ERANGE;
			goto fail;
		}
		if (!s.alarm && c->request_mv > next + 200) {
			fail_stage = "settle_retarget";
			ret = umi_pps_validate_cycle(c);
			if (!ret)
				ret = umi_pps_request(c, next);
			if (ret)
				goto fail;
			goto out;
		}
		if (!s.bus_low && !s.bus_high && !s.alarm) {
			/* All gates reread after negotiation; enable is the last operation. */
			ret = umi_pps_validate_cycle(c);
			if (!ret)
				ret = umi_pps_check_deadline(c);
			/* Fresh RX/ownership check, not a hardware exclusion against
			 * an RX edge during the following I2C transaction.
			 */
			if (!ret) {
				fail_stage = "before_pump_start";
				ret = umi_smb5_check(c->sw, c->power.stage);
				if (ret == -EBUSY)
					goto rx_pause;
			}
			if (ret >= 0)
				ret = umi_pps_check_deadline(c);
			if (!ret)
				ret = bq25970_start(c->chip);
			if (!ret)
				ret = umi_pps_check_deadline(c);
			if (ret)
				goto fail;
			c->state = PPS_RUN;
			c->startup_grace_deadline = umi_pps_now() + UMI_PPS_START_CONFIRM_MS;
			dev_info(c->dev, "umi-pps pump enabled request_mv=%d request_ma=%d\n",
				 c->request_mv, c->request_ma);
			goto out;
		}
	} else {
		if (!s.switching || s.bus_high || s.bus_low) {
			ret = -EIO;
			goto fail;
		}
		if (umi_pps_control_vbat(&s) >= c->max_bat_mv - 80 &&
		    s.ibat_ma < UMI_PPS_TAPER_MA) {
			if (!c->taper_start)
				c->taper_start = now;
			if (now - c->taper_start >= UMI_PPS_TAPER_MS) {
				umi_pps_stop(c, PPS_DONE, 0);
				goto out;
			}
		} else {
			c->taper_start = 0;
		}
	}
	fail_stage = "voltage_policy";
	next = umi_pps_power_next_mv(&s, &c->caps, c->max_bat_mv,
				     control_ma, c->request_mv, &c->power);
	if (next < 0) {
		ret = -ERANGE;
		goto fail;
	}
	/* Pace optional upward steps only. A reduction, protection response
	 * or PPS refresh must never wait for this quiet period.
	 */
	if (c->state == PPS_RUN && next > c->request_mv &&
	    c->last_raise_ms && now - c->last_raise_ms < 500)
		next = c->request_mv;
	fail_stage = "request_or_contract";
	goto request;

back_off:
	backed_off = true;
	next = c->request_mv - UMI_PPS_STEP_MV;
	dev_info(c->dev, "umi-pps current backoff stage=%s ibus_ma=%d request_ma=%d next_mv=%d\n",
		 fail_stage, s.ibus_ma, c->request_ma, next);
	fail_stage = "current_backoff";
	ret = umi_pps_validate_cycle(c);
	if (!ret)
		ret = umi_pps_contract(c);
	if (!ret)
		ret = umi_pps_caps(c);
	if (ret)
		goto fail;
	ret = umi_smb5_check(c->sw, c->power.stage);
	if (ret == -EBUSY)
		goto rx_pause;
	if (ret < 0)
		goto fail;
	if (ret / 1000 != c->max_bat_mv || !umi_pps_can_back_off(c, &s)) {
		ret = -EPERM;
		goto fail;
	}
request:
	previous_mv = c->request_mv;
	ret = umi_pps_request(c, next);
	if (!ret && next > previous_mv)
		c->last_raise_ms = umi_pps_now();
	/* A PD request can sleep. Validate fresh telemetry after it returns. */
	if (!ret) {
		fail_stage = "battery_after_request";
		ret = umi_pps_battery(c, &s);
	}
	if (!ret) {
		fail_stage = "sample_after_request";
		ret = umi_pps_sample(c, &s);
	}
	if (!ret && s.soc >= UMI_CHARGE_END_SOC) {
		c->power.stage = UMI_WIRED_BYPASS_STAGE;
		ret = umi_smb5_check(c->sw, c->power.stage);
		if (ret == -EBUSY)
			goto rx_pause;
		if (ret >= 0) {
			umi_pps_stop(c, PPS_WAIT_PLUG, 0);
			goto out;
		}
	}
	if (!ret && backed_off && (s.alarm || s.online != PPS_PROGRAMMABLE))
		ret = -ERANGE;
	if (!ret && (!umi_pps_sample_ok(&s, c->max_bat_mv, c->request_ma,
			       c->request_mv, c->state == PPS_SETTLE) ||
	     (c->state == PPS_RUN && (!s.switching || s.bus_low || s.bus_high)))) {
		if (umi_pps_thermal_only(&s, c->max_bat_mv, c->request_ma, c->request_mv))
			goto thermal_pause;
		if (!backed_off && umi_pps_can_back_off(c, &s))
			goto back_off;
		dev_err(c->dev, "umi-pps sample rejected stage=after_request online=%d present=%d good=%d temp_decic=%d soc=%d thermal_bat_ma=%d vbus_mv=%d ibus_ma=%d vbat_mv=%d pump_vbat_mv=%d ibat_ma=%d fault=%d alarm=%d bus_low=%d bus_high=%d switching=%d request_mv=%d request_ma=%d\n",
			s.online, s.present, s.good, s.temp, s.soc,
			s.thermal_bat_ma, s.vbus_mv, s.ibus_ma, s.vbat_mv,
			s.pump_vbat_mv, s.ibat_ma, s.fault, s.alarm,
			s.bus_low, s.bus_high, s.switching,
			c->request_mv, c->request_ma);
		ret = -ERANGE;
	}
	if (ret)
		goto fail;
	c->startup_grace_deadline = 0;
	fail_stage = "watchdog_verify";
	ret = umi_pps_validate_cycle(c);
	if (ret)
		goto fail;
	dev_info(c->dev, "umi-pps state=%u vbus_mv=%d ibus_ma=%d vbat_mv=%d pump_vbat_mv=%d ibat_ma=%d request_mv=%d request_ma=%d thermal_mc=%d thermal_level=%d thermal_bat_ma=%d target_mw=%d filtered_mw=%d steady=%d\n",
		 c->state, s.vbus_mv, s.ibus_ma, s.vbat_mv, s.pump_vbat_mv, s.ibat_ma,
		 c->request_mv, c->request_ma,
		 c->thermal.virtual_mc, c->thermal.level, s.thermal_bat_ma,
		 c->power.target_mw, c->power.filtered_mw, c->power.steady);
	goto out;
thermal_pause:
	ret = umi_pps_disable(c);
	if (!ret) {
		c->state = PPS_THERMAL;
		dev_info(c->dev, "umi-pps thermal pause ibat_ma=%d cap_ma=%d\n",
			 s.ibat_ma, s.thermal_bat_ma);
		goto out;
	}
fail:
	if (c->thermal_read_timeout && (ret == -ETIMEDOUT || ret == -EAGAIN)) {
		umi_pps_sensor_pause(c, ret);
		goto out;
	}
	if (c->state == PPS_WAIT_PLUG && !c->claimed && !c->pps) {
		if (ret != c->last_error)
			dev_info(c->dev, "umi-pps pre-claim error=%d\n", ret);
		c->last_error = ret;
		goto out;
	}
	/* A physical detach can land between a PPS request and its fresh BQ
	 * sample. The pump then drops CHG_EN as VBUS disappears, which otherwise
	 * looks like a hardware fault while the previous ONLINE value is stale.
	 * Preserve the diagnostic, but finish the normal detach path when TCPM now
	 * confirms that the source is gone. I/O/timeout/protection errors must not
	 * be hidden by a concurrent detach, including partial latch reads. Stop
	 * still keeps SMB5 ownership if either stop mechanism fails.
	 */
	if (c->pps && (ret == -ENOTCONN || contract_mismatch ||
		      (ret == -ERANGE && umi_pps_pump_lost(c, &s)))) {
		int online;

		if (!umi_pps_get(c->pd, POWER_SUPPLY_PROP_ONLINE, &online) && !online &&
		    umi_smb5_wired_detached(c->sw)) {
			dev_info(c->dev, "umi-pps detached during control cycle error=%d vbus_mv=%d ibus_ma=%d vbat_mv=%d pump_vbat_mv=%d ibat_ma=%d fault=%d alarm=%d bus_low=%d bus_high=%d switching=%d bq_fault=0x%02x bq_latched=0x%02x bq_alarm=0x%02x bq_status=0x%02x bq_watchdog=0x%02x bq_control=0x%02x\n",
				 ret, s.vbus_mv, s.ibus_ma, s.vbat_mv, s.pump_vbat_mv,
				 s.ibat_ma, s.fault, s.alarm, s.bus_low, s.bus_high,
				 s.switching, s.fault_raw, s.latched_raw, s.alarm_raw,
				 s.status_raw, s.watchdog_raw, s.control_raw);
			umi_pps_stop(c, PPS_WAIT_PLUG, 0);
			goto out;
		}
	}
	dev_info(c->dev, "umi-pps failure stage=%s state=%u error=%d online=%d present=%d good=%d temp_decic=%d soc=%d thermal_bat_ma=%d thermal_virtual_mc=%d thermal_step=%d thermal_level=%d cooling_state=%lu target_mw=%d filtered_mw=%d apdo_min_mv=%d apdo_max_mv=%d apdo_max_ma=%d request_mv=%d request_ma=%d max_bat_mv=%d vbus_mv=%d ibus_ma=%d vbat_mv=%d pump_vbat_mv=%d ibat_ma=%d fault=%d alarm=%d bus_low=%d bus_high=%d switching=%d bq_fault=0x%02x bq_latched=0x%02x bq_alarm=0x%02x bq_status=0x%02x bq_watchdog=0x%02x bq_control=0x%02x\n",
		 fail_stage, c->state, ret, s.online, s.present, s.good, s.temp,
		 s.soc, s.thermal_bat_ma, c->thermal.virtual_mc, c->thermal.step,
		 c->thermal.level, c->cooling_state, c->power.target_mw,
		 c->power.filtered_mw, c->caps.min_mv, c->caps.max_mv,
		 c->caps.max_ma, c->request_mv, c->request_ma, c->max_bat_mv,
		 s.vbus_mv, s.ibus_ma, s.vbat_mv, s.pump_vbat_mv,
		 s.ibat_ma, s.fault, s.alarm, s.bus_low, s.bus_high, s.switching,
		 s.fault_raw, s.latched_raw, s.alarm_raw, s.status_raw,
		 s.watchdog_raw, s.control_raw);
	umi_pps_stop(c, PPS_FAULT, ret);
	goto out;
rx_pause:
	if (c->pps || c->claimed)
		umi_pps_stop(c, PPS_WAIT_PLUG, 0);
out:
	/* Keep observing unplug after manual stop without active requests. */
	if (!c->removing && !c->suspended)
		mod_delayed_work(system_wq, &c->work, msecs_to_jiffies(UMI_PPS_PERIOD_MS));
	changed = umi_pps_changed(c);
	mutex_unlock(&c->lock);
	if (changed)
		power_supply_changed(c->psy);
}
