# SPDX-License-Identifier: GPL-2.0-only
"""Install the locally built, source-pinned Qualcomm VA-API driver."""
import json
import shutil
from pathlib import Path

from base_image import digest
from native_rootfs_paths import inside

VERSION = "1.2.0"
SOURCE_SHA256 = "4d41db75958ef89bec9ecad6e75f6934d36936d78d813879d0d273e0e4c5c8ce"
PATCH_SHA256 = "a29faa971942d712ffbb0e8310bee6c83c89d130cc9213c386559587673a404a"
SOURCE = "https://codeload.github.com/radxa-pkg/qcom-va-driver/tar.gz/38b59e5ed90dc64520ac550f05f6230e48d9f441"
LICENSE_SHA256 = "340020170f52ef5be2fcc0adad6a68839ba769ef044a3f6ecfdcdc4210db52c1"
DRIVER = "usr/lib/aarch64-linux-gnu/dri/qcom_drv_video.so"
LICENSE = "usr/share/doc/umi-qcom-va-driver/LICENSE"
ALIASES = ("usr/lib/aarch64-linux-gnu/dri/msm_drv_video.so",
           "usr/lib/aarch64-linux-gnu/dri/v4l2_drv_video.so")


def iris_enabled(kernel):
    return any(line in {"CONFIG_VIDEO_QCOM_IRIS=y", "CONFIG_VIDEO_QCOM_IRIS=m"}
               for line in (kernel / ".config").read_text().splitlines())


def validate_build(build):
    if (build / "build.json").is_symlink():
        raise ValueError("Unexpected qcom-va-driver manifest symlink")
    manifest = json.loads((build / "build.json").read_text())
    if (manifest.get("version") != VERSION or manifest.get("source_sha256") != SOURCE_SHA256
            or manifest.get("patch_sha256") != PATCH_SHA256
            or manifest.get("gpu_copy") is not True or manifest.get("vulkan_vpp") is not True
            or manifest.get("cdsp_vpp") is not False or not manifest.get("compiler")
            or not manifest.get("meson") or not manifest.get("dependencies") or not manifest.get("abi")):
        raise ValueError("Unexpected qcom-va-driver build configuration")
    files = manifest.get("files", {})
    if set(files) != {"qcom_drv_video.so", "LICENSE"} or files["LICENSE"] != LICENSE_SHA256:
        raise ValueError("Unexpected qcom-va-driver build files")
    driver = (build / "qcom_drv_video.so").read_bytes()
    if driver[:6] != b"\x7fELF\x02\x01" or driver[18:20] != b"\xb7\x00":
        raise ValueError("qcom-va-driver must be a little-endian ARM64 ELF")
    for name in files:
        source = build / name
        if source.is_symlink() or digest(source, "sha256") != files[name]:
            raise ValueError(f"qcom-va-driver build digest mismatch: {name}")
    return manifest


def install_qcom_va(root, build):
    manifest = validate_build(build)
    files = manifest["files"]
    for name, destination in (("qcom_drv_video.so", DRIVER), ("LICENSE", LICENSE)):
        source = build / name
        target = inside(root, Path(destination).parent) / Path(destination).name
        if target.exists() or target.is_symlink():
            raise ValueError(f"Refusing to replace existing VA-API file: {destination}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        target.chmod(0o644)
    for alias in ALIASES:
        target = inside(root, Path(alias).parent) / Path(alias).name
        if target.exists() or target.is_symlink():
            raise ValueError(f"Refusing to replace existing VA-API alias: {alias}")
        target.symlink_to("qcom_drv_video.so")
    return {"version": VERSION, "source": SOURCE, "source_sha256": SOURCE_SHA256,
            "patch_sha256": PATCH_SHA256,
            "gpu_copy": True, "vulkan_vpp": True, "cdsp_vpp": False,
            "compiler": manifest["compiler"], "meson": manifest["meson"],
            "dependencies": manifest["dependencies"], "abi": manifest["abi"],
            "files": {DRIVER: files["qcom_drv_video.so"], LICENSE: LICENSE_SHA256}}


def verify_qcom_va(guest, policy, required):
    if not required:
        if policy is not None:
            raise ValueError("Unexpected qcom-va-driver policy without Iris")
        return
    if (not isinstance(policy, dict) or policy.get("version") != VERSION
            or policy.get("source_sha256") != SOURCE_SHA256
            or policy.get("patch_sha256") != PATCH_SHA256
            or policy.get("gpu_copy") is not True or policy.get("vulkan_vpp") is not True
            or policy.get("cdsp_vpp") is not False or not policy.get("compiler")
            or not policy.get("meson") or not policy.get("dependencies") or not policy.get("abi")):
        raise ValueError("Missing or invalid qcom-va-driver policy")
    files = policy.get("files", {})
    if set(files) != {DRIVER, LICENSE} or files[LICENSE] != LICENSE_SHA256:
        raise ValueError("Invalid qcom-va-driver file policy")
    for name, sha in files.items():
        if guest.is_symlink("/" + name) or guest.checksum("sha256", "/" + name) != sha:
            raise ValueError(f"On-image qcom-va-driver digest mismatch: {name}")
    for alias in ALIASES:
        if not guest.is_symlink("/" + alias) or guest.readlink("/" + alias) != "qcom_drv_video.so":
            raise ValueError(f"On-image qcom-va-driver alias mismatch: {alias}")
