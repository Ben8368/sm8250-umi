# SPDX-License-Identifier: GPL-2.0-only
"""Reuse only a matching, verified ARM64 qcom-va-driver build."""
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from native_cache import cached_tree, check_input, clone_tree, file_hashes, tool_versions
from native_rootfs_qcom_va import PATCH_SHA256, SOURCE, SOURCE_SHA256, validate_build


DRIVER = Path(__file__).resolve().parents[3] / "devices/xiaomi/umi/userspace/qcom-va"
PATCH = "0001-allow-display-order-with-older-iris.patch"
LIBRARIES = ("libva", "libdrm", "egl", "glesv2", "gbm", "vulkan")


def build_environment():
    # Keep Meson and pkg-config on the same target libraries. Avoid inherited
    # flags, native-file overrides and host pkg-config paths in cross builds.
    return {"PATH": os.environ["PATH"], "LC_ALL": "C",
            "PKG_CONFIG_LIBDIR": "/usr/lib/aarch64-linux-gnu/pkgconfig:/usr/share/pkgconfig"}


def build_inputs(archive):
    check_input(DRIVER / PATCH, PATCH_SHA256)
    if archive is not None:
        check_input(archive, SOURCE_SHA256)
    elif os.environ.get("FNOS_OFFLINE") == "1":
        raise ValueError("Offline Iris builds require UMI_QCOM_VA_SOURCE")
    prefix = "aarch64-linux-gnu-" if platform.machine() == "x86_64" else ""
    tools = ["meson", "ninja", "pkg-config", "patch", "glslangValidator", "readelf",
             *(prefix + tool for tool in ("gcc", "g++", "ar", "ld", "strip"))]
    versions = tool_versions(tools)
    env = build_environment()
    libraries = {}
    for name in LIBRARIES:
        libraries[name] = subprocess.check_output(
            ["pkg-config", "--modversion", name], text=True, env=env).strip()
    packages = subprocess.check_output(
        ["dpkg-query", "-W", "-f=${binary:Package}=${Version}\n"], text=True)
    dev_packages = sorted(line for line in packages.splitlines()
                          if "-dev:arm64=" in line or "-arm64-cross=" in line
                          or line.startswith(("linux-libc-dev=", "libglvnd-dev=", "x11proto-dev=")))
    return {"source": SOURCE_SHA256, "scripts": file_hashes(DRIVER, ["build.sh", PATCH]),
            "wrapper": file_hashes(Path(__file__).parent, ["native_qcom_va_cache.py",
                                                           "native_rootfs_qcom_va.py"]),
            "tools": versions, "libraries": libraries, "packages": dev_packages}


def build_driver(target):
    source = os.environ.get("UMI_QCOM_VA_SOURCE")
    archive = Path(source).resolve(strict=True) if source else None
    inputs = build_inputs(archive)

    def populate(directory):
        with tempfile.TemporaryDirectory() as scratch:
            path = archive
            if path is None:
                path = Path(scratch) / "source.tar.gz"
                subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                                "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
                                "--max-time", "120", "--output", path, SOURCE], check=True)
            log = directory / "build.log"
            with log.open("wb") as stream:
                try:
                    subprocess.run(["bash", DRIVER / "build.sh", path, directory / "build"],
                                   env={**build_environment(), "HOME": scratch}, stdout=stream, check=True)
                except subprocess.CalledProcessError:
                    print(log.read_text(errors="replace"), file=sys.stderr)
                    raise
            manifest = validate_build(directory / "build")
            if any(manifest["dependencies"].get(name) != version
                   for name, version in inputs["libraries"].items()):
                raise ValueError("Meson resolved unexpected ARM64 dependency versions")

    with cached_tree("qcom-va", inputs, populate) as entry:
        validate_build(entry / "build")
        clone_tree(entry / "build", target)
        print((entry / "build.log").read_text(errors="replace"), end="")


if __name__ == "__main__":
    try:
        build_driver(Path(sys.argv[1]))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"qcom-va-driver: {error}")
