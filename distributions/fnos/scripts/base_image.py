"""Read-only guestfs helpers for validating generated Umi RootFS images."""
from contextlib import closing, contextmanager
from hashlib import file_digest
from pathlib import Path


MOUNT_OPTIONS = {"ext4": "ro,noload", "btrfs": "ro"}


def digest(path, algorithm):
    with Path(path).open("rb") as stream:
        return file_digest(stream, algorithm).hexdigest()


@contextmanager
def mounted(guest, part, subvolume=None):
    options = MOUNT_OPTIONS[part["filesystem"]]
    if subvolume is not None:
        options += f",subvolid={subvolume}"
    guest.mount_options(options, part["device"], "/")
    try:
        yield
    finally:
        guest.umount_all()


def inventory(guest):
    architecture = guest.file_architecture("/usr/bin/dpkg")
    if architecture not in {"aarch64", "arm64"}:
        raise ValueError(f"expected ARM64 dpkg ELF, found {architecture}")
    fstab = guest.cat("/etc/fstab") if guest.is_file("/etc/fstab", followsymlinks=True) else None
    modules = [name for name in guest.ls("/lib/modules")
               if guest.is_dir(f"/lib/modules/{name}", followsymlinks=True)] \
              if guest.is_dir("/lib/modules", followsymlinks=True) else []
    return {"fstab": fstab}, [], [], sorted(modules)


@contextmanager
def open_disk(image):
    try:
        import guestfs
    except ImportError as exc:
        raise ValueError("install python3-guestfs on Linux and use its system Python") from exc

    with closing(guestfs.GuestFS(python_return_dict=True)) as guest:
        guest.add_drive_opts(str(Path(image).resolve(strict=True)), readonly=True, format="raw")
        guest.launch()
        yield guest, image
