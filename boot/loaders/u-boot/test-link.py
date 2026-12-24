# SPDX-License-Identifier: GPL-2.0+
"""Check SM8250 UFS link inputs in a compiled DTB using dtc tools."""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path


def get(tree, node, prop, kind="u"):
    return subprocess.check_output(
        ["fdtget", "-t", kind, str(tree), node, prop], text=True
    ).strip()


def check(tree):
    def symbol(label):
        return get(tree, "/__symbols__", label, "s")

    def handle(label):
        return get(tree, symbol(label), "phandle")

    def require(condition, label):
        if not condition:
            raise ValueError(label)

    phy = symbol("ufs_mem_phy")
    ufs = symbol("ufs_mem_hc")
    require(get(tree, phy, "clock-names", "s").split() == ["ref", "ref_aux", "qref"],
            "PHY clock names")
    clocks = get(tree, phy, "clocks").split()
    require(len(clocks) == 6 and clocks[2] == handle("gcc") and
            clocks[3] == "166" and clocks[4:] == [handle("gcc"), "148"],
            "SM8250 PHY auxiliary and reference clocks")
    for prop, label, voltage in (("vdda-phy-supply", "vreg_l5a_0p88", "880000"),
                                 ("vdda-pll-supply", "vreg_l9a_1p2", "1200000")):
        require(get(tree, phy, prop) == handle(label), prop)
        for limit in ("regulator-min-microvolt", "regulator-max-microvolt"):
            require(get(tree, symbol(label), limit) == voltage, limit)
    table = symbol("ufs_opp_table")
    require(get(tree, ufs, "operating-points-v2") == get(tree, table, "phandle"),
            "UFS OPP reference")
    rates = get(tree, table + "/opp-300000000", "opp-hz").split()
    require(len(rates) == 16 and rates[6:8] == ["0", "300000000"],
            "UniPro 300 MHz OPP")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dtb", type=Path)
    tree = parser.parse_args().dtb
    check(tree)
    with tempfile.TemporaryDirectory() as directory:
        altered = Path(directory) / "altered.dtb"
        phy = get(tree, "/__symbols__", "ufs_mem_phy", "s")
        for prop, value, kind in (("clock-names", "ref ref_aux", "s"),
                                  ("vdda-phy-supply", "0", "u"),
                                  ("vdda-pll-supply", "0", "u")):
            shutil.copyfile(tree, altered)
            subprocess.run(["fdtput", "-t", kind, str(altered), phy, prop, *value.split()],
                           check=True)
            try:
                check(altered)
            except ValueError:
                continue
            raise AssertionError("Accepted invalid " + prop)
    print("PASS: UFS PHY clocks, fixed rails, UniPro OPP and 3 invalid fixtures")


if __name__ == "__main__":
    main()
