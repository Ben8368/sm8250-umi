"""Read back the *compiled* CSOT profile, without touching a device."""
from pathlib import Path
import runpy
import subprocess
import sys

memory = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'hardware/memory_map.py'))['load']()

blob, refresh = sys.argv[1:3]
lab = len(sys.argv) == 3 or sys.argv[3] == '1'
rx_profile = sys.argv[4] if len(sys.argv) > 4 else 'off'
touch_profile = sys.argv[5] if len(sys.argv) > 5 else 'off'

audio_profile = sys.argv[6] if len(sys.argv) > 6 else '0'
modem_profile = sys.argv[7] if len(sys.argv) > 7 else '0'


def get(node, prop, kind='s'):
    return subprocess.check_output(['fdtget', '-t', kind, blob, node, prop], text=True).strip()


def node(label):
    if not lab and label == 'tlmm':
        label = 'fnos_live_tlmm'
    return get('/__symbols__', label)


def properties(path):
    return subprocess.check_output(['fdtget', '-p', blob, path], text=True).split()


def phandle(path):
    return get(path, 'phandle', 'u')


def require(condition, context):
    if not condition:
        raise SystemExit('Unexpected compiled CSOT DTB: ' + context)


require(refresh == '90', 'refresh selector')
require(touch_profile == 'off' or (touch_profile == 'st-fts' and not lab and refresh == '90'), 'touch selector')
if touch_profile == 'st-fts':
    touch = node('umi_touch')
    bus = touch.rsplit('/', 1)[0]
    boost = node('umi_touch_boost')
    gpio = phandle(node('tlmm'))
    require(bus == '/soc@0/geniqup@ac0000/i2c@a94000'
            and get(bus, 'status') == 'okay', 'ST FTS GENI bus')
    require(get(touch, 'status') == 'okay' and get(touch, 'reg', 'x') == '49'
            and get(touch, 'compatible') == 'xiaomi,umi-st-fts', 'ST FTS binding')
    require(get(touch, 'interrupt-parent', 'u') == gpio
            and get(touch, 'interrupts', 'u') == '39 8'
            and get(touch, 'reset-gpios', 'u') == f'{gpio} 38 1', 'ST FTS GPIOs')
    require(get(touch, 'vdd-supply', 'u') == phandle('/soc@0/rsc@18200000/regulators-1/ldo1')
            and get(touch, 'avdd-supply', 'u') == phandle('/vreg-touch-vddio')
            and get(touch, 'boost-supply', 'u') == phandle(boost), 'ST FTS supplies')
    require(get(boost, 'gpio', 'u') == f"{phandle('/soc@0/spmi@c440000/pmic@2/gpio@c000')} 5 0"
            and get(boost, 'startup-delay-us', 'u') == '4000'
            and 'enable-active-high' in properties(boost), 'ST FTS boost')
else:
    require('umi_touch_boost' not in properties('/__symbols__'), 'ST FTS disabled profile')
require(get('/', 'model') == 'Xiaomi Mi 10 (CSOT)', 'panel variant')
require(modem_profile in ('0', '1'), 'modem selector')
if not lab:
    rc0 = '/soc@0/pcie@1c00000'
    smmu_path = '/soc@0/iommu@15000000'
    smmu = phandle(smmu_path)
    # Linux 6.18 of_map_id() still expects four cells per entry. The
    # Qualcomm PCIe driver accepts this legacy layout with a two-cell SMMU.
    require(get(rc0, 'status') == 'okay' and get(smmu_path, '#iommu-cells', 'u') == '2'
            and get(rc0, 'iommu-map', 'u') == f'0 {smmu} 7168 1 256 {smmu} 7169 1',
            'QCA6390 RC0 requester IDs and Linux 6.18 IOMMU map')
    rc2 = '/soc@0/pcie@1c10000'
    if modem_profile == '1':
        gic = '/soc@0/interrupt-controller@17a00000'
        pmic = '/soc@0/spmi@c440000/qcom,pmxprairie@8'
        power = node('umi_sdx55_power')
        require(get(rc2, 'status') == 'okay' and 'xiaomi,flashless-sdx55' in properties(rc2)
                and get('/soc@0/phy@1c16000', 'status') == 'okay', 'LTE PCIe RC2/PHY')
        require(get(rc2, 'iommu-map', 'u') == f'0 {smmu} 7424 1 256 {smmu} 7425 1',
                'LTE RC2 requester IDs and SMMU stream IDs')
        require(get(rc2, 'msi-parent', 'u') == phandle(gic) and 'msi-controller' in properties(gic)
                and get(gic, 'mbi-ranges', 'u') == '864 32'
                and get(gic, 'mbi-alias', 'x') == '0 17a10000', 'LTE GICv3 MBI')
        require(get(pmic, 'reg', 'u') == '8 0' and power == pmic + '/modem-power@800'
                and get(rc2, 'vddpe-3v3-supply', 'u') == phandle(power)
                and get(power, 'ap2mdm-status-gpios', 'u') == f"{phandle(node('tlmm'))} 56 0",
                'LTE PMX55 and status GPIO')
    else:
        require('umi_sdx55_power' not in properties('/__symbols__'), 'LTE disabled profile')
if not lab:
    bluetooth = '/soc@0/geniqup@9c0000/serial@998000/bluetooth'
    ufs = '/soc@0/ufshc@1d84000'
    require('qcom,sm8250-ufshc' in get(ufs, 'compatible').split()
            and 'xiaomi,umi-reserved-luns' in properties(ufs), 'reserved UFS LUN policy')
    pmu = '/qca6390-pmu'
    require(get(bluetooth, 'compatible') == 'qcom,qca6390-bt', 'Bluetooth remains enabled')
    require(get(bluetooth, 'local-bd-address', 'bx') == 'ad e1 fb 59 87 48',
            'fixed Bluetooth controller address')
    require(not {'pinctrl-0', 'pinctrl-names', 'enable-gpios', 'swctrl-gpios'} & set(properties(bluetooth)),
            'Bluetooth must not claim the PMU pins')
    require(get(pmu, 'bt-enable-gpios', 'u').split()[-2:] == ['21', '0'], 'PMU must retain BT_EN')
    for name, ldo in zip(('rfacmn', 'aon', 'btcmx', 'rfa0p8', 'rfa1p2', 'rfa1p7'), (0, 1, 4, 5, 6, 7)):
        require(get(bluetooth, f'vdd{name}-supply', 'u') == phandle(f'{pmu}/regulators/ldo{ldo}'),
                f'Bluetooth PMU vdd{name} supply')
    glue = '/soc@0/usb@a6f8800'
    dwc3 = glue + '/usb@a600000'
    pmic = '/soc@0/spmi@c440000/pmic@2'
    typec = pmic + '/typec@1500'
    connector = typec + '/connector'
    vbus = pmic + '/usb-vbus-regulator@1100'
    require(get(glue, 'status') == 'okay' and get(dwc3, 'dr_mode') == 'otg'
            and 'usb-role-switch' in properties(dwc3)
            and get(dwc3, 'role-switch-default-mode') == 'peripheral'
            and get(dwc3, 'maximum-speed') == 'high-speed', 'USB 2.0 dual-role controller')
    require(get(typec, 'status') == 'okay' and get(vbus, 'status') == 'okay'
            and get(typec, 'vdd-vbus-supply', 'u') == phandle(vbus), 'Type-C VBUS supply')
    require(get(connector, 'data-role') == get(connector, 'power-role') == 'dual'
            and {'source-pdos', 'sink-pdos'} <= set(properties(connector)), 'Type-C dual roles')
    for suffix, fixed in [('', '2601912c'), ('/capabilities/caps-0', '2601912c'),
                          ('/capabilities/caps-1', '2601912c 2d12c')]:
        require(get(connector + suffix, 'source-pdos', 'x') == '2601912c'
                and get(connector + suffix, 'sink-pdos', 'x') == fixed + ' c0dc213c',
                'native fixed PD and PPS capabilities')
    charger = pmic + '/charger@1000'
    require(get(charger, 'power-supplies', 'u') == phandle(typec)
            and get(charger, 'qcom,fuel-gauge', 'u') == phandle(pmic + '/fuel-gauge@4000')
            and get(charger, 'monitored-battery', 'u') == phandle('/battery')
            and get('/thermal-zones/wired-pd-thermal', 'thermal-sensors', 'u') == phandle(charger),
            'wired SMB5 inputs')
    usb_endpoint = dwc3 + '/ports/port@0/endpoint'
    typec_endpoint = connector + '/ports/port@0/endpoint'
    require(get(usb_endpoint, 'remote-endpoint', 'u') == phandle(typec_endpoint)
            and get(typec_endpoint, 'remote-endpoint', 'u') == phandle(usb_endpoint),
            'Type-C to DWC3 USB2 endpoint graph')
    qup = '/soc@0/geniqup@8c0000'
    bus = node('i2c15')
    pump = node('umi_pps')
    require(bus == qup + '/i2c@884000' and pump == bus + '/charger@66'
            and all(get(path, 'status') == 'okay' for path in (qup, bus, pump)),
            'native PPS I2C15 bus and device')
    require(get('/thermal-zones/wired-pps-thermal', 'thermal-sensors', 'u') == phandle(pump),
            'native PPS thermal sensor')
if lab:
    port = node('pm8150b_typec') + '/connector'
    require(get(port, 'power-role') == 'sink' and get(port, 'data-role') == 'device', 'USB roles')
    require('source-pdos' not in properties(port), 'OTG')
    pdos = [int(v, 16) for v in get(port + '/capabilities/caps-1', 'sink-pdos', 'x').split()]
    require(any(v >> 30 == 0 and (v >> 10 & 1023) == 180 for v in pdos), '9 V fixed PDO')
    require(any(v >> 28 == 12 for v in pdos), 'PPS APDO')
    require(get(node('umi_nfc'), 'compatible') == 'nxp,sn100t', 'umi_nfc')
    require(get(node('umi_nfc'), 'reg', 'x') == '28', 'NFC I2C address')

for label, compatible in [('umi_charger', 'qcom,pm8150b-charger'), ('umi_fg', 'qcom,pm8150b-fg'),
                          ('umi_pps', 'xiaomi,umi-bq25970')]:
    require(get(node(label), 'compatible') == compatible, label)
pump, charger, gpio = node('umi_pps'), node('umi_charger'), phandle(node('tlmm'))
require(pump == node('i2c15') + '/charger@66' and get(pump, 'reg', 'x') == '66'
        and get(pump, 'interrupt-parent', 'u') == gpio
        and get(pump, 'interrupts', 'u') == '68 2', 'BQ25970 bus and falling-edge IRQ')
require(get(pump, 'power-supplies', 'u') == phandle(node('pm8150b_typec'))
        and get(pump, 'xiaomi,switch-charger', 'u') == phandle(charger)
        and get(pump, 'xiaomi,fuel-gauge', 'u') == phandle(node('umi_fg')), 'PPS supply references')
if rx_profile == 'off':
    rx_symbols = {'umi_wireless_rx', 'umi_divider'}
    require(not rx_symbols.intersection(properties('/__symbols__'))
            and 'qcom,wireless-rx' not in properties(charger), 'wireless RX disabled profile')
if lab:
    if rx_profile != 'off':
        require(rx_profile in ('observe', 'link', 'epp', 'buck'), 'wireless RX profile selector')
        rx = node('umi_wireless_rx')
        divider = node('umi_divider')
        bus = node('i2c16')
        pmic_gpio = phandle(node('pm8150b_gpios'))
        require(get(bus, 'status') == 'okay' and rx == bus + '/charger@61'
                and divider == bus + '/voltage-divider@55', 'wireless I2C bus')
        require(get(rx, 'compatible') == 'xiaomi,umi-rx1619' and get(rx, 'reg', 'x') == '61'
                and get(rx, 'interrupts-extended', 'u') == f'{gpio} 157 3'
                and get(rx, 'enable-gpios', 'u') == f'{gpio} 155 1'
                and get(rx, 'power-good-gpios', 'u') == f'{pmic_gpio} 7 0', 'RX1619 wiring')
        require(get(divider, 'compatible') == 'xiaomi,umi-ln8282'
                and get(divider, 'reg', 'x') == '55'
                and get(divider, 'power-supplies', 'u') == phandle(rx), 'LN8282 node')
        for prop, target in [('qcom,wireless-rx', rx), ('qcom,wireless-divider', divider),
                             ('qcom,wireless-pump-monitor', pump)]:
            require(get(charger, prop, 'u') == phandle(target), prop)
        for prop, pin in [('q1', 82), ('switch', 152), ('pass', 153), ('hw-sleep', 78)]:
            require(get(charger, f'wireless-{prop}-gpios', 'u') == f'{gpio} {pin} 0',
                    f'wireless {prop} GPIO')
        pump_off = node('rx_pump_off')
        require(get(charger, 'wireless-pump-gpios', 'u') == f'{pmic_gpio} 1 0'
                and get(charger, 'pinctrl-0', 'u') == phandle(pump_off)
                and 'output-low' in properties(pump_off), 'wireless pump defaults off')
else:
    pon = '/soc@0/spmi@c440000/pmic@0/pon@800'
    require(get(pon, 'compatible') == 'qcom,pm8998-pon'
            and get(pon, 'mode-bootloader', 'u') == '2', 'PM8150 Fastboot reboot mode')
    if not lab:
        secondary_pon = '/soc@0/spmi@c440000/pmic@a/pon@800'
        require(get(secondary_pon, 'compatible') == 'qcom,pm8916-pon'
                and get(secondary_pon, 'status') == 'disabled', 'secondary PON reboot-mode collision')
    ramoops = memory['ramoops']
    ramoops_node = f"/reserved-memory/ramoops@{ramoops['base']:x}"
    require(get(ramoops_node, 'compatible') == 'ramoops'
            and get(ramoops_node, 'console-size', 'x') == f"{ramoops['console-size']:x}", 'ramoops console log')
    pmic = '/soc@0/spmi@c440000/pmic@2'
    charger = pmic + '/charger@1000'
    channels = [('usb_in_i_uv', 2, 7), ('usb_in_v_div_16', 2, 8), ('mid_chg_div6', 2, 0x1e),
                ('cam_therm1', 4, 0x4d), ('conn_therm', 2, 0x4f), ('quiet_therm', 0, 0x4d),
                ('wireless_therm', 2, 0x4d), ('xo_therm', 4, 0x4e)]
    cells = []
    for name, sid, index in channels:
        adc = f'/soc@0/spmi@c440000/pmic@{sid}/adc@3100'
        require(get(adc, 'compatible') == 'qcom,spmi-adc5'
                and ('status' not in properties(adc) or get(adc, 'status') == 'okay')
                and get(f'{adc}/channel@{index:x}', 'label') == name, 'ADC5 input ' + name)
        cells.extend([phandle(adc), str(index)])
    require(get(charger, 'status') == 'okay'
            and get(charger, 'io-channel-names').split() == [c[0] for c in channels]
            and get(charger, 'io-channels', 'u').split() == cells,
            'PM8150B charger ADC5 channels')
    require(get('/soc@0/gpu@3d00000/zap-shader', 'firmware-name') == 'qcom/sm8250/a650_zap.mbn',
            'Adreno early ZAP firmware path')
    if touch_profile == 'off':
        require(get('/soc@0/geniqup@ac0000/i2c@a94000', 'status') == 'disabled', 'FTS off')
    adsp = '/soc@0/remoteproc@17300000'
    amps = '/soc@0/geniqup@9c0000/i2c@98c000'
    require(audio_profile == '0' or (audio_profile == '1' and refresh == '90'), 'audio selector')
    audio_status = 'okay' if audio_profile == '1' else 'disabled'
    for path in (adsp, '/sound', '/soc@0/pinctrl@33c0000', '/soc@0/codec@3370000',
                 '/soc@0/rxmacro@3200000', '/soc@0/txmacro@3220000',
                 '/soc@0/soundwire@3210000', '/soc@0/soundwire@3230000',
                 '/audio-codec', f'{amps}/speaker-amp@40', f'{amps}/speaker-amp@42'):
        require(get(path, 'status') == audio_status, path)
    if audio_profile == '1':
        require(get(adsp, 'firmware-name') == 'qcom/sm8250/xiaomi/umi/adsp.mdt', 'Umi ADSP firmware')
        require(get('/soc@0/soundwire@3210000/wcd9380-rx@0,4', 'reg', 'u') == '0 4'
                and get('/soc@0/soundwire@3230000/wcd9380-tx@0,3', 'reg', 'u') == '0 3',
                'Umi WCD9380 SoundWire link and unique IDs')
        top = phandle(f'{amps}/speaker-amp@42')
        bottom = phandle(f'{amps}/speaker-amp@40')
        require(get('/sound/speaker-dai-link/codec', 'sound-dai', 'u') == f'{top} 0 {bottom} 0',
                'Umi amplifier stereo order')
        require(get('/sound/mm2-dai-link/cpu', 'sound-dai', 'u').split()[-1] == '1'
                and get('/sound/wcd-capture-dai-link/cpu', 'sound-dai', 'u').split()[-1] == '120',
                'Umi internal microphone route')
fb = node('framebuffer')
require('status' not in properties(fb) or get(fb, 'status') == 'okay', 'framebuffer hand-off')
require(fb == '/chosen/framebuffer@9c000000' and get(fb, 'compatible') == 'simple-framebuffer', 'ABL framebuffer')
require([get(fb, prop, 'u') for prop in ('width', 'height', 'stride')] == ['1080', '2340', '4320']
        and get(fb, 'format') == 'a8r8g8b8', 'ABL framebuffer layout')
splash = node('cont_splash_mem')
require(get(fb, 'reg', 'x') == get(splash, 'reg', 'x') == '0 9c000000 0 2300000', 'splash reservation')
require('no-map' in properties(splash), 'splash no-map')
dfps = memory['dfps-data']
require(get(f"/reserved-memory/dfps-data@{dfps['base']:x}", 'reg', 'x')
        == f"0 {dfps['base']:x} 0 {dfps['size']:x}", 'DFPS reservation')
panel = node('umi_csot')
mdss, dsi, phy, output = (node(label) for label in
    ('mdss', 'mdss_dsi0' if lab else 'fnos_live_dsi0', 'mdss_dsi0_phy', 'mdss_dsi0_out'))
require(all(get(path, 'status') == 'okay' for path in (mdss, dsi, phy)), 'MDSS/DSI/PHY status')
require(get(mdss, 'resets', 'u').split() == [phandle(node('dispcc')), '0'], 'MDSS core reset')
require('refgen-supply' not in properties(dsi), 'legacy DSI refgen-supply')
require(get(dsi, 'vdda-supply', 'u') == phandle(node('vreg_l9a_1p2')), 'DSI LDO9 supply')
require(get(phy, 'vdds-supply', 'u') == phandle(node('vreg_l5a_0p88')), 'DSI PHY LDO5 supply')
require(panel == dsi + '/panel@0', 'panel on DSI0')
endpoint = node('umi_csot_in')
require(get(output, 'data-lanes', 'u') == '0 1 2 3'
        and get(output, 'remote-endpoint', 'u') == phandle(endpoint)
        and get(endpoint, 'remote-endpoint', 'u') == phandle(output), 'DSI panel graph')
require(get(panel, 'compatible') == 'xiaomi,umi-csot', 'panel compatible')
gpio = phandle(node('tlmm'))
require(get(panel, 'reset-gpios', 'u').split() == [gpio, '12', '1'], 'reset GPIO')
require('disprate-gpios' in properties(panel), 'panel rate-select ownership')
require(get(panel, 'disprate-gpios', 'u').split() == [gpio, '50', '0'], 'rate GPIO')
reserved = list(map(int, get(node('tlmm'), 'gpio-reserved-ranges', 'u').split()))
require(len(reserved) % 2 == 0, 'GPIO reservation format')
ranges = list(zip(reserved[::2], reserved[1::2]))
require(not any(start <= 12 < start + count for start, count in ranges), 'panel reset GPIO12 is reserved')
require(not any(start <= 68 < start + count for start, count in ranges), 'BQ25970 IRQ GPIO68 is reserved')
require(not any(start <= 50 < start + count for start, count in ranges),
        'GPIO50 reservation for selected refresh rate')
print('PASS: compiled native CSOT display profile (' + refresh + ' Hz, RX ' + rx_profile + ')')
