#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Capture a Linux EFI boot on QEMU virt. Inspect the frames before claiming success."""
import argparse
from hashlib import sha256
from pathlib import Path
import runpy
import socket
import subprocess
import tempfile
import time


INPUTS = {
    "LINUX.EFI": "9b7fee5c5c08ab1b0b7a65cff7a107869f5fd78af74ed8a0218af49c1a95cd76",
    "INITRD.GZ": "3c2b829ff46b7e3a572e466faaa35e966281d59a6dba1f4d60150de6e054f78a",
}
qmp = runpy.run_path(str(Path(__file__).with_name("test-fdt-diag-qemu.py")))["qmp"]


def boot_args(stage, work, fat):
    if fat:
        print(sha256(stage.read_bytes()).hexdigest(), stage, flush=True)
        return [
            "-drive", f"if=none,file={str(stage).replace(',', ',,')},format=raw,readonly=on,id=probe",
            "-device", "virtio-blk-device,drive=probe",
        ]
    for name, expected in INPUTS.items():
        path = work / name
        subprocess.run(["mcopy", "-i", stage, "::" + name, path], check=True)
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"unexpected staged {name}")
        print(expected, name, flush=True)
    return [
        "-kernel", work / "LINUX.EFI", "-initrd", work / "INITRD.GZ",
        "-append", "console=tty0 rdinit=/umi-probe loglevel=7 panic=5",
    ]


def capture(stage, firmware, output, fat=False, outer=False):
    output.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        print(sha256(firmware.read_bytes()).hexdigest(), firmware, flush=True)
        subprocess.run(["qemu-system-aarch64", "--version"], check=True)
        endpoint = work / "qmp"
        command = [
            "qemu-system-aarch64", "-M", "virt,acpi=off", "-cpu", "cortex-a57", "-m", "1024M",
            "-bios", firmware, *boot_args(stage, work, fat),
            "-device", "ramfb", "-display", "none", "-monitor", "none", "-serial", "stdio",
            "-nic", "none", "-no-reboot", "-qmp", f"unix:{endpoint},server=on,wait=off",
        ]
        if outer:
            # Recreate the stale 80 MiB /chosen range seen on Umi. Place
            # the matching bytes in RAM as well as on the boot disk.
            dtb = output / "outer.dtb"
            subprocess.run([*command[:7], "-machine", f"dumpdtb={dtb}",
                            "-display", "none", "-nic", "none"], check=True)
            for key, value in (("start", "0x50000000"), ("end", "0x55000000")):
                subprocess.run(["fdtput", "-t", "x", dtb, "/chosen",
                                "linux,initrd-" + key, "0", value], check=True)
            disk = str(stage).replace(",", ",,")
            command.extend(["-dtb", dtb, "-device",
                            f"loader,file={disk},addr=0x50000000,force-raw=on"])
        with (output / "firmware.log").open("xb") as log, subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT
        ) as vm:
            try:
                start = time.monotonic()
                while not endpoint.exists():
                    if vm.poll() is not None or time.monotonic() - start > 15:
                        raise RuntimeError("QEMU QMP startup failed")
                    time.sleep(0.1)
                with socket.socket(socket.AF_UNIX) as client:
                    client.settimeout(10)
                    client.connect(str(endpoint))
                    previous = None
                    try:
                        with client.makefile("rw") as stream:
                            stream.readline()
                            qmp(stream, "qmp_capabilities")
                            for index in range(90):
                                if vm.poll() is not None:
                                    break
                                frame = work / "frame.ppm"
                                qmp(stream, "screendump", filename=str(frame))
                                pixels = frame.read_bytes()
                                if pixels != previous:
                                    (output / f"frame-{index:02}.ppm").write_bytes(pixels)
                                    previous = pixels
                                time.sleep(1)
                    except (ConnectionError, EOFError):
                        # Guest reboot can close QMP during a command or stream cleanup.
                        if previous is None or vm.wait(timeout=2) != 0:
                            raise
                if vm.wait(timeout=5) != 0 or previous is None:
                    raise RuntimeError("QEMU failed or produced no frames")
            finally:
                if vm.poll() is None:
                    vm.kill()
                    vm.wait()
    with (output / "SHA256SUMS").open("x") as sums:
        for path in sorted(output.iterdir()):
            if path.name != "SHA256SUMS":
                print(sha256(path.read_bytes()).hexdigest(), path.name, sep="  ", file=sums)
    print("Capture finished. Check the EFI messages and PID 1 in the frames.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path, help="stage.fat or a verified --virt FAT with --fat")
    parser.add_argument("--fat", action="store_true", help="boot a read-only FAT via BOOTAA64.EFI")
    parser.add_argument("firmware", type=Path, help="QEMU virt AArch64 QEMU_EFI.fd")
    parser.add_argument("output", type=Path, help="new evidence directory")
    parser.add_argument("--outer", action="store_true", help="also expose the FAT as an ABL-style initrd")
    args = parser.parse_args()
    if args.outer and (not args.fat or args.stage.stat().st_size != 80 * 1024**2):
        parser.error("--outer requires an 80 MiB --fat image")
    capture(args.stage.resolve(strict=True), args.firmware.resolve(strict=True),
            args.output.resolve(), args.fat, args.outer)
