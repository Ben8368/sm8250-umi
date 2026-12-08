# SPDX-License-Identifier: GPL-2.0-only
"""Recognize common unwanted artifacts and credential literals (not a secret scanner)."""
import hashlib
from html import unescape
import json
from pathlib import Path
import re
from urllib.parse import unquote


FORBIDDEN_ARTIFACTS = {
    ".apk", ".bin", ".cpio", ".dtb", ".dtbo", ".efi", ".elf", ".ext4", ".fd", ".fv", ".gz",
    ".img", ".iso", ".itb", ".ko", ".lz4", ".mbn", ".qcow2", ".rom", ".squashfs", ".tar",
    ".tgz", ".vhd", ".wic", ".xz", ".zip", ".zst", ".7z",
}
BINARY_MAGIC = (b"\x7fELF", b"ANDROID!", b"AVB0", b"\xd0\x0d\xfe\xed", b"\x3a\xff\x26\xed", b"PK\x03\x04")
BINARY_CONTROL = re.compile(rb"[\x00-\x08\x0b\x0e-\x1f]")
# Shared baseline used by both the ABL tests and EDK2. Reuse the existing digest lock.
DTB_BASELINE = "devices/xiaomi/umi/boot/abl/baseline/armbian-baseline-umi-csot.dtb"
DTB_LOCK = "boot/loaders/edk2/source-lock.json"
URL = re.compile(r"https?://[^\s<>`\"'()\\]+", re.I)
QUERY_CREDENTIAL = re.compile(r"(?:^|&)(?:X-Amz-Signature|X-Goog-Signature|Signature|access_token|sig)=([^&#]*)", re.I)
SHELL_IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]*"
PLACEHOLDER = re.compile(rf"(?:REDACTED|<REDACTED>|\[REDACTED\]|\${SHELL_IDENTIFIER}|\$\{{{SHELL_IDENTIFIER}\}})")
CREDENTIAL = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|"
                        r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,})\b")


def signed_url(text):
    for match in URL.finditer(unescape(text)):
        _, sep, query = match[0].partition("?")
        if not sep:
            continue
        for value in QUERY_CREDENTIAL.findall(query.partition("#")[0]):
            # Empty values and literal references to shell variables are not credentials.
            if value and not PLACEHOLDER.fullmatch(unquote(value)):
                return True
    return False


def locked_dtb_matches(root, path):
    try:
        digest = json.loads((root / DTB_LOCK).read_text(encoding="utf-8"))["device_dtb_sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == digest


def check_sensitive_content(root, files, errors):
    # Scan UTF-8 source regardless of extension or document scope. No source subtree
    # is exempt: the existing text snapshots and generated-at-runtime fixtures pass as is.
    for name in files:
        path = root / name
        if name == DTB_BASELINE:
            if not locked_dtb_matches(root, path):
                errors.append(f"{name}: binary baseline does not match its source lock")
            continue
        if path.suffix.lower() in FORBIDDEN_ARTIFACTS:
            errors.append(f"{name}: binary/firmware artifacts must not be tracked")
            continue
        data = path.read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = None
        if text is None or data.startswith(BINARY_MAGIC) or BINARY_CONTROL.search(data):
            errors.append(f"{name}: binary/firmware artifacts must not be tracked")
        elif signed_url(text):
            errors.append(f"{name}: signed or credential-bearing URL query")
        elif CREDENTIAL.search(text):
            errors.append(f"{name}: credential literal")
