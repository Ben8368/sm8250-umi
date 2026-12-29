# SPDX-License-Identifier: GPL-2.0-only
"""Publish an unlocked ISO candidate only after checking the downloaded bytes."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

from fnos_iso import extract_archive_stream


def stage_candidate(metadata, output, stem, *, open_download, verify, write_source):
    artifact = metadata["artifact"]
    official_md5 = metadata["official_md5"]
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
