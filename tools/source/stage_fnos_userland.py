#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Discover the current fnOS ARM ISO and stage its root trimfs archive."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from fnos_download_page import discover_latest, fetch_latest_metadata

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "distributions/fnos/sources/fnos-arm64-uefi-iso.lock"
SECTOR = 2048
SIGN_ENDPOINT = "https://fnnas.com/asset/download-sign"
def read_lock(path=LOCK):
    with path.open("rb") as stream:
        lock = tomllib.load(stream)["source"]
    for key in ("artifact", "trimfs_archive"):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", lock[key]):
            raise ValueError(f"Invalid locked filename: {key}")
    for key in ("sha256", "trimfs_sha256"):
        if not re.fullmatch(r"[0-9a-f]{64}", lock[key]):
            raise ValueError(f"Invalid locked digest: {key}")
    for key in ("bytes", "trimfs_bytes"):
        if type(lock[key]) is not int or lock[key] <= 0:
            raise ValueError(f"Invalid locked size: {key}")
    url = urlsplit(lock["direct_url"])
    if (url.scheme != "https" or url.netloc != "iso.liveupdate.fnnas.com"
            or url.query or url.fragment or url.path.rsplit("/", 1)[-1] != lock["artifact"]):
        raise ValueError("Invalid official ISO URL")
    return lock


def copy_checked(source, destination, size, digest):
    hashed = hashlib.sha256()
    remaining = size
    while remaining:
        data = source.read(min(1024 * 1024, remaining))
        if not data:
            raise ValueError("Input ended before the locked size")
        destination.write(data)
        hashed.update(data)
        remaining -= len(data)
    if source.read(1) or hashed.hexdigest() != digest:
        raise ValueError("Input size or SHA-256 differs from the lock")


def verify(path, size, digest):
    with path.open("rb") as stream:
        verify_stream(stream, size, digest, path)


def verify_stream(stream, size, digest, label):
    if os.fstat(stream.fileno()).st_size != size:
        raise ValueError(f"Size mismatch: {label}")
    stream.seek(0)
    if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch: {label}")
    stream.seek(0)


def write_source(output, record):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=output,
                                     delete=False) as temporary:
        temp_path = Path(temporary.name)
        json.dump(record, temporary, indent=2)
        temporary.write("\n")
        temporary.flush()
        os.fsync(temporary.fileno())
    try:
        temp_path.replace(output / "source.json")
    finally:
        temp_path.unlink(missing_ok=True)


def signed_download_url(official_url):
    """Use the same public download-sign request as the fnOS download page."""
    body = json.dumps({"url": official_url}, separators=(",", ":"), ensure_ascii=False).encode()
    nonce = str(100000 + secrets.randbelow(900000))
    timestamp = str(int(time.time() * 1000))
    md5 = lambda data: hashlib.md5(data).hexdigest()
    # These public client constants are used by fnnas.com for its request checksum.
    parts = ("NDzZTVxnRKP8Z0jXg1VAMonaG8akvh", "/asset/download-sign", nonce,
             timestamp, md5(body), "4fac7e99-ef43-4b6c-9ca8-5bbca4a4210e")
    signature = md5("_".join(parts).encode())
    request = urllib.request.Request(
        SIGN_ENDPOINT, data=body, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0",
                 "Referer": "https://fnnas.com/download-arm",
                 "authx": f"nonce={nonce}&timestamp={timestamp}&sign={signature}"})
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)["url"]
    original, signed = urlsplit(official_url), urlsplit(result)
    if (signed.scheme, signed.netloc, signed.path) != (original.scheme, original.netloc, original.path):
        raise ValueError("Download service returned an unexpected URL")
    return result


def open_download(official_url):
    signed = signed_download_url(official_url)
    try:
        return urllib.request.urlopen(urllib.request.Request(signed, headers={"User-Agent": "Mozilla/5.0"}),
                                      timeout=60)
    except urllib.error.HTTPError as error:
        raise ValueError(f"ISO download returned HTTP {error.code}") from None
    except urllib.error.URLError:
        raise ValueError("ISO download connection failed") from None


def root_extent(stream, name, iso_size):
    """Locate a single-extent file in the ISO9660 primary root directory."""
    root = None
    for sector in range(16, 80):
        stream.seek(sector * SECTOR)
        descriptor = stream.read(SECTOR)
        if len(descriptor) != SECTOR or descriptor[1:6] != b"CD001":
            raise ValueError("Invalid ISO9660 volume descriptor")
        if descriptor[0] == 1:
            if int.from_bytes(descriptor[128:130], "little") != SECTOR:
                raise ValueError("Unsupported ISO9660 block size")
            root = descriptor[156:190]
            break
        if descriptor[0] == 255:
            break
    if root is None or root[0] < 34:
        raise ValueError("ISO9660 primary root directory not found")
    start = int.from_bytes(root[2:6], "little") * SECTOR
    size = int.from_bytes(root[10:14], "little")
    if not 0 < size <= 64 * 1024 * 1024 or start + size > iso_size:
        raise ValueError("Invalid ISO9660 root directory extent")
    stream.seek(start)
    directory = stream.read(size)
    matches = []
    offset = 0
    while offset < len(directory):
        length = directory[offset]
        if length == 0:
            offset = (offset // SECTOR + 1) * SECTOR
            continue
        record = directory[offset:offset + length]
        if (length < 34 or len(record) != length or offset % SECTOR + length > SECTOR
                or 33 + record[32] > length):
            raise ValueError("Invalid ISO9660 directory record")
        filename = record[33:33 + record[32]].split(b";", 1)[0]
        if filename.lower() == name.lower().encode("ascii"):
            if record[25] & (2 | 128):
                raise ValueError("Directory or multi-extent archive is unsupported")
            position = int.from_bytes(record[2:6], "little") * SECTOR
            length_bytes = int.from_bytes(record[10:14], "little")
            if position + length_bytes > iso_size:
                raise ValueError("Archive extent exceeds ISO size")
            matches.append((position, length_bytes))
        offset += length
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one root file named {name}")
    return matches[0]


def stage(lock, output, iso=None):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    if iso is None:
        iso = output / lock["artifact"]
        if not iso.exists():
            with tempfile.NamedTemporaryFile(dir=output, delete=False) as temp:
                temporary = Path(temp.name)
            try:
                with open_download(lock["direct_url"]) as source:
                    with temporary.open("wb") as target:
                        copy_checked(source, target, lock["bytes"], lock["sha256"])
                temporary.replace(iso)
            finally:
                temporary.unlink(missing_ok=True)
    archive = output / lock["trimfs_archive"]
    with iso.open("rb") as source:
        verify_stream(source, lock["bytes"], lock["sha256"], iso)
        if archive.exists():
            verify(archive, lock["trimfs_bytes"], lock["trimfs_sha256"])
        else:
            extract_archive_stream(source, archive, os.fstat(source.fileno()).st_size,
                                   lock["trimfs_bytes"], lock["trimfs_sha256"])
    record = {"direct_url": lock.get("direct_url", ""), "artifact": lock.get("artifact", iso.name),
              "official_md5": lock.get("official_md5", ""), "iso_sha256": lock["sha256"],
              "iso_bytes": lock["bytes"], "trimfs_sha256": lock["trimfs_sha256"],
              "trimfs_bytes": lock["trimfs_bytes"], "matches_project_lock": True}
    write_source(output, record)
    return archive


def extract_archive(iso, archive, expected_size=None, expected_sha=None):
    with iso.open("rb") as source:
        return extract_archive_stream(source, archive, os.fstat(source.fileno()).st_size,
                                      expected_size, expected_sha)


def extract_archive_stream(source, archive, iso_size, expected_size=None, expected_sha=None):
    position, size = root_extent(source, "trimfs.tgz", iso_size)
    if expected_size is not None and size != expected_size:
        raise ValueError("ISO archive size differs from the lock")
    source.seek(position)
    # Copy exactly the extent without reading the next ISO block.
    with tempfile.NamedTemporaryFile(dir=archive.parent, delete=False) as temp:
        temporary = Path(temp.name)
    try:
        with temporary.open("wb") as target:
            remaining = size
            hashed = hashlib.sha256()
            while remaining:
                data = source.read(min(1024 * 1024, remaining))
                if not data:
                    raise ValueError("Truncated ISO archive extent")
                target.write(data)
                hashed.update(data)
                remaining -= len(data)
        digest = hashed.hexdigest()
        if expected_sha is not None and digest != expected_sha:
            raise ValueError("Extracted archive SHA-256 differs from the lock")
        temporary.replace(archive)
    finally:
        temporary.unlink(missing_ok=True)
    return size, digest


def iso_digests(path):
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with path.open("rb") as stream:
        while data := stream.read(1024 * 1024):
            sha.update(data)
            md5.update(data)
    return sha.hexdigest(), md5.hexdigest()


def stage_latest(metadata, output, lock):
    output = Path(output).resolve()
    artifact = metadata.get("artifact", "")
    direct_url = urlsplit(metadata.get("direct_url", ""))
    official_md5 = metadata.get("official_md5", "")
    stem = Path(artifact).stem
    if (not re.fullmatch(r"[A-Za-z0-9_.-]+\.iso", artifact) or stem in ("", ".", "..")
            or not re.fullmatch(r"[0-9a-f]{32}", official_md5)
            or direct_url.scheme != "https" or direct_url.netloc != "iso.liveupdate.fnnas.com"
            or not direct_url.path.startswith("/arm/iso/")
            or direct_url.path.rsplit("/", 1)[-1] != artifact
            or direct_url.query or direct_url.fragment):
        raise ValueError("Invalid official ISO metadata")
    if (metadata["direct_url"] == lock["direct_url"] and
            official_md5 == lock["official_md5"]):
        return stage(lock, output / "locked")

    cache = output / stem
    if not cache.resolve().is_relative_to(output) or cache.resolve() == output:
        raise ValueError("Candidate ISO cache escapes the output directory")
    cache.mkdir(parents=True, exist_ok=True)
    cache = cache.resolve()
    if not cache.is_relative_to(output):
        raise ValueError("Candidate ISO cache escapes the output directory")
    temporary = Path(tempfile.mkdtemp(prefix=".staging-", dir=cache))
    try:
        iso = temporary / artifact
        with open_download(metadata["direct_url"]) as source, iso.open("wb") as target:
            sha, md5 = hashlib.sha256(), hashlib.md5()
            total = 0
            while data := source.read(1024 * 1024):
                total += len(data)
                if total > 32 * 1024**3:
                    raise ValueError("ISO exceeds download size limit")
                target.write(data)
                sha.update(data)
                md5.update(data)
            target.flush()
            os.fsync(target.fileno())
        if md5.hexdigest() != official_md5:
            raise ValueError("ISO MD5 differs from the official page")
        iso_sha = sha.hexdigest()
        record = {**metadata, "iso_sha256": iso_sha, "iso_bytes": total,
                  "trimfs_sha256": "", "trimfs_bytes": 0,
                  "matches_project_lock": False}
        archive = temporary / "trimfs.tgz"
        with iso.open("rb") as source:
            size, digest = extract_archive_stream(source, archive, total)
        record["trimfs_sha256"], record["trimfs_bytes"] = digest, size
        write_source(temporary, record)

        published = cache / iso_sha
        if not published.resolve().is_relative_to(cache):
            raise ValueError("Candidate generation escapes the output directory")
        if published.exists():
            verify(published / "trimfs.tgz", size, digest)
            existing = json.loads((published / "source.json").read_text(encoding="utf-8"))
            if existing != record:
                raise ValueError("Cached candidate metadata differs from verified ISO")
            return published / "trimfs.tgz"
        temporary.rename(published)
        return published / "trimfs.tgz"
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iso", type=Path, help="Use an existing ISO matching the project lock")
    parser.add_argument("--locked", action="store_true", help="Use only the project-locked ISO")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "out/fnos-userland",
                        help="Private cache outside tracked source files")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if output.is_relative_to(ROOT) and not output.is_relative_to(ROOT / "out"):
        parser.error("Use the ignored out/ directory or a location outside the repository")
    try:
        lock = read_lock()
        if args.locked or args.iso:
            print(stage(lock, output / "locked", args.iso))
        else:
            print(stage_latest(fetch_latest_metadata(), output, lock))
    except (OSError, ValueError, KeyError, urllib.error.URLError) as error:
        parser.exit(1, f"fnOS userland staging failed: {error}\n")


if __name__ == "__main__":
    main()
