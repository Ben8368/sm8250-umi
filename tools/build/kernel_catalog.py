# SPDX-License-Identifier: GPL-2.0-only
"""Validate Umi kernel release evidence and consume published assets."""
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from kernel_package import HASH, PROFILE_RATE, SHA, VERSION, sha256, unpack_kernel


DEFAULT_BRANCH = "main"


def release_api(repo, path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "sm8250-umi-kernel"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"https://api.github.com/repos/{repo}/{path}", headers=headers)
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def tag_for(version, source):
    return f"umi-kernel-{version}-csot-{source}"


def acceptance_record(record, context):
    required = {"source_commit", "linux_commit", "profile", "package_sha256"}
    if context.get("build_origin") == "local":
        required.add("build_origin")
        if {"run_id", "run_attempt"} & record.keys():
            raise ValueError("A local build must not claim a CI run")
    else:
        required.update(("run_id", "run_attempt"))
    if any(record.get(key) != context[key] for key in required):
        raise ValueError("Acceptance does not identify the exact build and package")
    if (record["result"] != "pass" or record["device"] != "xiaomi-umi"
            or record["method"] not in {"fastboot-boot", "native-fastboot-flash"} or record["scope"] != "kernel"
            or not record["operator"].strip() or not record["tested_at"].strip()
            or not re.fullmatch(HASH, record["evidence_sha256"])):
        raise ValueError("Missing passed physical Umi kernel acceptance")
    if record["method"] == "native-fastboot-flash":
        if (type(record["dtbo_index"]) is not int or record["dtbo_index"] < 0
                or any(not re.fullmatch(HASH, record[key]) for key in
                       ("dtbo_sha256", "boot_sha256", "rootfs_sha256"))):
            raise ValueError("Native acceptance must identify the installed image pair and stock DTBO")


def verify_evidence(record, context, text):
    release = f"{context['version']}-csot-sm8250"
    package = context["package_sha256"]
    if record["method"] == "native-fastboot-flash":
        expected = {f"UMI_NATIVE: {key}={record[key]}" for key in
                    ("dtbo_index", "dtbo_sha256", "boot_sha256", "rootfs_sha256")}
        expected.update((f"UMI_NATIVE: kernel={release}", f"UMI_NATIVE: artifact_sha256={package}",
                         "UMI_NATIVE: recovery=fastboot-to-fnos"))
    else:
        expected = {f"UMI_PROBE: PID1 kernel={release}", f"UMI_PROBE: artifact_sha256={package}",
                    "UMI_PROBE_REPORT_END", "Android sys.boot_completed=1"}
    if not expected <= set(text.splitlines()):
        raise ValueError(f"Evidence is incomplete for {record['method']}")


def describe_release(repo, release, rate, requested, source_repo=None, source_branch=DEFAULT_BRANCH):
    prefix = "umi-kernel-"
    if release["draft"] or release["prerelease"] or not release["tag_name"].startswith(prefix):
        return None
    data = json.loads(release["body"])
    version, source = data["version"], data["source_commit"]
    ci = (data.get("schema") == 1 and "build_origin" not in data
          and all(type(data.get(key)) is int and data[key] >= 1 for key in ("run_id", "run_attempt")))
    local = (data.get("schema") == 2 and data.get("build_origin") == "local"
             and not ({"run_id", "run_attempt"} & data.keys()))
    if (not (ci or local) or data["repository"].casefold() != repo.casefold()
            or data["build_repository"].casefold() != (source_repo or repo).casefold() or data["branch"] != source_branch
            or not re.fullmatch(VERSION, version) or (requested != "auto" and version != requested)
            or not re.fullmatch(SHA, source) or not re.fullmatch(SHA, data["linux_commit"])
            or not re.fullmatch(HASH, data["patches_sha256"]) or PROFILE_RATE.get(data["profile"]) != rate
            or release["tag_name"] != tag_for(version, source)):
        return None
    acceptance_record(data["acceptance"], data)
    assets = {asset["name"]: asset for asset in release["assets"] if asset["state"] == "uploaded"}
    package = assets[f"{version}-qualcomm-sm8250-xiaomi-umi-csot.tar.gz"]
    if (not re.fullmatch(HASH, data["package_sha256"])
            or package["digest"] != f"sha256:{data['package_sha256']}"
            or assets["device-evidence.log"]["digest"] != f"sha256:{data['acceptance']['evidence_sha256']}"):
        return None
    tag = release_api(repo, f"git/ref/tags/{release['tag_name']}")["object"]
    if tag["type"] != "commit" or tag["sha"] != source:
        return None
    return version, package, release["tag_name"], data


def select_asset(repo, rate, version, source_repo=None, source_branch=DEFAULT_BRANCH):
    candidates = []
    page = 1
    while True:
        releases = release_api(repo, f"releases?per_page=100&page={page}")
        for release in releases:
            try:
                candidate = describe_release(repo, release, rate, version, source_repo, source_branch)
            except (KeyError, TypeError, ValueError):
                continue
            except HTTPError as error:
                if error.code != 404:
                    raise
                continue
            if candidate:
                candidates.append(candidate)
        if len(releases) < 100:
            break
        page += 1
    if not candidates:
        raise ValueError(f"{repo} has no accepted Umi CSOT {rate} Hz kernel for {version}")
    # REST returns newest releases first. For the same version prefer the first eligible promotion.
    return max(candidates, key=lambda item: tuple(map(int, item[0].split("."))))


def fetch(repo, version, rate, asset, tag, provenance, output):
    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists: {output}")
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError(f"GitHub did not provide a SHA-256 digest for {asset['name']}")
    url = f"https://github.com/{repo}/releases/download/{tag}/{asset['name']}"
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        bundle = Path(work) / asset["name"]
        with urlopen(url, timeout=120) as response, bundle.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        if bundle.stat().st_size != asset["size"] or f"sha256:{sha256(bundle)}" != digest:
            raise ValueError(f"Release asset digest or size mismatch: {asset['name']}")
        unpacked = Path(work) / "kernel"
        unpack_kernel(bundle, version, rate, provenance, unpacked)
        (unpacked / "promotion.json").write_text(json.dumps({**provenance, "tag": tag}, indent=2) + "\n")
        unpacked.rename(output)
