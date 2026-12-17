# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "source"))
import stage_fnos_userland as staging


def record(name, sector, size, flags=0):
    length = 33 + len(name) + (len(name) % 2 == 0)
    data = bytearray(length)
    data[0] = length
    data[2:6] = sector.to_bytes(4, "little")
    data[10:14] = size.to_bytes(4, "little")
    data[25] = flags
    data[32] = len(name)
    data[33:33 + len(name)] = name
    return data


def fixture(payload):
    sector = staging.SECTOR
    image = bytearray(22 * sector)
    descriptor = 16 * sector
    image[descriptor:descriptor + 7] = b"\x01CD001\x01"
    image[descriptor + 128:descriptor + 130] = sector.to_bytes(2, "little")
    root = record(b"\x00", 20, sector, 2)
    image[descriptor + 156:descriptor + 156 + len(root)] = root
    entry = root + record(b"TRIMFS.TGZ;1", 21, len(payload))
    image[20 * sector:20 * sector + len(entry)] = entry
    image[21 * sector:21 * sector + len(payload)] = payload
    return bytes(image)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class StageUserlandTests(unittest.TestCase):
    def test_discover_current_uefi_iso_from_page(self):
        entry = {"name": "UEFI ARM ISO", "url": "https://iso.liveupdate.fnnas.com/arm/iso/new.iso",
                 "hash": "a" * 32}
        chunk = '25:' + json.dumps({"downloadLinks": [entry]})
        page = "self.__next_f.push([1," + json.dumps(chunk) + "])"
        result = staging.discover_latest(page)
        self.assertEqual(result["artifact"], "new.iso")
        self.assertEqual(result["official_md5"], "a" * 32)
        with self.assertRaises(ValueError):
            staging.discover_latest("no download list")

    def test_new_version_is_staged_without_changing_project_lock(self):
        image = fixture(b"new archive")
        metadata = {"direct_url": "https://iso.liveupdate.fnnas.com/arm/iso/new.iso",
                    "artifact": "new.iso", "official_md5": hashlib.md5(image).hexdigest()}
        lock = staging.read_lock()
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(staging, "open_download", return_value=io.BytesIO(image)):
                archive = staging.stage_latest(metadata, Path(directory), lock)
            self.assertEqual(archive.read_bytes(), b"new archive")
            record = json.loads((archive.parent / "source.json").read_text())
            self.assertFalse(record["matches_project_lock"])
            self.assertEqual(record["iso_sha256"], digest(image))

    def test_offline_extract_and_reuse(self):
        payload = b"test archive"
        image = fixture(payload)
        lock = {"bytes": len(image), "sha256": digest(image), "trimfs_archive": "trimfs.tgz",
                "trimfs_bytes": len(payload), "trimfs_sha256": digest(payload)}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            iso = root / "test.iso"
            iso.write_bytes(image)
            archive = staging.stage(lock, root / "cache", iso)
            self.assertEqual(archive.read_bytes(), payload)
            self.assertTrue((root / "cache" / "source.json").exists())
            self.assertEqual(staging.stage(lock, root / "cache", iso), archive)
            archive.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                staging.stage(lock, root / "cache", iso)

    def test_explicit_iso_writes_provenance_and_stays_offline(self):
        payload = b"offline archive"
        image = fixture(payload)
        lock = {"artifact": "test.iso", "direct_url": "https://example.invalid/test.iso",
                "official_md5": hashlib.md5(image).hexdigest(), "bytes": len(image),
                "sha256": digest(image), "trimfs_archive": "trimfs.tgz",
                "trimfs_bytes": len(payload), "trimfs_sha256": digest(payload)}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            iso = root / "test.iso"
            iso.write_bytes(image)
            with patch.object(staging, "open_download", side_effect=AssertionError("offline mode")):
                archive = staging.stage(lock, root / "cache", iso)
            record = json.loads((root / "cache" / "source.json").read_text())
            self.assertEqual(record["iso_sha256"], digest(image))
            self.assertEqual(archive.read_bytes(), payload)

    def test_latest_candidate_generation_is_immutable(self):
        image = fixture(b"generation archive")
        metadata = {"direct_url": "https://iso.liveupdate.fnnas.com/arm/iso/new.iso",
                    "artifact": "new.iso", "official_md5": hashlib.md5(image).hexdigest()}
        lock = staging.read_lock()
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(staging, "open_download", return_value=io.BytesIO(image)):
                archive = staging.stage_latest(metadata, Path(directory), lock)
            generation = archive.parent
            self.assertRegex(generation.name, r"^[0-9a-f]{64}$")
            self.assertTrue((generation / "source.json").is_file())
            self.assertEqual(json.loads((generation / "source.json").read_text())["iso_sha256"],
                             digest(image))

    def test_download_rejects_wrong_digest_without_publishing(self):
        lock = {"artifact": "test.iso", "direct_url": "https://example.invalid",
                "bytes": 3, "sha256": digest(b"abc")}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(staging, "open_download", return_value=io.BytesIO(b"bad")):
                with self.assertRaises(ValueError):
                    staging.stage(lock, root)
            self.assertEqual(list(root.iterdir()), [])

    def test_signing_accepts_only_the_requested_official_path(self):
        url = "https://iso.liveupdate.fnnas.com/test.iso"
        response = io.BytesIO(b'{"url":"https://iso.liveupdate.fnnas.com/test.iso?temporary=1"}')
        with patch.object(staging.urllib.request, "urlopen", return_value=response) as request:
            self.assertEqual(staging.signed_download_url(url), url + "?temporary=1")
            sent = request.call_args.args[0]
            self.assertEqual(sent.get_method(), "POST")
            self.assertTrue(sent.get_header("Authx").startswith("nonce="))
        response = io.BytesIO(b'{"url":"https://example.invalid/test.iso"}')
        with patch.object(staging.urllib.request, "urlopen", return_value=response):
            with self.assertRaises(ValueError):
                staging.signed_download_url(url)

    def test_invalid_extent_and_lock(self):
        with self.assertRaises(ValueError):
            staging.root_extent(io.BytesIO(b"invalid"), "trimfs.tgz", 7)
        self.assertEqual(staging.read_lock()["trimfs_archive"], "trimfs.tgz")


if __name__ == "__main__":
    unittest.main()
