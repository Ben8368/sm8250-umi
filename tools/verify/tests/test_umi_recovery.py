# SPDX-License-Identifier: GPL-2.0-only
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from test_fnos_userland import fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "distributions/fnos/recovery"))
import prepare
from recovery_layout import plan_layout, SYSTEM_BYTES, SYSTEM_START


def layout():
    return {"partitiontable": {
        "label": "gpt", "unit": "sectors", "sectorsize": 4096,
        "firstlba": 6, "lastlba": SYSTEM_START + SYSTEM_BYTES // 4096 + 100,
        "partitions": [
            {"node": "/dev/test1", "name": "vendor", "start": 6, "size": 100,
             "type": "00000000-0000-0000-0000-000000000001",
             "uuid": "00000000-0000-0000-0000-000000000011"},
            {"node": "/dev/test2", "name": "userdata", "start": SYSTEM_START,
             "size": SYSTEM_BYTES // 4096, "type": "00000000-0000-0000-0000-000000000001",
             "uuid": "00000000-0000-0000-0000-000000000012"},
        ]}}


def digest(data):
    return hashlib.sha256(data).hexdigest()


class RecoveryTests(unittest.TestCase):
    def test_layout_is_only_a_plan(self):
        original = layout()
        snapshot = deepcopy(original)
        result = plan_layout(original)
        self.assertEqual(original, snapshot)
        self.assertEqual(result["system"]["bytes"], SYSTEM_BYTES)
        self.assertTrue(result["requires_device_validation"])
        self.assertEqual(result["protected_partitions"], 1)

    def test_reject_unsafe_layouts(self):
        mutations = [
            lambda t: t.update(sectorsize=512),
            lambda t: t.update(label="dos"),
            lambda t: t["partitions"][0].update(size=SYSTEM_START),
            lambda t: t["partitions"][1].update(start=SYSTEM_START + 1),
            lambda t: t["partitions"][1].update(size=True),
            lambda t: t["partitions"][0].update(name="userdata"),
            lambda t: t["partitions"][0].update(uuid=t["partitions"][1]["uuid"]),
            lambda t: t["partitions"][0].update(uuid=None),
            lambda t: t.update(lastlba=SYSTEM_START),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                data = layout()
                mutate(data["partitiontable"])
                with self.assertRaises(ValueError):
                    plan_layout(data)

    def test_stage_and_refuse_overwrite(self):
        payload = b"synthetic archive"
        image = fixture(payload)
        lock = {"bytes": len(image), "sha256": digest(image), "version": "test",
                "trimfs_bytes": len(payload), "trimfs_sha256": digest(payload)}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            iso, output = root / "test.iso", root / "stage"
            iso.write_bytes(image)
            result = prepare.prepare(iso, layout(), output, lock)
            self.assertEqual((output / "trimfs.tgz").read_bytes(), payload)
            self.assertEqual(json.loads((output / "install-plan.json").read_text()), result)
            with self.assertRaises(FileExistsError):
                prepare.prepare(iso, layout(), output, lock)
            self.assertEqual((output / "trimfs.tgz").read_bytes(), payload)

    def test_bad_input_leaves_no_stage(self):
        image = fixture(b"abc")
        lock = {"bytes": len(image), "sha256": digest(image), "version": "test",
                "trimfs_bytes": 3, "trimfs_sha256": digest(b"abc")}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            iso, output = root / "test.iso", root / "stage"
            iso.write_bytes(image)
            for change in ({"sha256": "0" * 64}, {"trimfs_sha256": "0" * 64},
                           {"trimfs_bytes": 4}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    prepare.prepare(iso, layout(), output, dict(lock, **change))
                self.assertFalse(output.exists())
