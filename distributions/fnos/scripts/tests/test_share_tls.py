# SPDX-License-Identifier: GPL-2.0-only
"""Unit tests of per-device TLS identity generation and safe retries."""
import errno
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch


root = Path(__file__).resolve().parents[4]
script = root / "devices/xiaomi/umi/rootfs-overlay/usr/local/libexec/umi-share-tls"
install = runpy.run_path(str(script))["install"]


@unittest.skipUnless(shutil.which("openssl"), "requires OpenSSL")
class ShareTlsTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.config, self.state = (Path(scratch.name) / name for name in ("config", "state"))
        self.config.mkdir()
        self.state.mkdir(mode=0o700)

    def test_matching_separate_keys_and_retry_after_partial_install(self):
        install(self.config, self.state)
        web_cert = self.config / "ssl.crt/ca.crt"
        ftp_cert = self.config / "ssl.crt/server.crt"
        ftp_key = self.config / "ssl.key/server.key"
        original_cert, original_key = ftp_cert.read_bytes(), ftp_key.read_bytes()
        self.assertNotEqual(web_cert.read_bytes(), original_cert)
        self.assertEqual(ftp_key.stat().st_mode & 0o777, 0o600)
        text = subprocess.check_output(["openssl", "x509", "-in", str(ftp_cert), "-noout", "-text"])
        self.assertIn(b"CA:FALSE", text)
        self.assertIn(b"IP Address:172.16.42.1", text)
        ftp_key.unlink()
        install(self.config, self.state)
        self.assertEqual((ftp_cert.read_bytes(), ftp_key.read_bytes()), (original_cert, original_key))

    def test_does_not_replace_partial_existing_vendor_identity(self):
        directory = self.config / "ssl.crt"
        directory.mkdir()
        cert = directory / "ca.crt"
        cert.write_bytes(b"existing vendor certificate")
        with self.assertRaisesRegex(ValueError, "Incomplete existing TLS identity"):
            install(self.config, self.state)
        self.assertEqual(cert.read_bytes(), b"existing vendor certificate")
        self.assertFalse((self.config / "ssl.key/ca.key").exists())

    def test_retries_replacing_an_overexposed_identity_after_partial_copies(self):
        donor_state = self.state.with_name("donor")
        donor_state.mkdir(mode=0o700)
        install(self.config, donor_state)
        cert = self.config / "ssl.crt/ca.crt"
        key = self.config / "ssl.key/ca.key"
        donor_cert, donor_key = cert.read_bytes(), key.read_bytes()
        key.chmod(0o644)
        copyfileobj = shutil.copyfileobj

        for fail_name in ("cert.pem", "key.pem"):
            def interrupt_copy(original, temporary):
                if Path(original.name).name == fail_name:
                    temporary.write(original.read(16))
                    raise OSError(errno.ENOSPC, "simulated full filesystem")
                copyfileobj(original, temporary)

            with patch.object(shutil, "copyfileobj", side_effect=interrupt_copy):
                with self.assertRaises(OSError) as failure:
                    install(self.config, self.state)
            self.assertEqual(failure.exception.errno, errno.ENOSPC)
            self.assertEqual(key.read_bytes(), donor_key)

        self.assertFalse(list(cert.parent.glob(".ca.crt.umi-share-tls*")))
        self.assertFalse(list(key.parent.glob(".ca.key.umi-share-tls*")))

        # Abrupt process exit can leave either an old fixed path or a new staging file.
        cert.with_name(".ca.crt.umi-share-tls").write_bytes(b"partial certificate")
        key.with_name(".ca.key.umi-share-tls-interrupted").touch(mode=0o600)
        install(self.config, self.state)
        self.assertNotEqual(cert.read_bytes(), donor_cert)
        self.assertNotEqual(key.read_bytes(), donor_key)
        self.assertEqual(cert.read_bytes(), (self.state / "ca/cert.pem").read_bytes())
        self.assertEqual(key.read_bytes(), (self.state / "ca/key.pem").read_bytes())
        self.assertEqual(cert.stat().st_mode & 0o777, 0o644)
        self.assertEqual(key.stat().st_mode & 0o777, 0o600)
