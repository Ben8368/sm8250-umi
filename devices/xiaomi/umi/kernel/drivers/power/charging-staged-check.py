"""Compile extracted functions from final CSOT charging sources with host stubs."""
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile


RX_HARNESS = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stddef.h>
typedef uint64_t u64;
enum power_supply_property { POWER_SUPPLY_PROP_TEMP_AMBIENT, POWER_SUPPLY_PROP_ONLINE,
    POWER_SUPPLY_PROP_VOLTAGE_NOW, POWER_SUPPLY_PROP_CURRENT_NOW };
union power_supply_propval { int intval; };
struct rx1619 { void *ambient, *power_good, *regmap; int pg_irqs, power_good_irq; };
struct power_supply { struct rx1619 *data; };
#define IS_ENABLED(x) 0
#define RX1619_AMBIENT_ADC_MIN_MC -40000
#define RX1619_AMBIENT_ADC_MAX_MC 125000
#define RX1619_VOUT 9
#define RX1619_IOUT 11
static unsigned int reads;
static int after, epoch_increment, bus_error, pending_irqs, synced_epoch;
static int atomic_read(const int *p) { return *p + synced_epoch; }
static void synchronize_irq(int irq) {
    assert(irq == 7);
    synced_epoch += pending_irqs;
    pending_irqs = 0;
}
static struct rx1619 *power_supply_get_drvdata(struct power_supply *s) { return s->data; }
static void rx1619_log_pg_sample(struct rx1619 *r, int state) { (void)r; (void)state; }
static int iio_read_channel_processed(void *p, int *temp) { (void)p; *temp=23000; return 0; }
static int gpiod_get_value_cansleep(void *p) { (void)p; return reads ? after : 1; }
static int regmap_read(void *map, unsigned int reg, unsigned int *value) {
    assert(reg == RX1619_VOUT || reg == RX1619_IOUT);
    ((struct rx1619 *)map)->pg_irqs += epoch_increment;
    ++reads;
    *value = 128;
    return bus_error;
}
@FUNCTION@
int main(void) {
    struct rx1619 rx = {0};
    struct power_supply ps = { &rx };
    rx.regmap = &rx; rx.power_good_irq = 7;
    for (int prop = POWER_SUPPLY_PROP_VOLTAGE_NOW; prop <= POWER_SUPPLY_PROP_CURRENT_NOW; ++prop) {
        const int scale = prop == POWER_SUPPLY_PROP_VOLTAGE_NOW ? 22500000 : 2500000;
        union power_supply_propval v = {0};
        after=1; epoch_increment=0; pending_irqs=0; reads=0; bus_error=0;
        assert(rx1619_get_property(&ps, prop, &v) == 0 && v.intval == scale/2 && reads == 1);
        v.intval=-1; after=0; reads=0; /* PG low, before its threaded IRQ is serviced */
        assert(rx1619_get_property(&ps, prop, &v) == -ENODATA && v.intval == -1);
        after=1; epoch_increment=1; reads=0; /* An IRQ handled during the I2C sample */
        assert(rx1619_get_property(&ps, prop, &v) == -EAGAIN && v.intval == -1);
        epoch_increment=0; pending_irqs=1; reads=0; /* Delayed threaded IRQ, PG has returned high */
        assert(rx1619_get_property(&ps, prop, &v) == -EAGAIN && v.intval == -1);
        pending_irqs=2; reads=0; /* Fast disconnect/reconnect, both edges are still pending */
        assert(rx1619_get_property(&ps, prop, &v) == -EAGAIN && v.intval == -1);
        epoch_increment=0; reads=0; bus_error=-EIO;
        assert(rx1619_get_property(&ps, prop, &v) == -EIO && v.intval == -1);
    }
}
'''

CLEANUP_HARNESS = r'''
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stddef.h>
#define CONFIG_UMI_RX_EPP 1
#define CONFIG_UMI_RX_BUCK 1
struct smb5_chip { void *wireless_rx, *dev; };
static int latch, cleanup, quiet, ticks, cleanup_error;
static bool owned;
static int smb5_rx_link_guard(void *chip) { (void)chip; return 0; }
static int umi_rx1619_service(void *rx, int (*guard)(void *), void *chip) {
    (void)rx; (void)chip; quiet += guard == NULL; return 0;
}
static int umi_rx_epp_poll(struct smb5_chip *chip) { (void)chip; return 0; }
static int umi_rx_buck_tick(struct smb5_chip *chip) { (void)chip; ++ticks; return -EAGAIN; }
static void umi_rx_epp_latch(struct smb5_chip *chip) { (void)chip; ++latch; }
static bool umi_rx_epp_owned(struct smb5_chip *chip) { (void)chip; return owned; }
static int umi_rx_epp_release(struct smb5_chip *chip) { (void)chip; ++cleanup; return cleanup_error; }
#define dev_err_ratelimited(...) ((void)0)
#define dev_warn_ratelimited(...) ((void)0)
@FUNCTION@
int main(void) {
    struct smb5_chip chip = { .wireless_rx = &chip };
    smb5_rx_link_step(&chip, true);
    assert(ticks == 1 && !latch && cleanup == 1 && quiet == 1);
    owned=true; smb5_rx_link_step(&chip, true);
    assert(ticks == 2 && latch == 1 && cleanup == 2 && quiet == 2);
    owned=false; cleanup_error=-EIO; smb5_rx_link_step(&chip, true);
    assert(ticks == 3 && latch == 2 && cleanup == 3 && quiet == 3);
}
'''


def function(source, name):
    pattern = rf'^\S[^\n]*\b{re.escape(name)}\([^;{{}}]*?\)\s*\{{[^\n]*\n.*?^\}}'
    result = re.search(pattern, source, re.M | re.S)
    if not result:
        raise ValueError(f"missing final staged function: {name}")
    return result.group()


def run_harness(text):
    with tempfile.TemporaryDirectory(prefix="umi-staged-charge-") as tmp:
        binary = Path(tmp) / "check"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                        "-x", "c", "-", "-o", binary], input=text, text=True, check=True, timeout=30)
        subprocess.run([binary], check=True, timeout=5)


def check_pd(phy, inputs):
    text = phy.read_text(encoding="utf-8")
    isr = function(text, "qcom_pmic_typec_pdphy_isr")
    sig_tx = isr.split("case PMIC_PDPHY_SIG_TX_IRQ:", 1)[1].split("break;", 1)[0]
    if "tcpm_pd_transmit_complete" not in sig_tx or "TCPC_TX_SUCCESS" not in sig_tx:
        raise ValueError("final PD PHY is missing signal TX completion")
    sig_rx = isr.partition("case PMIC_PDPHY_SIG_RX_IRQ:")[2].partition("break;")[0]
    if "queue_work(system_highpri_wq, &pmic_typec_pdphy->reset_work)" not in sig_rx:
        raise ValueError("final PD PHY is missing prioritized hard reset handling")
    sys.path.insert(0, str(inputs))
    try:
        tests = runpy.run_path(str(inputs / "tests/test_pd_diagnostics.py"))
    finally:
        sys.path.pop(0)
    run_harness(tests['HARNESS'].replace('@RECEIVE@', function(text, "qcom_pmic_typec_pdphy_pd_receive")))


def check_tcpm_73(linux, inputs):
    tcpm = (linux / "drivers/usb/typec/tcpm/tcpm.c").read_text(encoding="utf-8")
    # The shared 7.3 augmented-supply API must check the limit before
    # starting a PPS/AVS negotiation.
    set_volt = function(tcpm, "tcpm_aug_set_out_volt")
    ceiling = "port->psy_voltage_limit_mv && req_out_volt_mv > port->psy_voltage_limit_mv"
    if ceiling not in set_volt or set_volt.index(ceiling) > set_volt.index("tcpm_ams_start"):
        raise ValueError("7.3 augmented-supply voltage ceiling missing")
    activate = function(tcpm, "tcpm_spr_avs_activate")
    if "activate && port->psy_selected_profile" not in activate:
        raise ValueError("7.3 AVS activation can bypass a selected Umi profile")
    build_pps = function(tcpm, "tcpm_pd_build_pps_request")
    guard = "port->psy_voltage_limit_mv && out_mv > port->psy_voltage_limit_mv"
    try:
        raised = build_pps.index("out_mv += RDO_PROG_VOLT_MV_STEP")
        guarded = build_pps.index(guard)
        encoded = build_pps.index("*rdo = RDO_PROG(")
    except ValueError:
        raise ValueError("7.3 PPS request voltage ceiling missing") from None
    if not raised < guarded < encoded:
        raise ValueError("7.3 PPS request voltage ceiling must follow power adjustment")
    start = tcpm.index("static int tcpm_profile_fixed_mv(")
    end = tcpm.index("static void tcpm_reset_port(", start)
    harness = (inputs / "tests/tcpm_profile_harness.c").read_text(encoding="utf-8")
    if "tcpm_profile_fixed_mv(const struct tcpm_port *port," in tcpm:
        harness = "#include <string.h>\n" + harness
        harness = harness.replace("linked=&ids[0];", """linked=&ids[0];
 data[0].source_desc.pdo[0]=data[1].source_desc.pdo[0]=123;
 assert(tcpm_profile_fixed_mv(&p,&data[1])==9000);
 data[1].source_desc.pdo[0]=124;
 assert(tcpm_profile_fixed_mv(&p,&data[1])==-EOPNOTSUPP);
 data[1].source_desc.pdo[0]=123;""", 1)
    harness = harness.replace("} pps_data;", "} pps_data, spr_avs_data;")
    harness = harness.replace("linked=&ids[0];", """linked=&ids[0];
 p.spr_avs_data.active=true;
 assert(tcpm_psy_set_fixed_limit(&p,9000000)==-EOPNOTSUPP);
 assert(!starts && !p.psy_selected_profile && !p.psy_voltage_limit_mv);
 p.spr_avs_data.active=false;""", 1)
    run_harness(harness.replace("/* DRIVER_UNDER_TEST */", tcpm[start:end]))


def check_rx(supply):
    text = (supply / "rx1619.c").read_text(encoding="utf-8")
    run_harness(RX_HARNESS.replace('@FUNCTION@', function(text, "rx1619_get_property")))
    text = (supply / "qcom_pm8150b_rx_diag.c").read_text(encoding="utf-8")
    run_harness(CLEANUP_HARNESS.replace('@FUNCTION@', function(text, "smb5_rx_link_step")))
    mailbox = supply / "rx1619-mailbox.h"
    flags = ("UMI_RX_LINK", "UMI_RX_EPP", "UMI_RX_BUCK")
    for count, profile in enumerate(("observe", "link", "epp", "buck")):
        defines = ["-DCONFIG_" + flag for flag in flags[:count]]
        output = subprocess.check_output(["cc", "-E", "-P", "-x", "c", *defines, mailbox], text=True)
        if bool(re.search(r"->\s*preselect_tx_id\b", output)) != (profile == "buck"):
            raise ValueError(f"final RX mailbox has incorrect buck field visibility in {profile}")


def check_stage(linux, inputs, rx):
    phy = linux / "drivers/usb/typec/tcpm/qcom/qcom_pmic_typec_pdphy.c"
    check_pd(phy, inputs)
    supply = linux / "drivers/power/supply/umi-wired"
    pin = linux.parent / "kernel-source.tsv"
    if pin.is_file() and pin.read_text().split()[0].startswith("7.3."):
        check_tcpm_73(linux, inputs)
        for file in ("qcom_pm8150b_thermal.c", "umi_pps_driver.c"):
            text = (supply / file).read_text(encoding="utf-8")
            if not re.search(r"devm_thermal_of_cooling_device_register\([^,]+,\s*0,", text):
                raise ValueError(f"7.3 cooling device ID missing in {file}")
    if rx != "off":
        check_rx(supply)
    elif (supply / "rx1619.c").exists():
        raise ValueError("off profile unexpectedly staged the RX driver")
    print(f"PASS: host checks on final charging sources (RX {rx})")
