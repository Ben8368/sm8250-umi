"""Wired only: replace, do not co-register, Armbian's FG/SMB5 drivers."""
from shutil import copy2
import subprocess
import apply_adc5_fix as adc
import apply_pd_diagnostics as pd
from source_layout import POWER_GROUPS, POWER_HEADERS

supply = linux / 'drivers/power/supply'
dest = supply / 'umi-wired'
dest.mkdir()
power = inputs / 'kernel/power'
for name in POWER_HEADERS:
    copy2(power / name, dest / name)
for group, symbol in [('qcom_fg', 'BATTERY_QCOM_FG_UMI'),
                      ('qcom_pm8150b_charger', 'CHARGER_QCOM_SMB5_UMI')]:
    for unit in POWER_GROUPS[group]:
        copy2(power / (unit + '.c'), dest)
    append(dest / 'Makefile', f'obj-$(CONFIG_{symbol}) += {group}.o')
    append(dest / 'Makefile', group + '-y := ' + ' '.join(u + '.o' for u in POWER_GROUPS[group]))
append(supply / 'Makefile', 'obj-y += umi-wired/')
(dest / 'Kconfig').write_text((power / 'Kconfig').read_text().split('config CHARGER_BQ25970_CORE')[0])
append(supply / 'Kconfig', 'source "drivers/power/supply/umi-wired/Kconfig"')
for name in ('qcom,pm8150b-fg.yaml', 'qcom,pm8150b-charger.yaml'):
    copy2(power / 'bindings' / name, linux / 'Documentation/devicetree/bindings/power/supply')
source_pin = work / 'kernel-source.tsv'
linux_73 = source_pin.is_file() and source_pin.read_text().split()[0].startswith('7.3.')
if not linux_73:
    adc.stage(linux)
# A coldplug synthetic uevent can race power-supply initialization. Skip only
# transiently unavailable attributes while serializing that event; sysfs reads
# retain the kernel's normal -EAGAIN behavior.
subprocess.run(['patch', '-p1', '--batch', '--forward', '--fuzz=0',
                '--no-backup-if-mismatch', '-i',
                here / 'drivers/power/power-supply-uevent-eagain.patch'],
               cwd=linux, check=True)
# Reuse the pinned RX and TCPM fixes with a smaller native diagnostic budget.
import hashlib
import tcpm_fixed_profile
# The platform applies 0071 before staging. Preserve its signal TX completion
# and restore the ISR's device pointer for the lab RX diagnostics.
if linux_73:
    # The 7.3 kernel gained a shared PPS/SPR AVS API. Use the reviewed
    # contextual patches; a later Stable change in these hunks must stop.
    patches = ['adc5-7.3.patch', 'tcpm-7.3.patch', 'pdphy-7.3.patch']
    if not lab:
        patches.append('tcpm-native-7.3.patch')
    for patch in patches:
        subprocess.run(['git', '-C', linux, 'apply', '--check',
                        here / 'drivers/power/wired' / patch], check=True)
        subprocess.run(['git', '-C', linux, 'apply',
                        here / 'drivers/power/wired' / patch], check=True)
else:
    pdphy_after_signal_tx = '562b7971cde8f1e4c402611b12aac394602d9dd09f4e13d10e1141c3f01dfaf0'
    for name, expected in ((pd.TCPM, pd.ORIGINAL[pd.TCPM]), (pd.PDPHY, pdphy_after_signal_tx)):
        target = linux / name
        if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Unexpected TCPM/PHY baseline: {name}')
        text = target.read_text()
        if name == pd.TCPM:
            # The 1024-entry log overflowed before the second PPS start.
            # Use the existing lazy, failure-tolerant allocation for debugfs.
            text = pd.replace_once(text, "#define LOG_BUFFER_ENTRIES\t1024",
                                   "#define LOG_BUFFER_ENTRIES\t16384")
            for old, new in pd.TCPM_EDITS:
                text = pd.replace_once(text, old, new)
            text = tcpm_fixed_profile.transform(text, pd.replace_once)
            if not lab:
                # Port contract ONLINE is tri-state. The board supplies the
                # boolean system-power view, including while SMB5 is suspended.
                text = pd.replace_once(text, 'static enum power_supply_property tcpm_psy_props[] = {',
                                       'static enum power_supply_property tcpm_psy_props[] = {\n'
                                       '\tPOWER_SUPPLY_PROP_SCOPE,')
                text = pd.replace_once(text, '\tcase POWER_SUPPLY_PROP_ONLINE:\n\t\tret = tcpm_psy_get_online(port, val);',
                                       '\tcase POWER_SUPPLY_PROP_SCOPE:\n'
                                       '\t\tval->intval = POWER_SUPPLY_SCOPE_DEVICE;\n\t\tbreak;\n'
                                       '\tcase POWER_SUPPLY_PROP_ONLINE:\n\t\tret = tcpm_psy_get_online(port, val);')
                # Sink selection may not change the native DRP source capabilities.
                text = pd.replace_once(text, 'tcpm_profile_fixed_mv(const struct pd_data *data)',
                                       'tcpm_profile_fixed_mv(const struct tcpm_port *port, const struct pd_data *data)')
                text = pd.replace_once(text, 'if (data->source_desc.pdo[0])\n\t\treturn -EOPNOTSUPP;',
                                       'if (memcmp(data->source_desc.pdo, port->pd_list[0]->source_desc.pdo,\n'
                                       '\t\t   sizeof(data->source_desc.pdo)))\n\t\treturn -EOPNOTSUPP;')
                text = text.replace('tcpm_profile_fixed_mv(port->pd_list[i])',
                                    'tcpm_profile_fixed_mv(port, port->pd_list[i])')
        else:
            isr_switch = '\n\tswitch (irq_data->virq) {\n\tcase PMIC_PDPHY_SIG_TX_IRQ:'
            text = pd.replace_once(text, isr_switch,
                                   '\n\tstruct device *dev = pmic_typec_pdphy->dev;\n' + isr_switch)
            text = pd.transform(name, text, (power / 'pmic_pdphy_receive.inc').read_text())
            # SIG_RX to TCPM handling took 40 ms in one trace. Mark the
            # handoff to distinguish PHY work from TCPM queueing next time.
            # Keep the same serialized item and cancel_work_sync teardown.
            text = pd.replace_once(
                text,
                'dev_info_ratelimited(dev, "umi-pdphy rx_irq_signal\\n");\n'
                '\t\tschedule_work(&pmic_typec_pdphy->reset_work);',
                'queue_work(system_highpri_wq, &pmic_typec_pdphy->reset_work);\n'
                '\t\tdev_info_ratelimited(dev, "umi-pdphy rx_irq_signal\\n");')
            handoff = 'tcpm_pd_hard_reset(pmic_typec_pdphy->tcpm_port);'
            text = pd.replace_once(
                text, handoff, handoff +
                '\n\tdev_info_ratelimited(pmic_typec_pdphy->dev, "umi-pdphy rx_reset_dispatched\\n");')
        target.write_text(text)
copy2(power / 'umi-pm8150b.dtsi', board)
copy2(here / 'drivers/power/wired/wired-pd.dtsi', board)
copy2(here / 'drivers/power/umi-fuel-gauge.dtsi', board)
if not lab:
    append(csot, '#define UMI_NATIVE_DRP')
    copy2(here / 'drivers/power/wired/native-power-labels.dtsi', board)
    append(csot, '#include "native-power-labels.dtsi"')
append(csot, '#include "umi-pm8150b.dtsi"\n#include "wired-pd.dtsi"\n'
             '#include "umi-fuel-gauge.dtsi"')
