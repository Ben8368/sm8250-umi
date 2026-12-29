"""Package built Umi kernels and select the latest promoted release."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
from urllib.parse import quote

from kernel_catalog import (
    DEFAULT_BRANCH, acceptance_record, describe_release, fetch, release_api,
    select_asset, tag_for, verify_evidence,
)
from kernel_package import (
    ASSET, HASH, LOCAL_PROFILE_RATE, PROFILE_RATE, SHA, VERSION, fetch_local,
    open_local_package, pack, sha256, unpack_kernel,
)


REPOSITORY = r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+"
WORKFLOW = ".github/workflows/build-kernel.yml"


def gh(*arguments):
    return subprocess.check_output(["gh", *arguments], encoding="utf-8").strip()


def check_run(args):
    if args.profile not in PROFILE_RATE or not re.fullmatch(SHA, args.source):
        raise ValueError("Require a full source SHA and a release profile")
    if min(args.run_id, args.run_attempt) < 1:
        raise ValueError("Require positive run ID and attempt")
    repo = args.source_repo
    run = json.loads(gh("api", f"repos/{repo}/actions/runs/{args.run_id}/attempts/{args.run_attempt}"))
    if (run["head_repository"]["full_name"].casefold() != repo.casefold() or run["head_branch"] != args.source_branch
            or run["head_sha"] != args.source or run["conclusion"] != "success"
            or run["event"] not in {"push", "workflow_dispatch"} or run["path"].split("@", 1)[0] != WORKFLOW
            or run["id"] != args.run_id or run["run_attempt"] != args.run_attempt):
        raise ValueError("Not a successful build of the explicitly authorized branch, SHA and attempt")
    branch = quote(args.source_branch, safe="")
    tip = json.loads(gh("api", f"repos/{repo}/branches/{branch}"))["commit"]["sha"]
    relation = json.loads(gh("api", f"repos/{repo}/compare/{args.source}...{tip}?per_page=1"))
    if relation["status"] not in {"ahead", "identical"} or relation["merge_base_commit"]["sha"] != args.source:
        raise ValueError("Source commit is no longer on the authorized development branch")


def download_candidate(args, root):
    gh("run", "download", str(args.run_id), "--repo", args.source_repo, "--dir", str(root),
       "--name", f"umi-{args.profile}-{args.run_id}-{args.run_attempt}")
    bundles = [path for path in root.iterdir() if ASSET.fullmatch(path.name)]
    if len(bundles) != 1 or not bundles[0].is_file():
        raise ValueError("Expected one kernel bundle")
    bundle, = bundles
    with tarfile.open(bundle, "r:gz") as archive:
        identity = json.load(archive.extractfile("build.json"))
        patches = archive.extractfile("armbian-patches.tsv").read()
        linux = archive.extractfile("kernel-source.tsv").read().decode().split()
    match = ASSET.fullmatch(bundle.name)
    version = match["version"]
    if (len(linux) != 2 or identity != {"source_commit": args.source, "linux_commit": linux[1],
                                       "profile": args.profile, "version": version,
                                       "patches_sha256": hashlib.sha256(patches).hexdigest()}
            or linux[0] != version or not re.fullmatch(SHA, linux[1])
            or (root / "project.sha").read_text().strip() != args.source
            or (root / "kernel-source.tsv").read_text().split() != linux
            or (root / "armbian-patches.tsv").read_bytes() != patches):
        raise ValueError("Artifact provenance does not match the run")
    return bundle, {**identity, "schema": 1, "build_repository": args.source_repo, "branch": args.source_branch,
                    "run_id": args.run_id, "run_attempt": args.run_attempt, "package_sha256": sha256(bundle)}


def fetch_candidate(args):
    output = args.output
    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists: {output}")
    if not re.fullmatch(HASH, args.package_sha256):
        raise ValueError("Require the candidate package SHA-256")
    check_run(args)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        root = Path(work)
        bundle, data = download_candidate(args, root)
        if data["package_sha256"] != args.package_sha256:
            raise ValueError("Candidate package SHA-256 mismatch")
        unpacked = root / "kernel-files"
        unpack_kernel(bundle, data["version"], PROFILE_RATE[args.profile], data, unpacked)
        (unpacked / "candidate.json").write_text(json.dumps({**data, "status": "debug-candidate"}, indent=2) + "\n")
        unpacked.rename(output)


def promote(args):
    if args.publish and (not args.operator or gh("api", "user", "--jq", ".login").casefold() != args.operator.casefold()):
        raise ValueError("Publication requires --operator matching the authorized local GitHub login")
    repo = args.source_repo
    destination = args.release_repo or repo
    if not re.fullmatch(REPOSITORY, destination):
        raise ValueError("Use OWNER/REPO for the release target")
    if args.local_package:
        if args.run_id is not None or args.run_attempt is not None:
            raise ValueError("Select either a local package or a CI run, not both")
    else:
        if args.run_id is None or args.run_attempt is None or args.linux_commit or args.package_sha256:
            raise ValueError("CI promotion requires --run-id and --run-attempt; local pins require --local-package")
    if args.publish or not args.local_package:
        destination_data = json.loads(gh("api", f"repos/{destination}"))
        if destination_data["private"] or (args.publish and not destination_data.get("permissions", {}).get("admin")):
            raise ValueError("The release catalog must be public; publishing requires repository admin access")
        destination = destination_data["full_name"]
    if not args.local_package:
        check_run(args)
    elif args.publish:
        # Ensure the tested source is published on the maintained branch,
        # without moving any branch or relying on a workflow run.
        if not re.fullmatch(SHA, args.source):
            raise ValueError("Require the full local build source SHA")
        branch = quote(args.source_branch, safe="")
        commit = json.loads(gh("api", f"repos/{repo}/compare/{args.source}...{branch}"))
        if commit["status"] not in {"ahead", "identical"} or commit["merge_base_commit"]["sha"] != args.source:
            raise ValueError("The local build source is not an ancestor of the maintained branch")
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        if args.local_package:
            bundle, data = open_local_package(args, root, root / "kernel-files")
        else:
            bundle, data = download_candidate(args, root)
        data["repository"] = destination
        version = data["version"]
        record = json.loads(args.acceptance.read_text(encoding="utf-8"))
        acceptance_record(record, data)
        evidence = root / "device-evidence.log"
        if not args.evidence.is_file() or not args.evidence.stat().st_size:
            raise ValueError("Provide the actual physical-device evidence log")
        shutil.copyfile(args.evidence, evidence)
        if sha256(evidence) != record["evidence_sha256"]:
            raise ValueError("Physical device evidence digest mismatch")
        verify_evidence(record, data, evidence.read_text(encoding="utf-8", errors="replace"))
        data["acceptance"] = record
        tag = tag_for(version, args.source)
        print(json.dumps({**data, "tag": tag}, indent=2))
        if not args.publish:
            return
        notes = root / "notes.json"
        notes.write_text(json.dumps(data, indent=2) + "\n")
        # Explicitly create a lightweight ref to the tested SHA. Existing refs are never reused.
        if destination.casefold() == repo.casefold():
            gh("api", "--method", "POST", f"repos/{repo}/git/refs", "-f", f"ref=refs/tags/{tag}",
               "-f", f"sha={args.source}")
        else:
            # Copy the commit object with the tag. Never create/update a destination branch.
            checkout = root / "source"
            subprocess.run(["git", "init", "-q", checkout], check=True)
            subprocess.run(["git", "-C", checkout, "fetch", "--no-tags", "--depth=1",
                            f"https://github.com/{repo}.git", args.source], check=True)
            subprocess.run(["git", "-C", checkout, "push", f"https://github.com/{destination}.git",
                            f"{args.source}:refs/tags/{tag}"], check=True)
        gh("release", "create", tag, str(bundle), str(evidence), "--repo", destination, "--verify-tag",
           "--title", tag, "--notes-file", str(notes), "--draft", "--latest=false")
        draft = json.loads(gh("release", "view", tag, "--repo", destination, "--json", "databaseId"))
        release_id = draft["databaseId"]
        uploaded = json.loads(gh("api", f"repos/{destination}/releases/{release_id}/assets"))
        digests = {asset["name"]: asset.get("digest") for asset in uploaded if asset["state"] == "uploaded"}
        if digests != {path.name: f"sha256:{sha256(path)}" for path in (bundle, evidence)}:
            raise ValueError(f"Asset digest mismatch; {tag} remains a draft")
        ref = json.loads(gh("api", f"repos/{destination}/git/ref/tags/{tag}"))["object"]
        if ref["type"] != "commit" or ref["sha"] != args.source:
            raise ValueError(f"Tag moved; {tag} remains a draft")
        print(gh("release", "edit", tag, "--repo", destination, "--draft=false", "--latest=false"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("query", "fetch", "audit-tag"):
        request = commands.add_parser(command)
        request.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"),
                             required=not os.environ.get("GITHUB_REPOSITORY"), help="release catalog OWNER/REPO")
        request.set_defaults(refresh="90")
        request.add_argument("--version", default="auto")
        if command == "fetch":
            request.add_argument("output", type=Path)
        if command == "audit-tag":
            request.add_argument("tag")
    package = commands.add_parser("pack")
    package.add_argument("kernel", type=Path)
    package.add_argument("module_root", type=Path)
    package.add_argument("output", type=Path)
    package.add_argument("--profile", required=True, choices=LOCAL_PROFILE_RATE)
    package.add_argument("--source", required=True)
    promotion = commands.add_parser("promote", help="verify a physical acceptance and optionally publish")
    candidate = commands.add_parser("fetch-candidate", help="verify and unpack one CI build for local debugging")
    candidate.add_argument("output", type=Path)
    candidate.add_argument("--package-sha256", required=True)
    local = commands.add_parser("fetch-local", help="verify and unpack one locally compiled debug package")
    local.add_argument("output", type=Path)
    for request in (promotion, local):
        local_only = request is local
        request.add_argument("--local-package", type=Path, required=local_only)
        request.add_argument("--linux-commit", required=local_only)
        request.add_argument("--package-sha256", required=local_only)
    for request in (promotion, candidate, local):
        request.add_argument("--source", required=True)
        choices = LOCAL_PROFILE_RATE if request is local else PROFILE_RATE
        request.add_argument("--profile", required=True, choices=choices)
    for request in (promotion, candidate):
        request.add_argument("--run-id", required=request is candidate, type=int)
        request.add_argument("--run-attempt", required=request is candidate, type=int)
    for request in [commands.choices[name] for name in ("query", "fetch", "audit-tag", "fetch-candidate", "fetch-local", "promote")]:
        request.add_argument("--source-repo",
                             default=os.environ.get("GITHUB_REPOSITORY")
                             if request in (promotion, candidate, local) else None,
                             help="build source OWNER/REPO (defaults to catalog for query/fetch)")
        request.add_argument("--source-branch", default=DEFAULT_BRANCH)
    promotion.add_argument("--operator", help="authorized GitHub login; required with --publish")
    promotion.add_argument("--acceptance", required=True, type=Path)
    promotion.add_argument("--evidence", required=True, type=Path)
    promotion.add_argument("--release-repo", help="separate public catalog owned by the maintainer")
    promotion.add_argument("--publish", action="store_true", help="create tag and release (default: verify only)")
    args = parser.parse_args()
    try:
        if args.command != "pack":
            if args.source_repo and not re.fullmatch(REPOSITORY, args.source_repo):
                raise ValueError("Use OWNER/REPO for the build source repository")
            if args.command in {"promote", "fetch-candidate"} and not args.source_repo:
                raise ValueError("Pass --source-repo OWNER/REPO")
            if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", args.source_branch)
                    or args.source_branch.startswith("/")
                    or subprocess.run(["git", "check-ref-format", f"refs/heads/{args.source_branch}"],
                                      check=False).returncode):
                raise ValueError("Invalid build source branch")
        if args.command == "fetch-candidate":
            fetch_candidate(args)
            return
        if args.command == "fetch-local":
            fetch_local(args)
            return
        if args.command == "promote":
            promote(args)
            return
        if args.command == "pack":
            pack(args.kernel, args.module_root, args.output, args.profile, args.source)
            return
        if not re.fullmatch(REPOSITORY, args.repo):
            raise ValueError("Use OWNER/REPO for the GitHub release repository")
        if args.version != "auto" and not re.fullmatch(VERSION, args.version):
            raise ValueError("Select auto or a concrete 6.18.x or 7.3.x release")
        if args.command == "audit-tag":
            tag_match = re.fullmatch(rf"umi-kernel-({VERSION})-csot-([0-9a-f]{{40}})", args.tag)
            if not tag_match:
                raise ValueError("Require an exact promoted Umi kernel tag")
            release = release_api(args.repo, f"releases/tags/{args.tag}")
            if (release["tag_name"] != args.tag or not describe_release(
                    args.repo, release, "90", tag_match[1], args.source_repo, args.source_branch)):
                raise ValueError("Tag, release and evidence digest metadata do not agree")
            print(args.tag)
            return
        version, asset, tag, provenance = select_asset(args.repo, args.refresh, args.version, args.source_repo, args.source_branch)
        if args.command == "fetch":
            fetch(args.repo, version, args.refresh, asset, tag, provenance, args.output)
        print(f"{version}\t{asset['name']}")
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, tarfile.TarError) as error:
        parser.exit(1, f"Umi kernel release: {error}\n")


if __name__ == "__main__":
    main()
