# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from uuid import UUID

from test_recovery_gpt import DISK, SECTOR, TYPE, header

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "distributions/fnos/recovery"
DISK_SECTORS = 62201856
START = 2883584
SYSTEM_SECTORS = (64 << 30) // SECTOR
BYTES = 128 << 20
SUPERS = (64 << 10, 64 << 20)
CHUNK = 1 << 20


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("cc"),
                     "requires Linux and a host C compiler")
class InstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        work = Path(cls.folder.name)
        fixture = work / "fixture.c"
        fixture.write_text(r'''
#include "install.h"
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

/* Stop without running the installer's error path at each durability boundary. */
int __real_fdatasync(int);
int __wrap_fdatasync(int fd)
{
    static int step;
    const char *cut = getenv("UMI_TEST_STOP_AFTER_SYNC");
    int result = __real_fdatasync(fd);

    if (!result && cut && ++step == atoi(cut))
        _exit(77);
    return result;
}

/* Exit between writes too, before a sync or an error handler can run. */
ssize_t __real_pwrite(int, const void *, size_t, off_t);
ssize_t __wrap_pwrite(int fd, const void *buf, size_t size, off_t offset)
{
    static int step;
    const char *cut = getenv("UMI_TEST_STOP_AFTER_WRITE");
    ssize_t result = __real_pwrite(fd, buf, size, offset);

    if (result == (ssize_t)size && cut && ++step == atoi(cut))
        _exit(78);
    return result;
}

int main(int argc, char **argv)
{
    struct layout layout;
    uint8_t digest[32];
    unsigned int byte;
    int disk, target;

    if (argc != 4)
        return 2;
    for (int i = 0; i < 32; i++) {
        if (sscanf(argv[3] + 2 * i, "%2x", &byte) != 1)
            return 2;
        digest[i] = byte;
    }
    disk = open(argv[1], O_RDONLY);
    target = open(argv[2], O_RDWR | O_DIRECT);
    if (disk < 0 || target < 0)
        return 2;
    if (!inspect_first_install_gpt(disk, &layout)) {
        printf("FIRST %" PRIu64 "\n", layout.bytes);
        return 5;
    }
    if (inspect_gpt(disk, &layout))
        return 3;
    return receive_image(0, disk, target, &layout, IMAGE_MIN, digest) ? 4 : 0;
}
''', encoding="ascii")
        cls.program = work / "test-install"
        subprocess.run(["cc", "-D_GNU_SOURCE", "-Wall", "-Wextra", "-Werror",
                        "-I", SRC, "-o", cls.program, fixture, "-Wl,--wrap=fdatasync,--wrap=pwrite",
                        *(SRC / f"install-{part}.c" for part in ("gpt", "image", "io"))],
                       check=True)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.disk = Path(folder.name) / "disk"
        self.target = Path(folder.name) / "partition"
        self.image = Path(folder.name) / "source"
        self.gpt = self.make_disk()
        self.supers = tuple(self.superblock(offset) for offset in SUPERS)
        with self.target.open("wb") as stream:
            stream.truncate(BYTES + CHUNK)
            for offset, data in zip(SUPERS, self.supers):
                stream.seek(offset)
                stream.write(data)
            stream.seek(BYTES)
            stream.write(b"beyond image")
        with self.image.open("wb") as stream:
            stream.truncate(BYTES)
            for offset, data in zip(SUPERS, self.supers):
                stream.seek(offset)
                stream.write(data)
            stream.seek(100 << 20)
            stream.write(b"system contents")
        with self.image.open("rb") as stream:
            self.digest = hashlib.file_digest(stream, "sha256").hexdigest()

    def make_disk(self, first_install=False):
        end = DISK_SECTORS - 1
        entries = bytearray(128 * 128)
        partitions = [(1, "vendor", 6, 99)]
        if first_install:
            partitions.append((34, "userdata", START, end - 4 - START))
        else:
            partitions.extend(((34, "userdata", START, SYSTEM_SECTORS),
                               (35, "primary", START + SYSTEM_SECTORS, 100)))
        for number, name, start, size in partitions:
            pos = (number - 1) * 128
            entries[pos:pos + 16] = TYPE
            entries[pos + 16:pos + 32] = UUID(int=number).bytes_le
            struct.pack_into("<QQ", entries, pos + 32, start, start + size - 1)
            tag = name.encode("utf-16-le")
            entries[pos + 56:pos + 56 + len(tag)] = tag
        mbr = bytearray(SECTOR)
        mbr[450] = 0xee
        struct.pack_into("<II", mbr, 454, 1, end)
        mbr[510:512] = b"\x55\xaa"
        metadata = {
            0: mbr, SECTOR: header(1, end, end - 5, 2, entries),
            2 * SECTOR: entries, (end - 4) * SECTOR: entries,
            end * SECTOR: header(end, 1, end - 5, end - 4, entries),
        }
        with self.disk.open("wb") as stream:
            stream.truncate(DISK_SECTORS * SECTOR)
            for offset, data in metadata.items():
                stream.seek(offset)
                stream.write(data)
            if not first_install:
                stream.seek((START + SYSTEM_SECTORS) * SECTOR)
                stream.write(b"data volume")
        return metadata

    @staticmethod
    def superblock(offset):
        data = bytearray(SECTOR)
        data[0x20:0x30] = DISK
        struct.pack_into("<Q8s", data, 0x30, offset, bytes(8))
        data[0x40:0x48] = b"_BHRfS_M"
        struct.pack_into("<QQ", data, 0x70, BYTES, 0)
        struct.pack_into("<QI", data, 0x88, 1, SECTOR)
        return bytes(data)

    def run_install(self, mode, digest=None, cut=0, stop_write=0):
        with tempfile.TemporaryFile() as transfer:
            if mode != "bad_header":
                transfer.write(b"".join(self.supers))
            else:
                transfer.write(bytes(SECTOR * 2))
            if mode in ("valid", "digest_mismatch"):
                with self.image.open("rb") as stream:
                    for data in iter(lambda: stream.read(CHUNK), b""):
                        transfer.write(b"\0" if data == bytes(CHUNK) else b"\x01" + data)
                transfer.write(b"END!")
            elif mode == "interrupted":
                with self.image.open("rb") as stream:
                    transfer.write(b"\x01" + stream.read(CHUNK) + b"\x01")
            transfer.seek(0)
            return subprocess.run([self.program, self.disk, self.target, digest or self.digest],
                                  stdin=transfer, capture_output=True, timeout=25,
                                  env=dict(os.environ, UMI_TEST_STOP_AFTER_SYNC=str(cut),
                                           UMI_TEST_STOP_AFTER_WRITE=str(stop_write)))

    def check_protected(self):
        with self.disk.open("rb") as stream:
            for offset, data in self.gpt.items():
                stream.seek(offset)
                self.assertEqual(stream.read(len(data)), data)
            stream.seek((START + SYSTEM_SECTORS) * SECTOR)
            self.assertEqual(stream.read(11), b"data volume")
        with self.target.open("rb") as stream:
            stream.seek(BYTES)
            self.assertEqual(stream.read(12), b"beyond image")

    def check_superblocks(self, expected):
        with self.target.open("rb") as stream:
            for offset, data in zip(SUPERS, expected):
                stream.seek(offset)
                self.assertEqual(stream.read(SECTOR), data)

    def test_installs_and_keeps_protected_bytes(self):
        result = self.run_install("valid")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.check_protected()
        with self.target.open("rb") as stream:
            digest = hashlib.sha256()
            for _ in range(BYTES // CHUNK):
                digest.update(stream.read(CHUNK))
        self.assertEqual(digest.hexdigest(), self.digest)

    def test_interruption_leaves_no_live_super_and_retries(self):
        self.assertEqual(self.run_install("interrupted").returncode, 4)
        self.check_superblocks((bytes(SECTOR), bytes(SECTOR)))
        self.check_protected()
        self.assertEqual(self.run_install("valid").returncode, 0)
        self.check_superblocks(self.supers)

    def test_wrong_digest_remains_unbootable(self):
        result = self.run_install("digest_mismatch", "f" * 64)
        self.assertEqual(result.returncode, 4)
        self.assertIn(b"VERIFY", result.stdout)
        self.check_superblocks((bytes(SECTOR), bytes(SECTOR)))

    def test_abrupt_stop_and_full_retry_at_each_commit_barrier(self):
        empty = bytes(SECTOR)
        for cut, expected in enumerate(((empty, empty), (empty, empty),
                                        (empty, self.supers[1]), self.supers), 1):
            with self.subTest(barrier=cut):
                with self.target.open("r+b") as target:
                    target.seek(100 << 20)
                    target.write(b"old system data")
                result = self.run_install("valid", cut=cut)
                self.assertEqual(result.returncode, 77, result.stderr)
                self.check_superblocks(expected)
                self.check_protected()
                if cut >= 3:
                    with self.target.open("rb") as target:
                        target.seek(100 << 20)
                        self.assertEqual(target.read(15), b"system contents")
                self.assertEqual(self.run_install("valid").returncode, 0)
                self.check_superblocks(self.supers)
                self.check_protected()

    def test_abrupt_stop_between_writes_never_exposes_a_mixed_image(self):
        empty = bytes(SECTOR)
        # Two invalidations, one write per chunk, then backup and primary.
        chunks = BYTES // CHUNK
        backup_chunk = SUPERS[1] // CHUNK + 1
        payload = 100 << 20
        for stop in (1, 2, 3, 2 + backup_chunk, 2 + chunks, 3 + chunks, 4 + chunks):
            with self.subTest(write=stop):
                with self.target.open("r+b") as stream:
                    for offset, header in zip(SUPERS, self.supers):
                        old = bytearray(header)
                        old[0x20] ^= 1
                        stream.seek(offset)
                        stream.write(old)
                    stream.seek(payload)
                    stream.write(b"old system data")
                self.assertEqual(self.run_install("valid", stop_write=stop).returncode, 78)
                backup = self.supers[1] if stop >= 3 + chunks else empty
                primary = self.supers[0] if stop == 4 + chunks else empty
                self.check_superblocks((primary, old if stop == 1 else backup))
                self.check_protected()
                with self.target.open("rb") as stream:
                    stream.seek(payload)
                    self.assertEqual(stream.read(15), b"old system data" if stop <= 2 + payload // CHUNK
                                     else b"system contents")
                self.assertEqual(self.run_install("valid").returncode, 0)
                self.check_superblocks(self.supers)
                self.check_protected()

    def test_bad_source_headers_preserve_existing_system(self):
        self.assertEqual(self.run_install("bad_header").returncode, 4)
        self.check_superblocks(self.supers)

    def test_corrupt_backup_gpt_refuses_write(self):
        with self.disk.open("r+b") as stream:
            stream.seek((DISK_SECTORS - 1) * SECTOR)
            stream.write(b"BAD")
        self.assertEqual(self.run_install("valid").returncode, 3)
        self.check_superblocks(self.supers)

    def test_stock_userdata_can_be_inspected_but_never_installed(self):
        self.make_disk(first_install=True)
        result = self.run_install("valid")
        self.assertEqual(result.returncode, 5, result.stdout + result.stderr)
        self.assertTrue(result.stdout.startswith(b"FIRST "), result.stdout)
        self.check_superblocks(self.supers)
