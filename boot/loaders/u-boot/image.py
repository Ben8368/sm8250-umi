# SPDX-License-Identifier: GPL-2.0+
"""Assemble the CSOT RAM probe and check the actual Android v2 segments."""
import argparse
import gzip
import runpy
import subprocess
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def prop(node, name, kind="s"):
    return subprocess.check_output(
        ["fdtget", "-t", kind, "umi.dtb", node, name], text=True
    ).strip()


def check_ufs():
    # ABL rewrites exported symbols. Resolve the final providers by compatible.
    ufs = prop("/__symbols__", "ufs_mem_hc")
    require(prop(ufs, "interconnect-names").split() == ["ufs-ddr", "cpu-ufs"], "UFS names")
    args = prop(ufs, "interconnects", "u").split()
    require(len(args) == 12, "UFS path count")
    endpoints = (("aggre1-noc", 7), ("mc-virt", 1), ("gem-noc", 2), ("config-noc", 45))
    fabrics = {name for name, _ in endpoints} | {"system-noc"}
    providers = {}
    for child in subprocess.check_output(["fdtget", "-l", "umi.dtb", "/soc@0"], text=True).splitlines():
        if not child.startswith("interconnect@"):
            continue
        node = "/soc@0/" + child
        name = prop(node, "compatible").removeprefix("qcom,sm8250-")
        if name in fabrics:
            providers[name] = prop(node, "phandle", "u")
            require(prop(node, "#interconnect-cells", "u") == "2", name)
            require(int(prop(node, "qcom,bcm-voters", "u")) > 0, name)
    require(providers.keys() == fabrics, "missing SM8250 interconnect")
    for index, (name, port) in enumerate(endpoints):
        require(args[3 * index:3 * index + 3] == [providers[name], str(port), "0"], name)

    def handle(label):
        return prop(prop("/__symbols__", label), "phandle", "u")

    # The donor overlay redirects the tlmm label to an inert ABL sink.
    tlmm = "/soc@0/pinctrl@f100000"
    require("qcom,sm8250-pinctrl" in prop(tlmm, "compatible").split(), tlmm)
    reset = [prop(tlmm, "phandle", "u"), "180", "1"]
    require(prop(ufs, "reset-gpios", "u").split() == reset, "UFS reset")
    for rail, label in (("vcc", "vreg_l17a_3p0"), ("vccq", "vreg_l6a_1p2"),
                        ("vccq2", "vreg_s4a_1p8")):
        require(prop(ufs, rail + "-supply", "u") == handle(label), rail)
    pmic_a = prop("/__symbols__", "vreg_l17a_3p0").rsplit("/", 1)[0]
    require(prop(pmic_a, "vdd-l13-l16-l17-supply", "u") == handle("vreg_bob"), "L17A parent")
    require(prop(pmic_a, "vdd-l6-l9-supply", "u") == handle("vreg_s8c_1p35"), "L6A parent")
    for label, rail in (("vreg_bob", "vdd-bob"), ("vreg_s8c_1p35", "vdd-s8")):
        parent = prop("/__symbols__", label).rsplit("/", 1)[0]
        require(prop(parent, "qcom,pmic-id") == "c", label)
        require(prop(parent, rail + "-supply", "u") == handle("vph_pwr"), rail)


def check_tree():
    require(prop("/", "compatible").split() == ["xiaomi,umi", "qcom,sm8250"], "wrong board")
    require(prop("/", "qcom,msm-id", "x") == "164 20001", "wrong MSM ID")
    require(prop("/", "qcom,board-id", "x") == "2b 0", "wrong board ID")
    for label, driver in (("ufs_mem_hc", "qcom,ufshc"),
                          ("ufs_mem_phy", "qcom,sm8250-qmp-ufs-phy"),
                          ("usb_1_dwc3", "snps,dwc3")):
        node = prop("/__symbols__", label)
        require(driver in prop(node, "compatible").split(), label)
        if label == "usb_1_dwc3":
            require(prop(node.rsplit("/", 1)[0], "status") == "okay", node)
            properties = subprocess.check_output(["fdtget", "-p", "umi.dtb", node], text=True)
            if "status" not in properties.splitlines():
                continue
        require(prop(node, "status") == "okay", node)
    fb = prop("/__symbols__", "framebuffer")
    require([prop(fb, key, "u") for key in ("width", "height")] == ["1080", "2340"], fb)


def check_touch_tree():
    fb = prop("/__symbols__", "framebuffer")
    require(prop(fb, "rot", "u") == "3", "landscape console rotation")

    touch = prop("/__symbols__", "touchscreen")
    require(prop(touch, "compatible") == "st,fts", "touch controller binding")
    require(prop(touch, "reg", "x") == "49", "touch I2C address")
    bus = touch.rsplit("/", 1)[0]
    require(prop(bus, "status") == "okay", "touch I2C bus")
    require(prop(bus, "compatible").split() == ["xiaomi,umi-touch-i2c-gpio", "qcom,geni-i2c"],
            "U-Boot GPIO I2C and Linux GENI binding")
    tlmm = prop("/soc@0/pinctrl@f100000", "phandle", "u")
    require(prop(bus, "sda-gpios", "u").split() == [tlmm, "36", "0"], "touch SDA")
    require(prop(bus, "scl-gpios", "u").split() == [tlmm, "37", "0"], "touch SCL")
    require(prop(bus, "pinctrl-names").split() == ["default", "u-boot-gpio"],
            "touch I2C pinctrl")
    require(prop(touch, "reset-gpios", "u").split() == [tlmm, "38", "1"], "touch reset")
    require(prop(touch, "irq-gpios", "u").split() == [tlmm, "39", "1"], "touch IRQ")
    boost = prop("/regulator-touch-boost", "phandle", "u")
    require(prop(touch, "boost-supply", "u") == boost, "touch boost supply")
    pm8150b_gpio = "/soc@0/spmi@c440000/pmic@2/gpio@c000"
    require("qcom,pm8150b-gpio" in prop(pm8150b_gpio, "compatible").split(), "touch boost PMIC")
    require(prop("/regulator-touch-boost", "gpio", "u").split() ==
            [prop(pm8150b_gpio, "phandle", "u"), "5", "0"], "touch boost GPIO")

    for key in ("pon_pwrkey", "pon_resin"):
        require(prop(prop("/__symbols__", key), "status") == "okay", key)
    keys = "/gpio-keys"
    vol_up = keys + "/vol_up"
    pinctrl = prop("/__symbols__", "vol_up_n")
    pmic_gpio = prop(pinctrl.rsplit("/", 1)[0], "phandle", "u")
    require(prop(vol_up, "linux,code", "u") == "115", "volume up key code")
    require(prop(vol_up, "gpios", "u").split() == [pmic_gpio, "6", "1"], "volume up GPIO")
    require(prop(keys, "pinctrl-0", "u") == prop(pinctrl, "phandle", "u"), "volume up pinctrl")
    require(prop(pinctrl, "pins") == "gpio6" and prop(pinctrl, "power-source", "u") == "1",
            "volume up pin supply")
    require(prop(pinctrl, "bias-pull-up") == "", "volume up bias")

    dwc3 = prop("/__symbols__", "usb_1_dwc3")
    require(prop(dwc3.rsplit("/", 1)[0], "dr_mode") == "host", "U-Boot USB role")
    require(prop(dwc3, "dr_mode") == "otg", "Linux USB role")
    vbus = prop(prop("/__symbols__", "pm8150b_vbus"), "phandle", "u")
    require(prop(dwc3, "vbus-supply", "u") == vbus, "USB VBUS supply")


def check_payload(payload, persistent_env=None, touch=False, recovery_env=None):
    require(payload[56:60] == b"ARM\x64", "missing ARM64 Image header")
    if recovery_env:
        env = [line for line in recovery_env.read_bytes().splitlines()
               if line and not line.startswith(b"#")]
        commands = [line for line in env if line.startswith(b"bootcmd=")]
        serial = commands == [b"bootcmd=run serial_gadget"] and b"bootdelay=-2" in env
        menu = len(commands) == 1 and commands[0].startswith(b"bootcmd=if umi_menu;")
        require((serial or menu)
                and any(line.startswith(b"umi_recovery_boot=") for line in env),
                "missing Recovery startup or boot command")
        require(b"\0".join(env) + b"\0" in payload, "unexpected Recovery environment")
        return menu
    if persistent_env:
        env = [line for line in persistent_env.read_bytes().splitlines()
               if line and not line.startswith(b"#")]
        require(b"\0".join(env) + b"\0" in payload, "unexpected persistent environment")
        commands = [line for line in env if line.startswith(b"bootcmd=")]
        require(commands in ([b"bootcmd=run serial_gadget; run umi_efi_persist"],
                             [b"bootcmd=run umi_scan && run umi_auto; run serial_gadget"])
                and b"bootdelay=3" in env, "wrong persistent startup")
        return
    if touch:
        env = Path(__file__).with_name("efi-touch.env").read_bytes().splitlines()
        env = [b"bootdelay=-2", *(line for line in env if not line.startswith(b"#"))]
        require(b"\0".join(env) + b"\0" in payload, "unexpected touch menu environment")
        return
    env = Path(__file__).with_name("umi.env").read_bytes().splitlines()
    require(b"\0".join(env) + b"\0" in payload, "unexpected compiled environment")
    require(b"bootcmd=run serial_gadget" in env and b"bootdelay=-2" in env, "wrong startup")
    for key in (b"preboot=", b"bootmenu_", b"bootretry=", b"altbootcmd="):
        require(not any(line.startswith(key) for line in env), "unexpected automatic command")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("packer")
    parser.add_argument("donor", type=Path)
    parser.add_argument("--pack", action="store_true")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--persistent-env", type=Path)
    profile.add_argument("--touch", action="store_true")
    profile.add_argument("--recovery-env", type=Path)
    args = parser.parse_args()
    tools = runpy.run_path(args.packer)
    header, _, _, donor_tree = tools["split_boot"](args.donor.read_bytes())
    if not args.pack:
        Path("donor.dtb").write_bytes(donor_tree)
        return
    check_tree()
    check_ufs()
    payload = Path("src/u-boot-nodtb.bin").read_bytes()
    recovery_menu = check_payload(payload, args.persistent_env, args.touch, args.recovery_env)
    if args.touch or recovery_menu:
        check_touch_tree()
    tree = Path("umi.dtb").read_bytes()
    # ABL v2 expects both gzip streams. No OS or donor initramfs is included.
    kernel = gzip.compress(payload, mtime=0)
    ramdisk = gzip.compress(b"", mtime=0)
    image = tools["pack_boot"](header, kernel, ramdisk, tree, b"")
    read_header, gz, rd, dtb = tools["split_boot"](image)
    require(gzip.decompress(gz) == payload and gzip.decompress(rd) == b"" and dtb == tree,
            "boot image readback failed")
    require(not read_header[64:576].strip(b"\0") and not read_header[608:1632].strip(b"\0"),
            "unexpected boot arguments")
    Path("umi-serial.img").write_bytes(image)


if __name__ == "__main__":
    main()
