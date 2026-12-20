import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assemble_umi_zap import assemble


class AssembleZapTests(unittest.TestCase):
    def test_preserves_signed_segments_and_rejects_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            header = bytearray(148)
            header[:6] = b"\x7fELF\x01\x01"
            struct.pack_into("<I", header, 28, 52)
            struct.pack_into("<HH", header, 42, 32, 3)
            struct.pack_into("<8I", header, 52, 0, 0, 0, 0, 148, 0, 0, 0)
            struct.pack_into("<8I", header, 84, 0, 256, 0, 0, 4, 4, 2 << 24, 0)
            struct.pack_into("<8I", header, 116, 1, 512, 0, 0, 4, 4, 0, 0)
            for suffix, data in (("mdt", header + b"hash"), ("b00", header),
                                 ("b01", b"hash"), ("b02", b"data")):
                (root / f"a650_zap.{suffix}").write_bytes(data)
            image, digests = assemble(root)
            self.assertEqual(image[:148], header)
            self.assertEqual(image[256:260], b"hash")
            self.assertEqual(image[512:], b"data")
            self.assertEqual(digests["a650_zap.b02"], hashlib.sha256(b"data").hexdigest())
            (root / "a650_zap.b01").write_bytes(b"oops")
            with self.assertRaisesRegex(ValueError, "packed metadata"):
                assemble(root)


if __name__ == "__main__":
    unittest.main()
