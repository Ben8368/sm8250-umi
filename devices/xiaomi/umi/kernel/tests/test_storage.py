"""Exercise the actual exFAT guard with synthetic disk ancestry."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("cc"), "requires a host compiler")
class StorageTests(unittest.TestCase):
    def test_only_marked_internal_luns_are_excluded(self):
        patch = Path(__file__).resolve().parents[1] / "drivers/storage/umi-ufs-exfat.patch"
        source = "\n".join(line[1:] for line in patch.read_text().splitlines() if line.startswith("+"))
        guard = source[source.index("static bool"):source.index("\n}") + 2]
        harness = r"""
#include <assert.h>
#include <stdbool.h>
#include <string.h>
struct device { struct device *parent; bool of_node, scsi; };
struct scsi_device { struct device dev; int channel, id, lun; };
struct block_device { struct device *bd_disk; };
#define disk_to_dev(d) (d)
#define scsi_is_sdev_device(d) ((d)->scsi)
#define to_scsi_device(d) ((struct scsi_device *)(d))
#define of_property_read_bool(n, p) ((n) && !strcmp((p), "xiaomi,umi-reserved-luns"))
""" + guard + r"""
int main(void) {
    struct device host = { .of_node = true }, target = { .parent = &host };
    struct scsi_device sd = { .dev = { .parent = &target, .scsi = true } };
    struct device disk = { .parent = &sd.dev };
    struct block_device bdev = { .bd_disk = &disk };
    for (int i = 0; i <= 6; ++i) {
        sd.lun = i;
        assert(umi_reserved_ufs(&bdev) == (i >= 1 && i <= 5));
    }
    sd.lun = 1;
    host.of_node = false;
    assert(!umi_reserved_ufs(&bdev));
    host.of_node = true;
    sd.id = 1;
    assert(!umi_reserved_ufs(&bdev));
    sd.id = 0;
    sd.dev.scsi = false;
    assert(!umi_reserved_ufs(&bdev));
    disk.parent = NULL;
    assert(!umi_reserved_ufs(&bdev));
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "guard"
            subprocess.run(["cc", "-Wall", "-Werror", "-x", "c", "-", "-o", exe],
                           input=harness, text=True, check=True)
            subprocess.run([exe], check=True)
