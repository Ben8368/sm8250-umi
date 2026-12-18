#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare a local, private recovery directory from the locked fnOS userland."""
import argparse
import hashlib
from pathlib import Path
import shutil
import tarfile
import tomllib

LOCK = Path(__file__).resolve().parents[2] / "distributions/fnos/sources/fnos-arm64-uefi-iso.lock"
FILES = ("docker", "dockerd", "docker-proxy")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(archive, output):
    source = tomllib.loads(LOCK.read_text())["source"]
    if archive.stat().st_size != source["trimfs_bytes"] or sha(archive) != source["trimfs_sha256"]:
        raise ValueError("Unrecognized fnOS userland")
    output.mkdir(mode=0o700)
    with tarfile.open(archive, "r|gz") as tar:
        for entry in tar:
            if entry.name.removeprefix("./") not in {f"usr/bin/{name}" for name in FILES}:
                continue
            if not entry.isfile() or not entry.mode & 0o111:
                raise ValueError(entry.name)
            target = output / Path(entry.name).name
            with tar.extractfile(entry) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            target.chmod(0o755)
            if all((output / name).exists() for name in FILES):
                break
    hashes = "".join(f"{sha(output / name)}  {name}\n" for name in FILES)
    (output / "SHA256SUMS").write_text(hashes, newline="\n")
    script = output / "restore.sh"
    script.write_text("""#!/bin/sh
set -eu
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
# Never overwrite a local installation or mix donor and upgraded binaries.
for name in docker dockerd docker-proxy; do
    path="/usr/bin/$name"
    if test -L "$path"; then exit 1; fi
    if test -e "$path"; then
        test -x "$path"
        cmp "$name" "$path"
    fi
done
for name in docker dockerd docker-proxy; do
    path="/usr/bin/$name"
    if ! test -e "$path"; then
        tmp=$(mktemp /usr/bin/.umi-docker.XXXXXXXX)
        trap 'rm -f "$tmp"' EXIT
        install -o root -g root -m 0755 "$name" "$tmp"
        cmp "$name" "$tmp"
        ln -T "$tmp" "$path"
        rm -f "$tmp"
        trap - EXIT
    fi
done
/usr/bin/docker --version
/usr/bin/dockerd --version
""", newline="\n")
    script.chmod(0o700)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.archive, args.output)
