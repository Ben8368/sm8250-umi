"""Host tests for restoring the last synchronized time before journald."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

scripts = Path(__file__).resolve().parents[1]
overlay = scripts.parents[2] / "devices/xiaomi/umi/rootfs-overlay"
restore_script = overlay / "usr/local/sbin/umi-restore-clock"
save_script = overlay / "usr/local/sbin/umi-save-clock"


class EarlyClockTests(unittest.TestCase):
    def run_restore(self, saved, now):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clock = root / "clock"
            clock.touch()
            if saved is not None:
                os.utime(clock, (saved, saved))
            else:
                clock.unlink()
            fake_bin = root / "bin"
            fake_bin.mkdir()
            date_log = root / "date.log"
            fake_date = fake_bin / "date"
            fake_date.write_text(
                "#!/bin/sh\n"
                "if [ \"$1\" = '+%s' ]; then printf '%s\\n' \"$FAKE_NOW\"; exit 0; fi\n"
                "printf '%s\\n' \"$*\" >> \"$DATE_LOG\"\n"
            )
            fake_date.chmod(0o755)
            env = dict(os.environ)
            env.update({
                "PATH": str(fake_bin) + os.pathsep + env["PATH"],
                "UMI_TIMESYNC_CLOCK_FILE": str(clock),
                "FAKE_NOW": str(now),
                "DATE_LOG": str(date_log),
            })
            result = subprocess.run(["sh", str(restore_script)], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return date_log.read_text().splitlines() if date_log.exists() else []

    def test_newer_saved_time_is_restored(self):
        self.assertEqual(self.run_restore(2_000_000_000, 1_000), ["-u --set=@2000000000"])

    def test_saved_time_does_not_move_ahead_clock_backwards(self):
        self.assertEqual(self.run_restore(1_000, 2_000_000_000), [])

    def test_missing_saved_clock_is_ignored(self):
        self.assertEqual(self.run_restore(None, 1_000), [])

    def run_save(self, saved, now):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clock = root / "clock"
            clock.touch()
            if saved is not None:
                os.utime(clock, (saved, saved))
            else:
                clock.unlink()
            fake_bin = root / "bin"
            fake_bin.mkdir()
            touch_log = root / "touch.log"
            fake_bin.joinpath("date").write_text(
                "#!/bin/sh\nprintf '%s\\n' \"$FAKE_NOW\"\n"
            )
            fake_bin.joinpath("date").chmod(0o755)
            fake_bin.joinpath("touch").write_text(
                "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$TOUCH_LOG\"\n"
            )
            fake_bin.joinpath("touch").chmod(0o755)
            env = dict(os.environ)
            env.update({
                "PATH": str(fake_bin) + os.pathsep + env["PATH"],
                "UMI_TIMESYNC_CLOCK_FILE": str(clock),
                "FAKE_NOW": str(now),
                "TOUCH_LOG": str(touch_log),
            })
            result = subprocess.run(["sh", str(save_script)], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return touch_log.read_text().splitlines() if touch_log.exists() else []

    def test_shutdown_time_advances_saved_clock_past_final_journal_records(self):
        logged = self.run_save(1_000, 2_000_000_000)
        self.assertEqual(len(logged), 1)
        self.assertTrue(logged[0].startswith("-d @2000000030 -- "))
        self.assertTrue(logged[0].replace("\\", "/").endswith("/clock"))

    def test_shutdown_does_not_move_saved_clock_backwards(self):
        self.assertEqual(self.run_save(2_000_000_000, 1_000), [])

    def test_shutdown_advances_saved_clock_when_it_matches_current_second(self):
        logged = self.run_save(2_000_000_000, 2_000_000_000)
        self.assertEqual(len(logged), 1)
        self.assertTrue(logged[0].startswith("-d @2000000030 -- "))

    def test_shutdown_without_a_synchronized_clock_is_ignored(self):
        self.assertEqual(self.run_save(None, 2_000_000_000), [])
