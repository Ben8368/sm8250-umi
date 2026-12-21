#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reuse the locked fnOS ARM userland or explicitly discover a newer ISO."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from fnos_iso import SECTOR, extract_archive, extract_archive_stream, root_extent
from fnos_download_page import discover_latest, fetch_latest_metadata

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "distributions/fnos/sources/fnos-arm64-uefi-iso.lock"
SIGN_ENDPOINT = "https://fnnas.com/asset/download-sign"
RELEASE_REPO = "Ben8368/sm8250-umi"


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


def stage_locked(lock, output):
    """Use local bytes first, then the versioned draft, then the official ISO."""
    tag = f"fnos-userland-{lock['version']}-iso-{lock['sha256'][:8]}"
    if not re.fullmatch(r"fnos-userland-[0-9.]+-iso-[a-f0-9]{8}", tag):
        raise ValueError("Invalid userland release tag")
    output = output.resolve()
    cache = output / "locked"
    name = lock["trimfs_archive"]
    paths = (output / tag, output / "releases" / tag, cache, output)
    for path in paths:
        archive = path / name
        if archive.exists():
            verify(archive, lock["trimfs_bytes"], lock["trimfs_sha256"])
            write_source(path, locked_record(lock, lock["artifact"]))
            print(f"Verified local userland: {archive}", file=sys.stderr)
            return archive
    for path in paths:
        iso = path / lock["artifact"]
        if iso.is_file():
            return stage(lock, cache, iso)
    gh = shutil.which("gh") or shutil.which("gh.exe")
    if gh:
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as folder:
            temporary = Path(folder) / name
            with temporary.open("xb") as stream:
                os.chmod(temporary, 0o600)
                result = subprocess.run(
                    [gh, "release", "download", tag, "-R", RELEASE_REPO,
                     "--pattern", name, "--output", "-"], stdout=stream,
                    stderr=subprocess.DEVNULL, env={**os.environ, "GH_PROMPT_DISABLED": "1"})
            if result.returncode == 0:
                verify(temporary, lock["trimfs_bytes"], lock["trimfs_sha256"])
                temporary.replace(cache / name)
                write_source(cache, {**locked_record(lock, lock["artifact"]),
                                      "release": f"{RELEASE_REPO}/{tag}"})
                print(f"Verified release userland: {tag}", file=sys.stderr)
                return cache / name
    print(f"Release {tag} unavailable, using the locked official ISO", file=sys.stderr)
    return stage(lock, cache)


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
    write_source(output, locked_record(lock, iso.name))
    return archive


def locked_record(lock, filename):
    return {"direct_url": lock.get("direct_url", ""), "artifact": lock.get("artifact", filename),
              "official_md5": lock.get("official_md5", ""), "iso_sha256": lock["sha256"],
              "iso_bytes": lock["bytes"], "trimfs_sha256": lock["trimfs_sha256"],
              "trimfs_bytes": lock["trimfs_bytes"], "matches_project_lock": True}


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
        return stage_locked(lock, output)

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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--iso", type=Path, help="Use an existing ISO matching the project lock")
    mode.add_argument("--locked", action="store_true", help="Use the project-locked userland (default)")
    mode.add_argument("--latest", action="store_true", help="Discover the current official ISO")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "out/fnos-userland",
                        help="Private cache outside tracked source files")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if output.is_relative_to(ROOT) and not output.is_relative_to(ROOT / "out"):
        parser.error("Use the ignored out/ directory or a location outside the repository")
    try:
        lock = read_lock()
        if args.iso:
            print(stage(lock, output / "locked", args.iso))
        elif args.latest:
            print(stage_latest(fetch_latest_metadata(), output, lock))
        else:
            print(stage_locked(lock, output))
    except (OSError, ValueError, KeyError, urllib.error.URLError) as error:
        parser.exit(1, f"fnOS userland staging failed: {error}\n")


if __name__ == "__main__":
    main()
