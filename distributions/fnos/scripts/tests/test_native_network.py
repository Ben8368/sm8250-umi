"""Exercise enterprise Wi-Fi prerequisites in staging and image audits."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import native_rootfs_network as network


class TreeGuest:
    def __init__(self, root):
        self.root = root

    def is_file(self, name, *, followsymlinks=False):
        return (self.root / name.lstrip('/')).is_file()

    def statns(self, name):
        info = (self.root / name.lstrip('/')).stat()
        return {"st_mode": info.st_mode, "st_size": info.st_size}


class NetworkPrerequisiteTests(unittest.TestCase):
    def test_staging_and_image_require_sudo_and_ca(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            for name in network.EXECUTABLES:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                path.chmod(0o4755 if name == "usr/bin/sudo" else 0o755)
            ca = root / network.CA_BUNDLE
            ca.parent.mkdir(parents=True)
            ca.write_text("CA")
            guest = TreeGuest(root)
            network.check_tree(root)
            network.verify_image(guest)
            (root / "usr/bin/sudo").chmod(0o755)
            for check in (lambda: network.check_tree(root), lambda: network.verify_image(guest)):
                with self.assertRaisesRegex(ValueError, "setuid"):
                    check()
            (root / "usr/bin/sudo").chmod(0o4755)
            ca.unlink()
            for check in (lambda: network.check_tree(root), lambda: network.verify_image(guest)):
                with self.assertRaisesRegex(ValueError, "CA bundle"):
                    check()
