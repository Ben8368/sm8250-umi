# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic files exercise the read-only image gate without building FFmpeg."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import native_rootfs_ffmpeg as media


class FakeGuest:
    def __init__(self, files):
        self.files = files
        self.symlinks = set()

    def exists(self, path):
        return self.is_file(path) or any(name.startswith(path + "/") for name in self.files)

    def is_file(self, path):
        return path in self.files

    def is_symlink(self, path):
        return path in self.symlinks

    def cat(self, path):
        return self.files[path][0].decode()

    def ls(self, path):
        return [Path(name).name for name in self.files if name.startswith(path + "/")]

    def statns(self, path):
        return {"st_mode": self.files[path][1]}

    def checksum(self, algorithm, path):
        return hashlib.new(algorithm, self.files[path][0]).hexdigest()


def fixture():
    lock = media.read_lock("ffmpeg")
    files = {name: name.encode() for name in media.FILES}
    manifest = json.dumps({
        "version": lock["version"], "ffmpeg_revision": lock["revision"],
        "source_archive_sha256": lock["sha256"],
        "venus_patch_sha256": hashlib.sha256(media.PATCH.read_bytes()).hexdigest(),
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
    }).encode()
    return FakeGuest({
        **{f"{media.TOOL_DIR}/{name}": (data, media.FILES[name]) for name, data in files.items()},
        media.MANIFEST: (manifest, 0o644),
        f"{media.TOOL_DIR}/ffmpeg-venus.json": (manifest, 0o644),
    })


class VerifyFfmpegTests(unittest.TestCase):
    def test_optional_and_required(self):
        media.verify_ffmpeg(FakeGuest({}))
        with self.assertRaisesRegex(ValueError, "Missing FFmpeg tool manifest"):
            media.verify_ffmpeg(FakeGuest({}), required=True)
        media.verify_ffmpeg(fixture(), required=True)

    def test_rejects_legacy_preload(self):
        guest = fixture()
        guest.symlinks.add(media.LEGACY_FILES[1])
        with self.assertRaisesRegex(ValueError, "Incompatible legacy media preload"):
            media.verify_ffmpeg(guest)

    def test_rejects_byte_and_mode_mismatches(self):
        path = f"{media.TOOL_DIR}/ffmpeg"
        for data, mode in ((b"tampered", 0o755), (b"ffmpeg", 0o644)):
            with self.subTest(data=data, mode=mode):
                guest = fixture()
                guest.files[path] = (data, mode)
                with self.assertRaisesRegex(ValueError, "tool bytes or mode mismatch"):
                    media.verify_ffmpeg(guest)

    def test_rejects_wrong_patch_even_when_manifest_copies_match(self):
        guest = fixture()
        manifest = json.loads(guest.cat(media.MANIFEST))
        manifest["venus_patch_sha256"] = "a" * 64
        for path in (media.MANIFEST, f"{media.TOOL_DIR}/ffmpeg-venus.json"):
            guest.files[path] = (json.dumps(manifest).encode(), 0o644)
        with self.assertRaisesRegex(ValueError, "does not match the reviewed inputs"):
            media.verify_ffmpeg(guest)
