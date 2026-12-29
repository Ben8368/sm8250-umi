# SPDX-License-Identifier: GPL-2.0-only
"""Prepare a Umi U-Boot slot initramfs from an installed fnOS kernel tree."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess

if "/usr/sbin" not in os.environ.get("PATH", ""):
    os.environ["PATH"] = "/usr/sbin:/sbin:" + os.environ.get("PATH", "")

HERE = Path(__file__).resolve().parent
COMPAT = runpy.run_path(str(HERE / 'umi_official_compat.py'))
BSP = runpy.run_path(str(HERE / 'official_c1193_bsp.py'))


def sha(path):
    with Path(path).open('rb') as stream:
        import hashlib
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def output(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def builtin_names(tree, release):
    path = Path(tree) / 'usr/lib/modules' / release / 'modules.builtin'
    if not path.is_file():
        return set()
    return {Path(line).stem.replace('-', '_')
            for line in path.read_text().splitlines() if line.strip()}


def is_builtin(tree, release, name):
    tree = Path(tree)
    if name.replace('-', '_') in builtin_names(tree, release):
        return True
    symbol = BSP['CONFIG_SYMBOLS'].get(name)
    config = BSP['config_values'](tree / 'boot' / f'config-{release}')
    if symbol and config.get(symbol) == 'y':
        return True
    compat = BSP['NAMES'].get(name)
    if not compat:
        return False
    modinfo = tree / 'usr/lib/modules' / release / 'modules.builtin.modinfo'
    return modinfo.is_file() and f'C{compat}C' in modinfo.read_text(errors='replace')


def module_dependencies(tree, release, name):
    tree = Path(tree)
    base = tree / 'usr/lib/modules' / release
    builtins = builtin_names(tree, release)
    proc = subprocess.run(['modprobe', '-C', '/dev/null', '-d', str(tree), '-S', release,
                           '--show-depends', name], text=True, capture_output=True)
    lines = proc.stdout.splitlines()
    if proc.returncode or not lines:
        if name.replace('-', '_') in builtins:
            return
        raise ValueError(f'missing module {name}: {proc.stderr.strip()}')
    resolved_base = base.resolve()
    for line in lines:
        kind, _, path = line.partition(' ')
        if kind == 'builtin' and path.strip().replace('-', '_') in builtins:
            continue
        file = Path(path.strip()).resolve()
        if (kind != 'insmod' or not file.is_relative_to(resolved_base)
                or not file.is_file()
                or output('modinfo', '-F', 'vermagic', file).split()[0] != release):
            raise ValueError(f'unexpected dependency {line}')
        yield file.relative_to(resolved_base)


def prepare_early_modules(tree, release, stage, *, trial=False):
    tree = Path(tree)
    source = tree / 'usr/lib/modules' / release
    base = stage / 'usr/lib/modules' / release
    active = [name for name in COMPAT['EARLY'] if not is_builtin(tree, release, name)]
    if trial and not is_builtin(tree, release, 'qcom-wdt'):
        active.insert(0, 'qcom-wdt')
    dependencies = set()
    for name in active:
        dependencies.update(module_dependencies(tree, release, name))
    for relative in sorted(dependencies):
        path = base / relative
        src = source / relative
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, path)
        elif sha(path) != sha(src):
            if COMPAT['allow_stage_replace'](relative, src.read_bytes(), path.read_bytes()):
                shutil.copyfile(src, path)
                path.chmod(0o644)
            else:
                raise ValueError(f'inconsistent initrd module {relative}')
    modules = stage / 'conf/modules'
    modules.parent.mkdir(parents=True, exist_ok=True)
    original = modules.read_text() if modules.is_file() else ''
    prefix = '\n'.join(active)
    modules.write_text(prefix + '\n' + (original if original.endswith('\n') or not original
                                        else original + '\n'))
    subprocess.run(['depmod', '-b', str(stage), release], check=True)
    for name in active:
        if (set(module_dependencies(tree, release, name))
                != set(module_dependencies(stage, release, name))):
            raise ValueError(f'incomplete initrd dependency closure for {name}')
    return active, sorted(str(path) for path in dependencies)


def install_trial_guard(stage):
    # A promoted slot reuses this initramfs. Never arm on a stable boot.
    init = stage / 'init'
    if init.is_symlink() or not init.is_file():
        raise ValueError('missing regular trial init')
    original = init.read_bytes()
    anchor = b'\nload_modules\n'
    if original.count(anchor) != 1 or b'umi-trial-request/guard' in original:
        raise ValueError('unknown trial initramfs module loading sequence')
    hook = br'''
umi_arm_guard() {
    guard=/sys/class/misc/umi-trial-request/guard
    slot= trial= policy=
    for arg in $(cat /proc/cmdline); do
        case "$arg" in
            umi.slot=*) slot=${arg#*=} ;;
            umi.trial=*) trial=${arg#*=} ;;
            umi.policy=*) policy=${arg#*=} ;;
        esac
    done
    [ -n "$trial" ] || return 0
    [ "$policy" = trial1 ] && [ "$slot" = "$trial" ] &&
        printf '+ %s\n' "$trial" > "$guard" &&
        [ "$(cat "$guard")" = "$trial" ]
}
if ! umi_arm_guard; then
    echo 'Umi: cannot arm trial deadline, returning to stable slot' >/dev/kmsg
    reboot -f
    exit 1
fi
'''
    init.write_bytes(original.replace(anchor, anchor + hook))


def unpack(initrd, stage):
    with Path(initrd).open('rb') as stream:
        magic = stream.read(6)
    if magic[:4] == b'\x28\xb5\x2f\xfd':
        decompress = ['zstd', '-dc']
    elif magic[:2] == b'\x1f\x8b':
        decompress = ['gzip', '-dc']
    elif magic == b'\xfd7zXZ\x00':
        decompress = ['xz', '-dc']
    else:
        raise ValueError('unrecognized initrd compression')
    with subprocess.Popen(decompress + [str(initrd)], stdout=subprocess.PIPE) as proc:
        subprocess.run(['cpio', '--quiet', '-idm', '--no-absolute-filenames'],
                       stdin=proc.stdout, cwd=stage, check=True)
        if proc.wait():
            raise ValueError('initrd decompression failed')


def normalize_mtimes(stage):
    for path in [stage, *stage.rglob('*')]:
        try:
            os.utime(path, (0, 0), follow_symlinks=False)
        except OSError:
            pass


def repack(stage, dest):
    normalize_mtimes(stage)
    subprocess.run(['bash', '-euo', 'pipefail', '-c',
                    'find . -print0 | LC_ALL=C sort -z | cpio --quiet --reproducible -o -0 -H newc '
                    '--owner=0:0 | zstd -q -3 -T2 -o "$1"', 'pack', str(dest)],
                   cwd=stage, check=True)
    return output('bash', '-euo', 'pipefail', '-c',
                  'zstd -dc "$1" | cpio --quiet -it', 'list', str(dest)).splitlines()


def build_ramdisk(initrd, tree, release, firmware, dest, work, *, trial=False):
    stage = Path(work) / 'initrd'
    stage.mkdir()
    unpack(initrd, stage)
    base = stage / 'usr/lib/modules' / release
    if (stage / 'lib/modules').resolve() != base.parent or not (base / 'modules.order').is_file():
        raise ValueError('unexpected initrd layout')
    prepare_early_modules(tree, release, stage, trial=trial)
    if trial:
        install_trial_guard(stage)
    COMPAT['install_firmware'](stage, firmware)
    listing = repack(stage, dest)
    extra = [str(path.relative_to(stage)) for path in (base / 'extra').glob('*.ko')]
    required = ['init', 'conf/modules', *[f'usr/lib/firmware/{name}' for name in firmware], *extra]
    for path in required:
        if path not in listing:
            raise ValueError(f'initrd omitted {path}')
