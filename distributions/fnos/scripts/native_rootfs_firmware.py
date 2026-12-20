# SPDX-License-Identifier: GPL-2.0-only
"""Validate and stage Umi firmware and optional audio/modem components."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import tarfile

from base_image import digest
from native_rootfs_paths import inside, replace_file


QCA6390_FIRMWARE = {"qca/htbtfw20.tlv", "qca/htnv20.bin"}
UMI_ADSP_PREFIX = "qcom/sm8250/xiaomi/umi/adsp"
UMI_ADSP = UMI_ADSP_PREFIX + ".mdt"
AUDIO_UCM_FILES = {
    "card.conf": "usr/share/alsa/ucm2/conf.d/sm8250/Xiaomi Mi 10.conf",
    "HiFi.conf": "usr/share/alsa/ucm2/Xiaomi/umi/HiFi.conf",
}
VENUS_FIRMWARE = "qcom/sm8250/xiaomi/elish/venus.mbn"
ZAP_RUNTIME = "qcom/sm8250/a650_zap.mbn"
ZAP_UMI = "qcom/sm8250/xiaomi/umi/a650_zap.mbn"
# This generic image reached PAS init and returned -EINVAL on Umi.
ZAP_PAS_REJECTED = "0624d84e0ecc5e08dce55e33c4e0e34a4c1221bb8b9b2716c699a2cb79fe99de"
REQUIRED_FIRMWARE = QCA6390_FIRMWARE | {
    ZAP_RUNTIME, "qcom/a650_gmu.bin", "qcom/a650_sqe.fw", VENUS_FIRMWARE,
}


def check_umi_zap(archive, member):
    """Check the monolithic ELF layout only. PAS still authenticates on-device."""
    if not 52 <= member.size <= 1024 * 1024:
        raise ValueError("Invalid Umi ZAP length")
    with archive.extractfile(member) as stream:
        blob = stream.read()
    offset, = struct.unpack_from("<I", blob, 28)
    stride, count = struct.unpack_from("<HH", blob, 42)
    end = offset + count * stride
    if (blob[:6] != b"\x7fELF\x01\x01" or offset < 52 or stride != 32
            or count < 3 or end > len(blob)):
        raise ValueError("Invalid Umi ZAP ELF32 table")
    headers = list(struct.iter_unpack("<8I", blob[offset:end]))
    if headers[0][0] == 1 or headers[0][4] < end:
        raise ValueError("Invalid Umi ZAP metadata")
    hashed = loaded = False
    for kind, start, _, _, size, memory, flags, _ in headers:
        if size and start + size > len(blob):
            raise ValueError("Umi ZAP must include all segments in one MBN")
        if flags & (7 << 24) == 2 << 24:
            hashed |= size > 0
        elif kind == 1 and size:
            if memory < size:
                raise ValueError("Invalid Umi ZAP load size")
            loaded = True
    if not hashed or not loaded:
        raise ValueError("Incomplete Umi ZAP segments")


def check_audio_firmware(archive, entries):
    header = entries.get(UMI_ADSP)
    if header is None or not 52 <= header.size <= 1024 * 1024:
        raise ValueError(f"Audio profile requires stock Umi firmware at {UMI_ADSP}")
    with archive.extractfile(header) as stream:
        image = stream.read()
    if image[:6] != b"\x7fELF\x01\x01":
        raise ValueError("Invalid Umi ADSP ELF32 metadata")
    table, = struct.unpack_from("<I", image, 28)
    entry_size, count = struct.unpack_from("<HH", image, 42)
    if table < 52 or entry_size != 32 or not 1 < count <= 100 or table + count * entry_size > len(image):
        raise ValueError("Invalid Umi ADSP segment table")
    segments = list(struct.iter_unpack("<8I", image[table:table + count * entry_size]))
    split = any(length and offset + length > len(image) for _, offset, _, _, length, _, _, _ in segments)
    loadable = 0
    for index, (kind, _, _, _, size, memory, flags, _) in enumerate(segments):
        if kind != 1 or (flags & (7 << 24)) == (2 << 24) or not size:
            continue
        loadable += 1
        if size > memory:
            raise ValueError(f"Invalid Umi ADSP segment size at index {index}")
        if split:
            path = f"{UMI_ADSP_PREFIX}.b{index:02}"
            if path not in entries or entries[path].size != size:
                raise ValueError(f"Missing or truncated Umi ADSP firmware segment {path}")
    if not loadable:
        raise ValueError("Umi ADSP metadata has no loadable firmware")


def install_audio_ucm(root):
    source = Path(__file__).resolve().parents[3] / "devices/xiaomi/umi/userspace/audio"
    for filename, target in AUDIO_UCM_FILES.items():
        path = inside(root, target)
        path.parent.mkdir(parents=True, exist_ok=True)
        replace_file(path, (source / filename).read_text())


UMI_MODEM_FW = "qcom/sdx55m"
UMI_MODEM_IMAGES = frozenset(f"{UMI_MODEM_FW}/{name}" for name in (
    "apps.mbn", "qdsp6sw.mbn", "sbl1.mbn", "aop.mbn", "tz.mbn", "acdb.mbn",
    "hyp.mbn", "mdmddr.mbn", "multi_image_qti.mbn", "multi_image.mbn",
    "xbl_cfg.elf", "apdp.mbn", "devcfg.mbn", "sec.elf",
))
UMI_MODEM_TFTP = f"{UMI_MODEM_FW}/tftp/modem_pr/"
UMI_MODEM_UNITS = ("umi-modem.service", "umi-modem-tftp.service", "umi-modem-data.service")
UMI_MODEM_LIBEXEC = "usr/libexec/umi-modem"
UMI_MODEM_EXES = ("mi10-mdm", "mi10-qmi", "tqftpserv", "umi-modem-start", "umi-modem-data", "umi-modem-data-up")
UMI_MODEM_LICENSES = {
    "qrtr/LICENSE": "usr/share/doc/umi-modem/qrtr-LICENSE",
    "tqftpserv/LICENSE": "usr/share/doc/umi-modem/tqftpserv-LICENSE",
}


def check_modem_firmware(names):
    missing = UMI_MODEM_IMAGES - names
    if missing or not all(any(name.startswith(UMI_MODEM_TFTP + subdir + "/") for name in names)
                          for subdir in ("so", "mcfg")):
        raise ValueError(f"Incomplete stock Umi SDX55M firmware or carrier configs: {sorted(missing)}")


def install_modem(root, binaries):
    source = Path(__file__).resolve().parents[3] / "devices/xiaomi/umi/userspace/modem"
    files = {}
    for filename in UMI_MODEM_EXES:
        files[f"{UMI_MODEM_LIBEXEC}/{filename}"] = (binaries if filename in UMI_MODEM_EXES[:3] else source, filename, 0o755)
    for filename in UMI_MODEM_UNITS:
        files[f"usr/lib/systemd/system/{filename}"] = (source, filename, 0o644)
    for name, dest in UMI_MODEM_LICENSES.items():
        files[dest] = (source, name, 0o644)
    hashes = {}
    for name, (directory, filename, mode) in sorted(files.items()):
        dest = inside(root, name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() or dest.is_symlink():
            raise ValueError(f"Unexpected existing Umi modem file: {name}")
        with dest.open("xb") as stream:
            stream.write((directory / filename).read_bytes())
        dest.chmod(mode)
        hashes[name] = digest(dest, "sha256")
    replace_file(inside(root, "etc/umi-build/modem.json"), json.dumps(hashes, indent=2) + "\n")


def install_firmware(root, filename, expected, audio=False, modem=False):
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or digest(filename, "sha256") != expected:
        raise ValueError("Firmware archive does not match the supplied SHA-256")
    with tarfile.open(filename, "r:*") as archive:
        entries = {}
        for member in archive.getmembers():
            path = Path(member.name)
            if member.isdir() and path.parts == ("qca",):
                continue
            if (path.is_absolute() or ".." in path.parts or not path.parts
                    or (path.parts[0] not in {"qcom", "ath11k"}
                        and path.as_posix() not in QCA6390_FIRMWARE)):
                raise ValueError(f"Unexpected firmware path: {member.name}")
            if member.isdir():
                continue
            if not member.isfile() or member.size == 0 or path.as_posix() in entries:
                raise ValueError(f"Firmware inputs must be unique, nonempty regular files: {member.name}")
            entries[path.as_posix()] = member
        # The flattened DTB and early initramfs both use the common name.
        # Prefer the board-specific input from the same verified archive.
        zap_source = ZAP_RUNTIME
        if ZAP_UMI in entries:
            check_umi_zap(archive, entries[ZAP_UMI])
            zap_source = ZAP_UMI
            entries[ZAP_RUNTIME] = entries[ZAP_UMI]
        if not REQUIRED_FIRMWARE <= entries.keys():
            raise ValueError(f"Firmware bundle missing {sorted(REQUIRED_FIRMWARE - entries.keys())}")
        # A successful copy cannot make a PAS-rejected image usable. Reject it
        # before writing any staged firmware, including when supplied as Umi.
        zap = entries[ZAP_RUNTIME]
        with archive.extractfile(zap) as payload:
            if hashlib.sha256(payload.read()).hexdigest() == ZAP_PAS_REJECTED:
                raise ValueError(f"{zap_source} is a known PAS-rejected Umi ZAP image; "
                                 f"supply a verified {ZAP_UMI}")
        if audio:
            check_audio_firmware(archive, entries)
        if modem:
            check_modem_firmware(entries.keys())
        manifest = {}
        firmware = inside(root, "usr/lib/firmware")
        for name, member in sorted(entries.items()):
            target = firmware / name
            if not target.parent.resolve().is_relative_to(firmware.resolve()):
                raise ValueError(f"Firmware path escapes staging: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_symlink() or target.exists():
                target.unlink()
            with archive.extractfile(member) as payload, target.open("xb") as stream:
                shutil.copyfileobj(payload, stream)
            target.chmod(0o644)
            manifest[name] = digest(target, "sha256")
    stash = inside(root, "etc/umi-build")
    stash.mkdir(exist_ok=True)
    record = {"archive_sha256": expected, "zap_source": zap_source, "files": manifest}
    replace_file(stash / "firmware.json", json.dumps(record, indent=2) + "\n")
