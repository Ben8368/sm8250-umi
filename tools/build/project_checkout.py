#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Report checkout changes while excluding only new files in this build's work directory."""
import argparse
from pathlib import Path
import subprocess


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True)


def project_status(repo, work):
    tracked = git(repo, "status", "--porcelain=v1", "--untracked-files=no")
    args = ["ls-files", "--others", "--exclude-standard", "--", "."]
    if work.is_relative_to(repo) and work != repo:
        args.append(f":(exclude,literal){work.relative_to(repo).as_posix()}")
    return tracked + "".join(f"?? {name}\n" for name in git(repo, *args).splitlines())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    print(project_status(args.repo.resolve(), args.work.resolve()), end="")
