#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Queue in postinst, stage after package configuration, confirm after boot."""
import argparse
import json
import os
from pathlib import Path
import platform
import runpy
import shutil
import subprocess
import tempfile
import time
import urllib.request

import umi_trial as trial

SLOT = runpy.run_path(str(Path(__file__).with_name('umi-uboot-slot.py')))
DIR = Path('/.umi-boot')
QUEUE = DIR / 'requested'
REPORT = DIR / 'trial.json'


def installed(release):
    packages = ['linux-image-' + release, 'linux-headers-' + release,
                'linux-modules-trim-' + release, 'trim']
    fmt = '-f=$' + r'{db:Status-Status}\n'
    status = SLOT['output']('dpkg-query', '-W', fmt, *packages)
    if status.splitlines() != ['installed'] * len(packages) or SLOT['output']('dpkg', '--audit'):
        raise ValueError('incomplete fnOS kernel transaction')


def running():
    params = trial.boot_parameters(Path('/proc/cmdline').read_text())
    if not Path('/sys/firmware/efi').is_dir():
        raise ValueError('EFI handoff not observed')
    return params, SLOT['root_uuid'](DIR), platform.release()


def queue(release):
    trial.release_name(release)
    with trial.locked(DIR):
        if (DIR / 'trial.bin').exists():
            raise ValueError('unresolved kernel trial')
        if QUEUE.exists() and QUEUE.read_text() != release:
            raise ValueError('multiple kernel releases in the transaction')
        trial.SLOTS['replace'](QUEUE, release.encode())


def enroll():
    """Prepare the stable DTB once, keeping the exact original as previous."""
    root = SLOT['root_uuid'](DIR)
    current, release = trial.read_slot(DIR, root, 'current')
    if (release != platform.release() or not Path('/sys/firmware/efi').is_dir()
            or (DIR / 'trial.bin').exists() or QUEUE.exists()):
        raise ValueError('boot the verified current slot before enrollment')
    if 'umi.trial=' in Path('/proc/cmdline').read_text():
        raise ValueError('cannot enroll from a trial')
    source = DIR / 'kernels' / current[-32:].hex()
    with tempfile.TemporaryDirectory(dir=DIR) as temp:
        dest = Path(temp)
        for name in trial.SLOTS['FILES']:
            shutil.copyfile(source / name, dest / name)
        trial.reserve_page(dest / 'umi.dtb')
        meta = json.loads((source / 'boot.json').read_text())
        meta['files']['umi.dtb'] = dict(size=(dest / 'umi.dtb').stat().st_size,
                                        sha256=SLOT['sha'](dest / 'umi.dtb'))
        (dest / 'boot.json').write_text(json.dumps(meta, indent=2))
        print(trial.SLOTS['publish'](dest, DIR, root, expected_current=current))


def stage():
    if not QUEUE.exists():
        return
    jobs = SLOT['output']('systemctl', 'list-jobs', '--no-legend', '--plain', '--no-pager')
    if not any(line.split()[1:3] == ['reboot.target', 'start'] for line in jobs.splitlines()):
        print('No reboot scheduled; preserving the queued kernel')
        return
    release = trial.release_name(QUEUE.read_text())
    params, root, active = running()
    current, stable = trial.read_slot(DIR, root, 'current')
    if ('umi.trial' in params or current[-32:].hex() != params['umi.slot']
            or stable != active or release == active or (DIR / 'trial.bin').exists()):
        raise ValueError('refusing to modify the running or unresolved slot')
    trial_page = Path('/sys/firmware/devicetree/base' + trial.NODE)
    if (trial_page / 'reg').read_bytes() != trial.REG:
        raise ValueError('stable kernel lacks trial memory')
    if (DIR / 'previous.bin').exists():
        _, previous = trial.read_slot(DIR, root, 'previous')
        if previous == release:
            raise ValueError('release still needed for rollback')
    installed(release)
    config = SLOT['BSP']['config_values'](Path('/boot/config-' + release))
    for key in ('WATCHDOG', 'WATCHDOG_CORE', 'WATCHDOG_HANDLE_BOOT_ENABLED', 'EFI_STUB'):
        if config.get(key) != 'y':
            raise ValueError('missing ' + key)
    if config.get('QCOM_WDT') not in ('y', 'm'):
        raise ValueError('Qualcomm watchdog unavailable')
    if not (Path('/usr/lib/modules') / stable / 'modules.dep').is_file():
        raise ValueError('missing stable modules')
    report = SLOT['build'](release, Path('/'), DIR, trial=True)
    with trial.locked(DIR):
        candidate, new = trial.read_slot(DIR, root, 'trial')
        if (new != release or candidate[-32:].hex() != Path(report['slot']).name
                or trial.read_slot(DIR, root, 'current')[0] != current
                or QUEUE.read_text() != release):
            raise ValueError('state changed during staging')
        installed(release)
        trial.SLOTS['replace'](REPORT, json.dumps(report, indent=2).encode())
        QUEUE.unlink()
        trial.SLOTS['sync_dir'](DIR)
        os.sync()
        trial.arm(candidate)
        print('Armed once:', release)


def healthy(release):
    services = ['trim_init', 'trim_nginx', 'usersrv', 'umi-usb-network', 'umi-usb-acm', 'ssh']
    for service in services:
        if subprocess.run(['systemctl', 'is-active', '--quiet', service],
                          timeout=4).returncode:
            return False
    if not (Path('/usr/lib/modules') / release / 'modules.dep').is_file():
        return False
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open('http://172.16.42.1:5666/login', timeout=3) as response:
            return response.status == 200 and bool(response.read(1))
    except OSError:
        return False


def confirm():
    if not (DIR / 'trial.bin').exists():
        return
    params, root, active = running()
    if 'umi.trial' not in params:
        print(trial.finish(DIR, root, params, active, False))
        return
    installed(trial.release_name(active))
    report = json.loads(REPORT.read_text())
    if report['release'] != active or Path(report['slot']).name != params['umi.slot']:
        raise ValueError('wrong trial report')
    for name, item in report['bsp']['modules'].items():
        module = Path('/usr/lib/modules') / active / 'extra' / (name + '.ko')
        if SLOT['sha'](module) != item['sha256']:
            raise ValueError('module changed: ' + name)
    limit = time.monotonic() + 140
    while time.monotonic() < limit:
        if healthy(active):
            time.sleep(5)
            if healthy(active):
                break
        time.sleep(3)
    else:
        raise TimeoutError('fnOS did not become healthy')
    watchdog = Path('/sys/class/watchdog/watchdog0')
    if (watchdog / 'identity').read_text().strip() != 'qcom_wdt':
        raise ValueError('unexpected watchdog')
    with open('/dev/watchdog0', 'wb', buffering=0) as device:
        device.write(b'V')
    if (watchdog / 'state').read_text().strip() != 'inactive':
        raise ValueError('watchdog still active')
    print(trial.finish(DIR, root, params, active, True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('enroll', 'queue', 'stage', 'confirm'))
    parser.add_argument('release', nargs='?')
    args = parser.parse_args()
    if args.command == 'enroll':
        enroll()
    elif args.command == 'queue':
        queue(args.release)
    elif args.command == 'stage':
        stage()
    else:
        try:
            confirm()
        except Exception:
            if any(arg.startswith('umi.trial=') for arg in Path('/proc/cmdline').read_text().split()):
                subprocess.run(['systemctl', '--no-block', 'reboot'], check=True)
            raise


if __name__ == '__main__':
    main()
