#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Queue in postinst, stage after package configuration, confirm after boot."""
import argparse
import errno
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
ENROLL_READ_ATTEMPTS = 3


def installed(release):
    packages = ['linux-image-' + release, 'linux-headers-' + release,
                'linux-modules-trim-' + release, 'trim']
    fmt = '-f=$' + r'{db:Status-Status}\n'
    status = SLOT['output']('dpkg-query', '-W', fmt, *packages)
    if status.splitlines() != ['installed'] * len(packages) or SLOT['output']('dpkg', '--audit'):
        raise ValueError('incomplete fnOS kernel transaction')


def require_fallback(release, modules_root=Path('/usr/lib/modules'),
                     modules_trim_root=Path('/usr/lib/modules_trim'), package_files=None):
    """Keep the currently selected kernel bootable if the trial fails."""
    installed(release)
    tree = modules_root / release
    if not (tree / 'modules.dep').is_file():
        raise ValueError('missing stable modules')
    if package_files is None:
        package = 'linux-modules-trim-' + release
        package_files = SLOT['output']('dpkg-query', '-L', package).splitlines()
    roots = {
        f'/usr/lib/modules/{release}/': modules_root / release,
        f'/lib/modules/{release}/': modules_root / release,
        f'/usr/lib/modules_trim/{release}/': modules_trim_root / release,
        f'/lib/modules_trim/{release}/': modules_trim_root / release,
    }
    modules = [root / path[len(prefix):] for path in package_files for prefix, root in roots.items()
               if path.startswith(prefix) and path.endswith(('.ko', '.ko.gz', '.ko.xz', '.ko.zst'))]
    if not modules:
        raise ValueError('missing stable module package files')
    if any(not path.is_file() for path in modules):
        raise ValueError('incomplete stable module package files')


def running():
    params = trial.boot_parameters(Path('/proc/cmdline').read_text())
    if not Path('/sys/firmware/efi').is_dir():
        raise ValueError('EFI handoff not observed')
    return params, SLOT['root_uuid'](DIR), platform.release()


def read_slot_for_enroll(directory, root, name):
    """Retry transient UFS read errors while validating the stable slot."""
    for attempt in range(ENROLL_READ_ATTEMPTS):
        try:
            return trial.read_slot(directory, root, name)
        except OSError as error:
            if error.errno != errno.EIO or attempt + 1 == ENROLL_READ_ATTEMPTS:
                raise
            print(f'EIO reading {name} U-Boot slot, retry {attempt + 2}/'
                  f'{ENROLL_READ_ATTEMPTS}', flush=True)
            time.sleep(attempt + 1)


def ensure_request_module(release):
    """Build and load the reserved-page driver for the running stable kernel."""
    if release != platform.release():
        raise ValueError('request driver must match the running kernel')
    modules = Path('/usr/lib/modules') / release
    source = Path(__file__).resolve().parents[3] / (
        'devices/xiaomi/umi/kernel/drivers/boot/umi-trial-memory.c')
    build = Path('/lib/modules') / release / 'build'
    if not build.exists():
        build = Path('/usr/src') / ('linux-headers-' + release)
    if not source.is_file() or not build.is_dir():
        raise ValueError('request driver source or matching headers are missing')

    module = modules / 'extra/umi-trial-memory.ko'
    stamp = modules / 'extra/umi-trial-memory.source-sha256'
    digest = SLOT['sha'](source)
    loaded = Path('/sys/module/umi_trial_memory').is_dir()
    if (not module.is_file() or not stamp.is_file()
            or stamp.read_text().strip() != digest):
        with tempfile.TemporaryDirectory(prefix='umi-trial-memory-') as temp:
            work = Path(temp)
            shutil.copyfile(source, work / source.name)
            (work / 'Makefile').write_text('obj-m := umi-trial-memory.o\n')
            subprocess.run(['make', '-C', str(build), f'M={work}', 'modules'], check=True)
            module.parent.mkdir(parents=True, exist_ok=True)
            staged = module.with_suffix('.ko.new')
            shutil.copyfile(work / 'umi-trial-memory.ko', staged)
            staged.chmod(0o644)
            os.replace(staged, module)
            staged_stamp = stamp.with_suffix('.new')
            staged_stamp.write_text(digest + '\n')
            staged_stamp.chmod(0o644)
            os.replace(staged_stamp, stamp)
        subprocess.run(['depmod', '-a', release], check=True)
    if loaded:
        subprocess.run(['modprobe', '-r', 'umi-trial-memory'], check=True)
    subprocess.run(['modprobe', 'umi-trial-memory'], check=True)
    if (not Path('/sys/module/umi_trial_memory').is_dir()
            or not Path('/dev/umi-trial-request').exists()):
        raise RuntimeError('reserved-page request driver did not register')


def queue(release):
    trial.release_name(release)
    with trial.locked(DIR):
        if (DIR / 'trial.bin').exists():
            raise ValueError('unresolved kernel trial')
        if QUEUE.is_symlink():
            raise ValueError('unexpected request link')
        root = SLOT['root_uuid'](DIR)
        _, current = trial.read_slot(DIR, root, 'current')
        if release == current:
            if QUEUE.is_file() and QUEUE.read_text() == release:
                QUEUE.unlink()
                trial.SLOTS['sync_dir'](DIR)
                os.sync()
            return
        if QUEUE.exists() and QUEUE.read_text() != release:
            raise ValueError('multiple kernel releases in the transaction')
        trial.SLOTS['replace'](QUEUE, release.encode())


def cancel(release):
    """Remove only the request belonging to an aborted kernel transaction."""
    trial.release_name(release)
    with trial.locked(DIR):
        if QUEUE.is_symlink():
            raise ValueError('unexpected request link')
        if QUEUE.is_file() and QUEUE.read_text() == release:
            QUEUE.unlink()
            trial.SLOTS['sync_dir'](DIR)
            os.sync()


def enroll():
    """Prepare the stable DTB once, keeping the exact original as previous."""
    root = SLOT['root_uuid'](DIR)
    current, release = read_slot_for_enroll(DIR, root, 'current')
    if (release != platform.release() or not Path('/sys/firmware/efi').is_dir()
            or (DIR / 'trial.bin').exists() or QUEUE.exists()):
        raise ValueError('boot the verified current slot before enrollment')
    if 'umi.trial=' in Path('/proc/cmdline').read_text():
        raise ValueError('cannot enroll from a trial')
    ensure_request_module(release)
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
    with SLOT['build_lock']():
        params, root, active = running()
        current, stable = trial.read_slot(DIR, root, 'current')
        if ('umi.trial' in params or current[-32:].hex() != params['umi.slot']
                or stable != active or release == active or (DIR / 'trial.bin').exists()):
            raise ValueError('refusing to modify the running or unresolved slot')
        trial_page = Path('/sys/firmware/devicetree/base' + trial.NODE)
        if (trial_page / 'reg').read_bytes() != trial.REG:
            raise ValueError('stable kernel lacks trial memory')
        ensure_request_module(active)
        require_fallback(active)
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
        report = SLOT['build'](release, Path('/'), DIR, trial=True, lock_held=True)
        with trial.locked(DIR):
            candidate, new = trial.read_slot(DIR, root, 'trial')
            if (new != release or candidate[-32:].hex() != Path(report['slot']).name
                    or trial.read_slot(DIR, root, 'current')[0] != current
                    or QUEUE.read_text() != release):
                raise ValueError('state changed during staging')
            installed(release)
            trial.SLOTS['replace'](REPORT, json.dumps(report, indent=2).encode())
            try:
                trial.arm(candidate)
            except trial.TrialArmError as error:
                if not error.written:
                    (DIR / 'trial.bin').unlink()
                    trial.SLOTS['sync_dir'](DIR)
                raise
            QUEUE.unlink()
            trial.SLOTS['sync_dir'](DIR)
            os.sync()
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
        _, trial_release = trial.read_slot(DIR, root, 'trial')
        result = trial.finish(DIR, root, params, active, False)
        if QUEUE.is_file() and QUEUE.read_text() == trial_release:
            QUEUE.unlink()
            trial.SLOTS['sync_dir'](DIR)
        print(result)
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
        result = trial.finish(DIR, root, params, active, True)
        device.write(b'V')
        if (watchdog / 'state').read_text().strip() != 'inactive':
            raise ValueError('watchdog still active')
    print(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('enroll', 'queue', 'cancel', 'stage', 'confirm'))
    parser.add_argument('release', nargs='?')
    args = parser.parse_args()
    if args.command == 'enroll':
        enroll()
    elif args.command == 'queue':
        queue(args.release)
    elif args.command == 'cancel':
        cancel(args.release)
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
