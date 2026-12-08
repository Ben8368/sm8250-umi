#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Enforce the repository's offline bot policy; use Renovate CLI for full validation."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
ACTIONS = ["actions/checkout", "actions/setup-python", "actions/upload-artifact"]
SOURCES = {
    "tools/build/openzfs-source.lock": ("openzfs/zfs", r"/^zfs-\d+\.\d+\.\d+$/"),
    "devices/xiaomi/umi/userspace/ffmpeg/source.lock": ("FFmpeg/FFmpeg", r"/^n\d+\.\d+(?:\.\d+)?$/"),
}
MANAGERS = ["github-actions", "custom.regex"]
SOURCE_PR_NOTE = ("This PR proposes a source tag. Review the upstream release and update the "
                  "remaining source lock fields before merging. The `checks` job rejects version-only updates.")


def without_description(rule):
    return {key: value for key, value in rule.items() if key != "description"}


def compile_renovate_pattern(pattern):
    # Renovate uses JavaScript-style named groups, not Python's syntax.
    return re.compile(re.sub(r"\(\?<([a-zA-Z_]\w*)>", r"(?P<\1>", pattern))


def check_policy(root=ROOT):
    if any((root / f".github/dependabot.{ext}").exists() for ext in ("yml", "yaml")):
        raise ValueError("Dependabot is alerts-only: do not add a version update configuration")
    alternatives = (".github/renovate.json", ".github/renovate.json5", ".renovaterc",
                    ".renovaterc.json", ".renovaterc.json5", "renovate.json5")
    if any((root / path).exists() for path in alternatives):
        raise ValueError("Keep the repository policy in the existing root renovate.json only")
    config = json.loads((root / "renovate.json").read_text(encoding="utf-8"))
    expected = {
        "$schema": "https://docs.renovatebot.com/renovate-schema.json",
        "automerge": False, "vulnerabilityAlerts": {"enabled": False},
        "dependencyDashboard": {"enabled": True}, "enabledManagers": MANAGERS,
        "includePaths": [".github/workflows/**", ".github/actions/**", *SOURCES],
        "semanticCommits": "enabled", "semanticCommitType": "chore", "semanticCommitScope": "deps",
        "labels": ["dependencies", "ci"], "timezone": "Asia/Shanghai",
        "schedule": ["* * * * 0,6"], "updateNotScheduled": False,
        "prConcurrentLimit": 3, "prHourlyLimit": 1,
    }
    if set(config) != expected.keys() | {"customManagers", "packageRules"}:
        raise ValueError("Review added or missing Renovate settings against the bot policy")
    for key, value in expected.items():
        if config[key] != value:
            raise ValueError(f"Renovate {key} disagrees with the repository policy")
    rules = [
        {"matchManagers": MANAGERS, "enabled": False},
        {"matchManagers": ["github-actions"], "matchDepTypes": ["action"],
         "matchPackageNames": ACTIONS, "enabled": True, "pinDigests": True},
        {"matchManagers": ["github-actions"], "matchUpdateTypes": ["major"],
         "dependencyDashboardApproval": True},
        {"matchManagers": ["custom.regex"], "commitMessageExtra": "to {{{newValue}}}",
         "prBodyNotes": [SOURCE_PR_NOTE]},
    ]
    for path, (upstream, versions) in SOURCES.items():
        rule = {"matchManagers": ["custom.regex"], "matchFileNames": [path],
                "matchPackageNames": [upstream], "allowedVersions": versions,
                "enabled": True, "dependencyDashboardApproval": True}
        if upstream == "openzfs/zfs":
            rule.update(overrideDatasource="github-releases", ignoreUnstable=True)
        rules.append(rule)
    if [without_description(rule) for rule in config["packageRules"]] != rules:
        raise ValueError("Renovate packageRules must preserve the ordered allowlist and approval gates")
    managers = config["customManagers"]
    if len(managers) != 1:
        raise ValueError("Only one version-only custom manager is allowed")
    custom = without_description(managers[0])
    patterns = custom.pop("matchStrings", [])
    versioning = custom.pop("versioningTemplate", "")
    if custom != {"customType": "regex", "managerFilePatterns": list(SOURCES),
                  "datasourceTemplate": "github-tags"} or len(patterns) != 1 or not versioning.startswith("regex:"):
        raise ValueError("The custom manager must use only official tags for the active archive locks")
    extractor = compile_renovate_pattern(patterns[0])
    tag_pattern = compile_renovate_pattern(versioning[6:])
    if set(extractor.groupindex) != {"currentValue", "depName"}:
        raise ValueError("Renovate may only extract the upstream and candidate version from archive locks")
    if set(tag_pattern.groupindex) != {"major", "minor", "patch"}:
        raise ValueError("Renovate must compare versions using numeric tag components")
    for path, (upstream, versions) in SOURCES.items():
        text = (root / path).read_text(encoding="utf-8")
        candidates = list(extractor.finditer(text))
        if len(candidates) != 1:
            raise ValueError(f"{path}: expected exactly one Renovate candidate")
        candidate = candidates[0]
        tag = candidate["currentValue"]
        start = len('version = "')
        if (candidate["depName"] != upstream or candidate.span("currentValue") != (start, start + len(tag))
                or not re.fullmatch(versions[1:-1], tag) or not tag_pattern.fullmatch(tag)):
            raise ValueError(f"{path}: Renovate must update the first-line candidate tag only")


def main():
    try:
        check_policy()
    except (AttributeError, KeyError, OSError, TypeError, ValueError, re.error) as error:
        raise SystemExit(f"Renovate policy: {error}") from error
    print("OK: Renovate allowlist and bot separation (offline policy)")


if __name__ == "__main__":
    main()
