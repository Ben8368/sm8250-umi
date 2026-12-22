# SPDX-License-Identifier: GPL-2.0-only
"""Read-only verification of the required independent FFmpeg image tools."""
import hashlib
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools/source"))
from archive_lock import read_lock

TOOL_DIR = "/usr/local/libexec/umi-ffmpeg"
MANIFEST = "/etc/umi-build/ffmpeg-build.json"
FILES = {"ffmpeg": 0o755, "ffprobe": 0o755, "COPYING.LGPLv2.1": 0o644}
PATCH = REPO / "devices/xiaomi/umi/userspace/ffmpeg/0001-v4l2-m2m-join-venus-h264-headers.patch"
LEGACY_FILES = (
    "/usr/local/lib/umi-media-venus/mediasrv-venus.so",
    "/etc/systemd/system/mediasrv.service.d/90-umi-venus-h264.conf",
)


def verify_ffmpeg(guest):
    if any(guest.is_symlink(path) or guest.exists(path) for path in LEGACY_FILES):
        raise ValueError("Incompatible legacy media preload exists in the image")
    copy = f"{TOOL_DIR}/ffmpeg-build.json"
    if guest.is_symlink(TOOL_DIR) or guest.is_symlink(MANIFEST) or guest.is_symlink(copy):
        raise ValueError("Unexpected FFmpeg tool directory or manifest symlink")
    if not guest.exists(MANIFEST):
        raise ValueError("Missing FFmpeg tool manifest")
    manifest_text = guest.cat(MANIFEST)
    if guest.cat(copy) != manifest_text or set(guest.ls(TOOL_DIR)) != FILES.keys() | {"ffmpeg-build.json"}:
        raise ValueError("FFmpeg tool inventory or manifest copies disagree")
    manifest = json.loads(manifest_text)
    lock = read_lock("ffmpeg")
    expected = {"version": lock["version"], "ffmpeg_revision": lock["revision"],
                "source_archive_sha256": lock["sha256"],
                "venus_patch_sha256": hashlib.sha256(PATCH.read_bytes()).hexdigest(),
                "vaapi": True, "linkage": "target-libva"}
    if (any(manifest.get(key) != value for key, value in expected.items()) or
            manifest.get("vaapi") is not True or
            set(manifest.get("files", {})) != FILES.keys()):
        raise ValueError("FFmpeg tool manifest does not match the reviewed inputs")
    for name, mode in FILES.items():
        path = f"{TOOL_DIR}/{name}"
        if (guest.is_symlink(path) or not guest.is_file(path) or
                guest.statns(path)["st_mode"] & 0o7777 != mode or
                guest.checksum("sha256", path) != manifest["files"][name]):
            raise ValueError(f"FFmpeg tool bytes or mode mismatch: {name}")
    print(f"Verified standalone FFmpeg {lock['version']} tools and Venus patch provenance")
