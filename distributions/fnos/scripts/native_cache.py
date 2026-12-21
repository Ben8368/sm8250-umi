# SPDX-License-Identifier: GPL-2.0-only
"""Private, atomic content-addressed storage for native image inputs."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import platform
import stat
import subprocess
import tempfile

from base_image import digest


def check_input(path, expected):
    if not path.is_file() or digest(path, "sha256") != expected:
        raise ValueError(f"SHA-256 mismatch: {path.name}")


def file_hashes(directory, names):
    return {name: digest(directory / name, "sha256") for name in names}


def tool_versions(names):
    versions = {"host": platform.machine(), "python": platform.python_version()}
    for name in names:
        output = subprocess.check_output([name, "--version"], text=True, env={**os.environ, "LC_ALL": "C"})
        versions[name] = output.splitlines()[0]
    return versions


def tree_digest(root):
    """Include ownership, links, content, ACLs, capabilities and other xattrs."""
    result = hashlib.sha256()
    links = {}

    def visit(path):
        info = path.lstat()
        mode = info.st_mode
        relative = str(path.relative_to(root))
        attrs = {name: os.getxattr(path, name, follow_symlinks=False).hex()
                 for name in sorted(os.listxattr(path, follow_symlinks=False))}
        data = None
        if stat.S_ISREG(mode):
            first = links.setdefault((info.st_dev, info.st_ino), relative) if info.st_nlink > 1 else relative
            data = ["link", first] if first != relative else ["file", digest(path, "sha256")]
        elif stat.S_ISLNK(mode):
            data = os.readlink(path)
        elif not stat.S_ISDIR(mode):
            raise ValueError(f"Unexpected special file in cache: {relative}")
        fields = [relative, mode, info.st_uid, info.st_gid, info.st_mtime_ns, attrs, data]
        result.update(json.dumps(fields, ensure_ascii=True).encode("ascii") + b"\n")
        if stat.S_ISDIR(mode):
            for child in sorted(path.iterdir()):
                visit(child)

    visit(root)
    return result.hexdigest()


def cache_root():
    directory = Path(os.environ.get("FNOS_CACHE_DIR", "/var/cache/sm8250-umi/fnos"))
    if not directory.is_absolute() or directory == Path("/"):
        raise ValueError("FNOS_CACHE_DIR must be a private absolute path")
    if directory.resolve() != directory:
        raise ValueError("FNOS_CACHE_DIR must not contain symlinks or traversal")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Use an owner-only FNOS_CACHE_DIR (0700), without symlinks")
    return directory


def matches(entry, inputs):
    try:
        manifest = entry / "manifest.json"
        payload = entry / "payload"
        if (entry.is_symlink() or manifest.is_symlink() or not manifest.is_file()
                or payload.is_symlink() or not payload.is_dir()):
            return False
        record = json.loads(manifest.read_text())
        return (isinstance(record, dict) and record.get("inputs") == inputs
                and record.get("sha256") == tree_digest(payload))
    except (ValueError, OSError):
        return False


@contextmanager
def cached_tree(kind, inputs, populate):
    import fcntl

    key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    directory = cache_root() / kind
    directory.mkdir(exist_ok=True)
    if directory.is_symlink():
        raise ValueError("Unsafe cache namespace")
    entry = directory / key
    with (directory / f"{key}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if matches(entry, inputs):
            print(f"{kind} cache hit: {key}", flush=True)
        else:
            print(f"{kind} cache miss: {key}", flush=True)
            with tempfile.TemporaryDirectory(dir=directory, prefix=".building-") as scratch:
                pending = Path(scratch) / "entry"
                payload = pending / "payload"
                payload.mkdir(parents=True)
                populate(payload)
                record = {"inputs": inputs, "sha256": tree_digest(payload)}
                (pending / "manifest.json").write_text(json.dumps(record, sort_keys=True) + "\n")
                if entry.exists() or entry.is_symlink():
                    entry.rename(Path(scratch) / "invalid")
                pending.rename(entry)
        yield entry / "payload"


def clone_tree(source, target):
    if target.exists() or target.is_symlink() or target.resolve().is_relative_to(source.resolve()):
        raise ValueError("Use a new staging directory outside the cache entry")
    subprocess.run(["cp", "-aT", "--reflink=auto", "--preserve=xattr", "--", source, target], check=True)
