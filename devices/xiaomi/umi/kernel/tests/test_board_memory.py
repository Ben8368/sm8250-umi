# SPDX-License-Identifier: GPL-2.0-only
"""Board memory accepts the intended DT encoding and rejects drift in the DTB."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

VERIFY = Path(__file__).resolve().parents[2] / "hardware/memory_map.py"
DTS = """/dts-v1/;
/ {
    #address-cells = <2>;
    #size-cells = <2>;
    reserved-memory {
        #address-cells = <2>;
        #size-cells = <2>;
        ranges;
        ramoops@b0000000 {
            reg = <0 0xb0000000 0 0x400000>;
            compatible = "ramoops";
            no-map;
            record-size = <0>;
            console-size = <0x200000>;
            pmsg-size = <0x200000>;
            ecc-size = <0>;
        };
        dfps-data@9e300000 {
            reg = <0 0x9e300000 0 0x100000>;
        };
        fastrpc {
            compatible = "shared-dma-pool";
            size = <0 0x2000000>;
            alignment = <0 0x400000>;
            alloc-ranges = <0 0 0 0xffffffff>;
            reusable;
        };
    };
};
"""


class BoardMemoryTests(unittest.TestCase):
    def test_packed_dtb(self):
        with tempfile.TemporaryDirectory() as directory:
            dtb = Path(directory) / "boot-csot.dtb"
            cases = (
                ("", "", ""),
                ("console-size = <0x200000>", "console-size = <0x100000>", "/console-size"),
                ("reg = <0 0x9e300000 0 0x100000>", "reg = <0 0x9e300000 0 0x200000>", "/reg"),
                ("alignment = <0 0x400000>", "alignment = <0 0x200000>", "/alignment"),
                ("0 0 0 0xffffffff", "0 0 1 0", "/alloc-ranges"),
                ("reusable;", "reusable; reg = <0 0xc0000000 0 0x2000000>;", "/reg"),
                ("reusable;", "reusable = <1>;", "/reusable"),
                ("reusable;", "reusable; status = \"disabled\";", "/status"),
                ("ranges;", "ranges; status = \"disabled\";", "/status"),
            )
            for old, new, error in cases:
                with self.subTest(old=old, new=new):
                    self.assertIn(old, DTS)
                    subprocess.run(["dtc", "-q", "-o", dtb], input=DTS.replace(old, new, 1),
                                   text=True, check=True)
                    result = subprocess.run([sys.executable, "-B", VERIFY, dtb],
                                            text=True, capture_output=True)
                    self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
                    if error:
                        self.assertIn(error + ":", result.stderr)

    def test_working_fdt_after_fixups(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source = work / "umi.dts"
            source.write_text(DTS, encoding="utf-8")
            base = work / "boot-csot.dtb"
            working = work / "working.dtb"
            subprocess.run(["dtc", "-q", "-o", base, source], check=True)

            # Model a loader's handoff with runtime RAM banks and its own bootargs.
            # The shared reservations must survive even when the DTB bytes change.
            fixups = work / "working.dtsi"
            fixups.write_text(
                '/ { memory@80000000 { device_type = "memory"; reg = <0 0x80000000 0 0x20000000>; };'
                ' chosen { bootargs = "console=tty0"; }; };\n',
                encoding="utf-8",
            )
            source.write_text(DTS + '/include/ "working.dtsi"\n', encoding="utf-8")

            def verify_both():
                subprocess.run(["dtc", "-q", "-o", working, source], check=True)
                return subprocess.run([sys.executable, "-B", VERIFY, base, working],
                                      text=True, capture_output=True)

            good = verify_both()
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertIn(f"PASS: {base}:", good.stdout)
            self.assertIn(f"PASS: {working}:", good.stdout)
            self.assertNotEqual(base.read_bytes(), working.read_bytes())

            with fixups.open("a", encoding="utf-8") as stream:
                stream.write('&{/reserved-memory/fastrpc} { alignment = <0 0x200000>; };\n')
            drifted = verify_both()
            self.assertEqual(drifted.returncode, 1)
            self.assertIn(f"PASS: {base}:", drifted.stdout)
            self.assertIn(f"{working}: Umi board memory mismatch: /reserved-memory/fastrpc/alignment:",
                          drifted.stderr)
