# SPDX-License-Identifier: GPL-2.0-only
"""Reproducible compatibility steps for the experimental c1193 slot."""
import hashlib
import io
import struct
import tarfile
from pathlib import Path

MSM_ORIGINAL_SHA256 = 'b8908e99d5f957c192a0aac5962a0bf76c24bf286398e588fcc4e1298598e184'
MSM_PATCHED_SHA256 = '6b0dbb489f5602a9472edd8f5b62879cbd5cb6cd8ee377e3e69417c70f9e8510'
MSM_MODULE_PATH = 'kernel/drivers/gpu/drm/msm/msm.ko'
MSM_MAGIC = b'UMIFB002'
# str x30,[sp,#-16]!; str x0,[sp,#8]; bl drm_fb_helper_fill_info (relocated);
# ldr x1,[sp,#8]; ldr w2,[x1,#8]; orr w2,w2,#0x10; str w2,[x1,#8];
# ldr x30,[sp]; add sp,sp,#16; ret; magic marker.
MSM_TRAMPOLINE = bytes.fromhex(
    'fe0f1ff8e00700f900000094e10740f9220840b942001e32220800b9fe0340f9ff430091c0035fd6'
) + MSM_MAGIC
# This generic ZAP reaches PAS init and returns -EINVAL on Umi.
ZAP_PAS_REJECTED = '0624d84e0ecc5e08dce55e33c4e0e34a4c1221bb8b9b2716c699a2cb79fe99de'
FIRMWARE_FILES = ('qcom/a650_sqe.fw', 'qcom/a650_gmu.bin')
ZAP_UMI = 'qcom/sm8250/xiaomi/umi/a650_zap.mbn'
ZAP_RUNTIME = 'qcom/sm8250/a650_zap.mbn'
EARLY = ('ramoops', 'simpledrm', 'gcc-sm8250', 'pinctrl-sm8250', 'sm8250',
         'dispcc-sm8250', 'gpucc-sm8250', 'videocc-sm8250', 'qcom-pon', 'qcom-spmi-adc5',
         'qcom_usb_vbus-regulator', 'qcom_pmic_tcpm', 'qcom_fg', 'qcom_pm8150b_charger',
         'sd_mod', 'ufs-qcom', 'qrtr', 'libcomposite', 'usb_f_acm', 'usb_f_ncm',
         'qcom-refgen-regulator', 'umi-trial-memory', 'panel-xiaomi-umi-csot', 'msm')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def patch_msm_bytes(data):
    """Set FBINFO_VIRTFB on the c1193 msm fbdev info after drm_fb_helper_fill_info."""
    data = bytearray(data)
    if data[:4] != b'\x7fELF' or data[4] != 2:
        raise ValueError('expected a 64-bit ELF module')
    if hashlib.sha256(data).hexdigest() == MSM_PATCHED_SHA256:
        return bytes(data)
    if hashlib.sha256(data).hexdigest() != MSM_ORIGINAL_SHA256:
        raise ValueError('msm.ko differs from the verified c1193 module')
    e_shoff = struct.unpack_from('<Q', data, 0x28)[0]
    e_shentsize = struct.unpack_from('<H', data, 0x3a)[0]
    e_shnum = struct.unpack_from('<H', data, 0x3c)[0]
    if e_shentsize != 64:
        raise ValueError('unexpected section header size')
    sections = []
    for index in range(e_shnum):
        offset = e_shoff + index * 64
        sections.append([offset, *struct.unpack_from('<IIQQQQIIQQ', data, offset)])
    shstr = sections[struct.unpack_from('<H', data, 0x3e)[0]]
    for section in sections:
        start = shstr[5] + section[1]
        section.append(data[start:data.index(b'\0', start)].decode())
    text = next(s for s in sections if s[-1] == '.text')
    rela = next(s for s in sections if s[-1] == '.rela.text')
    text_off, text_size = text[5], text[6]
    if (text_off != 0x40 or text_size != 0xa8e80
            or data[text_off + 0x187b4:text_off + 0x187b8] != bytes.fromhex('00000094')):
        raise ValueError('unexpected msm fbdev probe layout')
    relocation = None
    for index in range(rela[6] // 24):
        offset = rela[5] + index * 24
        if struct.unpack_from('<Q', data, offset)[0] == 0x187b4:
            relocation = offset
            break
    if relocation is None:
        raise ValueError('missing msm fbdev fill_info relocation')
    cave = text_size
    struct.pack_into('<Q', data, relocation, cave)
    delta = cave - 0x187b4
    if not -(1 << 25) <= delta >> 2 < (1 << 25):
        raise ValueError('branch out of range')
    data[text_off + 0x187b4:text_off + 0x187b8] = struct.pack(
        '<I', 0x94000000 | ((delta >> 2) & 0x03ffffff))
    back = 0x187b8 - (cave + 16)
    code = struct.pack(
        '<IIIII', 0x94000000, 0xb9400a81, 0x321e0021, 0xb9000a81,
        0x14000000 | ((back >> 2) & 0x03ffffff)) + b'\x1f\x20\x03\xd5'
    data[text_off + text_size:text_off + text_size] = code
    for section in sections:
        if section[5] >= text_off + text_size and section[2] != 8:
            section[5] += len(code)
    text[6] += len(code)
    new_shoff = e_shoff + len(code)
    struct.pack_into('<Q', data, 0x28, new_shoff)
    for section in sections:
        struct.pack_into('<IIQQQQIIQQ', data, new_shoff + section[0] - e_shoff,
                         *section[1:11])
    if hashlib.sha256(data).hexdigest() != MSM_PATCHED_SHA256:
        raise ValueError('msm patch digest mismatch')
    return bytes(data)


def allow_stage_replace(relative, source_bytes, stage_bytes):
    if relative.as_posix() != MSM_MODULE_PATH:
        return False
    if MSM_MAGIC in source_bytes and MSM_MAGIC not in stage_bytes:
        return (stage_bytes[:4] == b'\x7fELF'
                and b'drm_fb_helper_fill_info' in stage_bytes)
    return (hashlib.sha256(source_bytes).hexdigest() == MSM_PATCHED_SHA256
            and hashlib.sha256(stage_bytes).hexdigest() == MSM_ORIGINAL_SHA256)


def _elf_sections(data):
    if data[:4] != b'\x7fELF' or data[4] != 2 or data[5] != 1:
        raise ValueError('expected a little-endian 64-bit ELF module')
    shoff = struct.unpack_from('<Q', data, 0x28)[0]
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', data, 0x3a)
    if shentsize != 64:
        raise ValueError('unexpected section header size')
    sections = []
    for index in range(shnum):
        off = shoff + index * 64
        fields = struct.unpack_from('<IIQQQQIIQQ', data, off)
        sections.append(dict(off=off, name_off=fields[0], type=fields[1], flags=fields[2],
                             addr=fields[3], offset=fields[4], size=fields[5], link=fields[6],
                             info=fields[7], align=fields[8], entsize=fields[9]))
    if shstrndx >= len(sections):
        raise ValueError('invalid section name table')
    shstr = sections[shstrndx]
    for section in sections:
        start = shstr['offset'] + section['name_off']
        section['name'] = data[start:data.index(b'\0', start)].decode()
    return sections


def patch_msm_generic(data):
    """Redirect drm_fb_helper_fill_info to a cave that sets FBINFO_VIRTFB."""
    if MSM_MAGIC in data:
        return bytes(data)
    if b'UMIFB001' in data:
        raise ValueError('msm module carries the wrong-flag legacy patch')
    sections = _elf_sections(data)
    names = {s['name']: s for s in sections}
    try:
        text, rela = names['.text'], names['.rela.text']
        symtab = sections[rela['link']]
        strtab = sections[symtab['link']]
    except (KeyError, IndexError) as exc:
        raise ValueError('missing ELF module sections') from exc
    symbols = []
    for index in range(symtab['size'] // 24):
        off = symtab['offset'] + index * 24
        st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from(
            '<IBBHQQ', data, off)
        start = strtab['offset'] + st_name
        symbols.append((data[start:data.index(b'\0', start)].decode(), st_value, st_size))
    fill = [i for i, s in enumerate(symbols) if s[0] == 'drm_fb_helper_fill_info']
    probes = [s for s in symbols if s[0] == 'msm_fbdev_driver_fbdev_probe']
    if len(fill) != 1:
        raise ValueError('missing drm_fb_helper_fill_info symbol')
    start, end = (probes[0][1], probes[0][1] + probes[0][2]) if probes else (0, text['size'])
    calls = []
    for index in range(rela['size'] // 24):
        off = rela['offset'] + index * 24
        r_offset, r_info, r_addend = struct.unpack_from('<QQq', data, off)
        if ((r_info >> 32) == fill[0] and (r_info & 0xffffffff) == 283
                and r_addend == 0 and start <= r_offset < end):
            calls.append((index, r_offset))
    if len(calls) != 1:
        raise ValueError('expected one msm fbdev fill_info call')
    reloc_index, call_off = calls[0]
    text_word = struct.unpack_from('<I', data, text['offset'] + call_off)[0]
    if call_off % 4 or text_word != 0x94000000 or text['size'] % 4:
        raise ValueError('unexpected msm fbdev call site')
    cave_off = text['size']
    delta = cave_off - call_off
    if not -(1 << 25) <= (delta >> 2) < (1 << 25):
        raise ValueError('trampoline branch out of range')
    data = bytearray(data)
    data[text['offset'] + call_off:text['offset'] + call_off + 4] = struct.pack(
        '<I', 0x94000000 | ((delta >> 2) & 0x03ffffff))
    # The relocated bl inside the trampoline now refers to drm_fb_helper_fill_info.
    struct.pack_into('<Q', data, rela['offset'] + reloc_index * 24, cave_off + 8)
    insert_at = text['offset'] + text['size']
    data[insert_at:insert_at] = MSM_TRAMPOLINE
    shift = len(MSM_TRAMPOLINE)
    for section in sections:
        if section['offset'] >= insert_at and section['type'] != 8:
            section['offset'] += shift
        if section['name'] == '.text':
            section['size'] += shift
    new_shoff = struct.unpack_from('<Q', data, 0x28)[0] + shift
    struct.pack_into('<Q', data, 0x28, new_shoff)
    for section in sections:
        struct.pack_into('<IIQQQQIIQQ', data, new_shoff + (section['off'] - (new_shoff - shift)),
                         section['name_off'], section['type'], section['flags'], section['addr'],
                         section['offset'], section['size'], section['link'], section['info'],
                         section['align'], section['entsize'])
    return bytes(data)


def patch_msm_fbdev(tree, release):
    path = tree / 'usr/lib/modules' / release / MSM_MODULE_PATH
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest == MSM_PATCHED_SHA256:
        return dict(method='fixed', original_sha256=MSM_ORIGINAL_SHA256,
                    patched_sha256=MSM_PATCHED_SHA256)
    if MSM_MAGIC in data:
        return dict(method='trampoline', original_sha256=digest, patched_sha256=digest,
                    already_patched=True)
    if digest == MSM_ORIGINAL_SHA256:
        patched, method = patch_msm_bytes(data), 'fixed'
    else:
        patched, method = patch_msm_generic(data), 'trampoline'
    path.write_bytes(patched)
    return dict(method=method, original_sha256=digest,
                patched_sha256=hashlib.sha256(patched).hexdigest())


def load_firmware(archive, expected_sha256):
    # Hash and parse one snapshot of the archive bytes so the verified bytes are
    # the ones selected for the slot even if the input path changes concurrently.
    data = Path(archive).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError('unrecognized Umi firmware archive')
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as tar:
        entries = {}
        for member in tar.getmembers():
            name = member.name.removeprefix('./')
            if member.isfile() and name.startswith('qcom/'):
                entries[name] = member
        selected = {}
        for name in FIRMWARE_FILES:
            if name not in entries or not 0 < entries[name].size <= 16 << 20:
                raise ValueError(f'missing firmware {name}')
            selected[name] = tar.extractfile(entries[name]).read()
        zap = ZAP_UMI if ZAP_UMI in entries else ZAP_RUNTIME
        if zap not in entries or not 0 < entries[zap].size <= 16 << 20:
            raise ValueError('missing Umi ZAP firmware')
        data = tar.extractfile(entries[zap]).read()
        if hashlib.sha256(data).hexdigest() == ZAP_PAS_REJECTED:
            raise ValueError('rejected generic ZAP firmware for Umi')
        selected[ZAP_RUNTIME] = data
    return selected


def _config_values(path):
    values = {}
    if not path.is_file():
        return values
    for line in path.read_text().splitlines():
        if line.startswith('CONFIG_') and '=' in line:
            key, value = line.split('=', 1)
            values[key[7:]] = value
    return values


def _kernel_symbols(path):
    symbols = {}
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) == 3:
            try:
                symbols[parts[2]] = int(parts[0], 16)
            except ValueError:
                continue
    return symbols


def _image_file_offset(image, rva):
    if image[:2] != b'MZ':
        raise ValueError('expected a PE image')
    pe = struct.unpack_from('<I', image, 0x3c)[0]
    if image[pe:pe + 4] != b'PE\0\0':
        raise ValueError('missing PE header')
    sections = struct.unpack_from('<H', image, pe + 6)[0]
    optional = struct.unpack_from('<H', image, pe + 20)[0]
    table = pe + 24 + optional
    for index in range(sections):
        offset = table + 40 * index
        _, virtual, raw_size, raw = struct.unpack_from('<IIII', image, offset + 8)
        if virtual <= rva < virtual + raw_size:
            return raw + rva - virtual
    raise ValueError('symbol is outside PE sections')


def patch_qseecom_image(image, tree, release):
    """Skip the untested QSEECOM probe on Umi for fnOS kernels that ship its allowlist loop.

    fnOS c1275 scans qcom_scm_qseecom_allowlist without stopping at the empty
    terminator and walks past the image when the machine is not in the list.
    Force qcom_scm_qseecom_get_version() to fail so qcom_scm_qseecom_init()
    returns early, matching the upstream "untested machine, skipping" policy.
    """
    tree = Path(tree)
    config = _config_values(tree / 'boot' / f'config-{release}')
    if config.get('QCOM_QSEECOM') not in ('y', 'm'):
        return bytes(image), {'enabled': False}
    symbols = _kernel_symbols(tree / 'boot' / f'System.map-{release}')
    base, target = symbols.get('_text'), symbols.get('qcom_scm_qseecom_get_version')
    if base is None or target is None:
        raise ValueError('missing qcom_scm_qseecom_get_version symbols')
    if target < base:
        raise ValueError('unexpected kernel symbol base')
    offset = _image_file_offset(image, target - base)
    data = bytearray(image)
    if struct.unpack_from('<II', data, offset) == (0xd503201f, 0xd503201f):
        offset += 8
    if struct.unpack_from('<I', data, offset)[0] == 0xd503233f:
        body = offset
    elif struct.unpack_from('<II', data, offset) == (0x12800000, 0xd65f03c0):
        return bytes(image), {'enabled': True, 'already_patched': True,
                              'symbol': 'qcom_scm_qseecom_get_version'}
    else:
        raise ValueError('unexpected qcom_scm_qseecom_get_version prologue')
    struct.pack_into('<II', data, body, 0x12800000, 0xd65f03c0)
    return bytes(data), {
        'enabled': True,
        'symbol': 'qcom_scm_qseecom_get_version',
        'offset': hex(target - base),
        'original_sha256': hashlib.sha256(image).hexdigest(),
        'patched_sha256': hashlib.sha256(data).hexdigest(),
    }


def load_firmware_tree(tree):
    root = Path(tree) / 'usr/lib/firmware'
    selected = {}
    for name in FIRMWARE_FILES:
        path = root / name
        if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 16 << 20:
            raise ValueError(f'missing firmware {name}')
        selected[name] = path.read_bytes()
    zap = next((root / name for name in (ZAP_UMI, ZAP_RUNTIME)
                if (root / name).is_file() and not (root / name).is_symlink()), None)
    if zap is None or not 0 < zap.stat().st_size <= 16 << 20:
        raise ValueError('missing Umi ZAP firmware')
    data = zap.read_bytes()
    if hashlib.sha256(data).hexdigest() == ZAP_PAS_REJECTED:
        raise ValueError('rejected generic ZAP firmware for Umi')
    selected[ZAP_RUNTIME] = data
    return selected


def install_firmware(stage, files):
    for name, data in files.items():
        path = stage / 'usr/lib/firmware' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def canonical_runtime_dtb(source, dest, output):
    import shutil
    shutil.copyfile(source, dest)
    output('fdtput', '-t', 's', str(dest), '/', 'compatible',
           'qcom,kona-mtp', 'qcom,kona', 'qcom,mtp', 'qcom,sm8250')
    if output('fdtget', '-t', 's', str(dest), '/', 'compatible') != (
            'qcom,kona-mtp qcom,kona qcom,mtp qcom,sm8250'):
        raise ValueError('failed to set canonical Umi root compatible')


def network_support_bundle(repo, destination):
    overlay = repo / 'devices/xiaomi/umi/rootfs-overlay'
    names = {'etc/NetworkManager/conf.d/90-umi-usb-setup.conf': 0o644,
             'etc/NetworkManager/dispatcher.d/90-umi-usb-network': 0o755,
             'etc/systemd/network/10-umi-usb-setup.link': 0o644,
             'usr/lib/systemd/system/umi-usb-network.service': 0o644,
             'usr/local/sbin/umi-usb-network': 0o755}
    files = {name: (overlay / name, mode) for name, mode in names.items()}
    timeout = 'etc/systemd/system/NetworkManager-wait-online.service.d/50-umi-timeout.conf'
    files[timeout] = (repo / 'distributions/fnos/overlays/c1193' / timeout, 0o644)
    digests = {}
    with tarfile.open(destination, 'x') as tar:
        for name, (path, mode) in files.items():
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'missing safe USB network support file: {name}')
            data = path.read_bytes()
            member = tarfile.TarInfo(name)
            member.mode = mode
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
            digests[name] = hashlib.sha256(data).hexdigest()
    return digests
