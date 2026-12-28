# SPDX-License-Identifier: GPL-2.0-only
"""Check that sparse conversion explicitly writes zero-filled blocks."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import struct

SCRIPT_DIR = Path(__file__).resolve().parents[1]
SCRIPT = SCRIPT_DIR / "make-sparse-image.sh"
HELPER = SCRIPT_DIR / "android_sparse_raw.py"
MAGIC = 0xED26FF3A
RAW = 0xCAC1
FILE_HEADER = struct.Struct("<IHHHHIIII")
CHUNK_HEADER = struct.Struct("<HHII")


class SparseImageTests(unittest.TestCase):
    def test_zero_blocks_are_explicit_raw_chunks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "root.img"
            raw_data = bytes(4096) + bytes(range(256)) * 16
            raw.write_bytes(raw_data)
            output = root / "root.simg"
            result = subprocess.run(
                [sys.executable, HELPER, raw, output], check=True, text=True, capture_output=True)
            sparse = output.read_bytes()
            (magic, major, minor, file_header_size, chunk_header_size,
             block_size, total_blocks, total_chunks, checksum) = FILE_HEADER.unpack_from(sparse)
            self.assertEqual((magic, major, minor), (MAGIC, 1, 0))
            self.assertEqual((file_header_size, chunk_header_size),
                             (FILE_HEADER.size, CHUNK_HEADER.size))
            self.assertEqual((block_size, total_blocks, total_chunks), (4096, 2, 1))
            self.assertEqual(checksum, 0)

            chunk_type, reserved, chunk_blocks, total_size = CHUNK_HEADER.unpack_from(
                sparse, file_header_size)
            self.assertEqual(chunk_type, RAW)
            self.assertEqual(reserved, 0)
            self.assertEqual(chunk_blocks, 2)
            self.assertEqual(total_size, CHUNK_HEADER.size + len(raw_data))
            self.assertEqual(sparse[file_header_size + chunk_header_size:], raw_data)
            self.assertIn("dont_care_chunks=0", result.stdout)
            self.assertIn(hashlib.sha256(raw_data).hexdigest(), result.stdout)

    def test_existing_destination_is_rejected_without_truncating_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "root.img"
            raw.write_bytes(bytes(4096))
            original = raw.read_bytes()
            result = subprocess.run(
                [sys.executable, HELPER, raw, raw], text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(raw.read_bytes(), original)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux shell fixture")
    def test_wrapper_hash_can_be_deferred_to_publisher(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "root.img"
            raw.write_bytes(bytes(4096))
            env = dict(os.environ)
            for defer in (False, True):
                output = root / f"{defer}.simg"
                result = subprocess.run(
                    ["bash", SCRIPT, raw, output], check=True, text=True, capture_output=True,
                    env=dict(env, UMI_SPARSE_SKIP_HASH=str(int(defer))))
                digest = hashlib.sha256(output.read_bytes()).hexdigest()
                self.assertEqual(f"sha256={digest}" in result.stdout, not defer)
                self.assertIn("dont_care_chunks=0", result.stdout)


if __name__ == "__main__":
    unittest.main()
