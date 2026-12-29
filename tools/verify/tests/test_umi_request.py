# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the actual U-Boot one-shot RAM decoder with corrupted snapshots."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SRC = Path(__file__).resolve().parents[3] / "boot/loaders/u-boot/umi-slot.c"


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("cc"), "needs Linux cc")
class RequestTests(unittest.TestCase):
    def test_redundancy_consumption_and_conflicting_bits(self):
        src = SRC.read_text()
        start = src.index("static bool take_replicas(")
        decoder = src[start:src.index("\n}", start) + 2]
        fixture = r"""
#include <stdint.h>
#include <string.h>
#include <stdbool.h>
#include <assert.h>
typedef uint8_t u8;
#define SZ_4K 4096
""" + decoder + r"""
int main(void)
{
    u8 page[4096] = {0}, digest[32], expected[32];
    memset(expected, 0x5a, sizeof(expected));
    for (int errors = 0; errors <= 12; ++errors) {
        for (int copy = 1; copy <= 31; ++copy) {
            u8 *slot = page + copy * 128;
            memcpy(slot, "UMITRY02", 8);
            memcpy(slot + 8, expected, 32);
            if (copy <= errors)
                slot[11] ^= 0x20;
            slot[8 + (copy % 32)] ^= 1;
        }
        assert(take_replicas(page, digest) == (errors <= 11));
        if (errors <= 11)
            assert(!memcmp(expected, digest, 32));
        assert(!take_replicas(page, digest));
    }
    for (int copy = 1; copy <= 31; ++copy)
        memcpy(page + 128 * copy + 8, expected, 32);
    assert(!take_replicas(page, digest));
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "request"
            subprocess.run(["cc", "-x", "c", "-", "-o", binary, "-Wall", "-Werror"],
                           input=fixture, text=True, check=True)
            subprocess.run([binary], check=True, timeout=3)
