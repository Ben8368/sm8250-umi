# SPDX-License-Identifier: GPL-2.0-only
"""Offline source size gate; run on the working tree or a CI checkout."""
import hashlib
from pathlib import Path, PurePosixPath
import sys

from docs_governance import list_files, read
from governance_markdown import data_rows, section, table_rows

WARN_LINES = 300
MAX_LINES = 600
DEBT = "docs/TECH_DEBT.md"
DEBT_HEADING = "源码行数黄灯（TD-005）"
SNAPSHOTS = tuple(
    f"platforms/qualcomm/sm8250/sources/{name}/"
    for name in ("armbian-34f4924", "trim-community-6e24d881", "board-lab", "display-60", "display-90")
)
# Reference DTS files are inputs to baseline verification, not editable board modules.
BASELINES = {
    "devices/xiaomi/umi/boot/abl/baseline/armbian-baseline-umi-csot.dts":
        "70837d223b7780e917a6080033824907a12ba836e06a43d098d9a6a25ee95bd7",
    "devices/xiaomi/umi/kernel/dts-donor.dts":
        "4894ea3cb6cad4a4ed3e5291bfe7e831cb47c96d8ed25832643deac70278d893",
}
SOURCE_SUFFIXES = {
    ".py", ".pyw", ".c", ".h", ".cc", ".cpp", ".cxx", ".hh", ".hpp", ".hxx",
    ".s", ".asm", ".inc", ".go", ".sh", ".bash", ".ps1", ".psm1", ".bat", ".cmd",
    ".dts", ".dtsi", ".dtso", ".asl", ".aslc", ".inf", ".dsc", ".dec", ".fdf",
    ".mk", ".cmake", ".dockerfile", ".rs", ".js", ".mjs", ".ts", ".lua", ".rb", ".pl",
}
SOURCE_NAMES = {"makefile", "gnumakefile", "kbuild", "kconfig", "cmakelists.txt", "dockerfile"}
ADVISORY_SUFFIXES = {".c", ".h", ".cc", ".cpp", ".cxx", ".hh", ".hpp", ".hxx", ".inc",
                     ".dts", ".dtsi", ".dtso"}


def source_file(name, first_line):
    path = PurePosixPath(name)
    return (path.suffix.lower() in SOURCE_SUFFIXES or path.name.lower() in SOURCE_NAMES
            or path.name.lower().startswith(("dockerfile.", "kconfig."))
            or first_line.startswith((b"#!", b"\xef\xbb\xbf#!")))


def line_count(data):
    """Count physical lines (LF or CRLF), including comments and blank lines."""
    return data.count(b"\n") + int(bool(data) and not data.endswith(b"\n"))


def debt_paths(root):
    body = section(read(root, DEBT), DEBT_HEADING) if (root / DEBT).is_file() else None
    paths, errors = set(), []
    for cells in data_rows(table_rows(body or "")):
        if len(cells) != 3 or not (cells[0].startswith("`") and cells[0].endswith("`")) or not all(cells):
            errors.append(f"{DEBT}: expected a source path, owner and follow-up for TD-005")
            continue
        name = cells[0][1:-1]
        if name in paths:
            errors.append(f"{DEBT}: duplicate TD-005 path: {name}")
        paths.add(name)
    return paths, errors


def check(root, files=None):
    root = Path(root)
    files = set(list_files(root) if files is None else files)
    debt, errors = debt_paths(root)
    warnings, advisory, yellow = [], [], set()
    exceptions = set()
    for name in sorted(files | BASELINES.keys()):
        if name.startswith(SNAPSHOTS):
            continue
        path = root / name
        if name in BASELINES:
            if not path.is_symlink() and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == BASELINES[name]:
                exceptions.add(name)
                continue
            errors.append(f"RED: {name}: reference DTS is missing or its locked bytes changed")
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            head = stream.readline(256)
            if not source_file(name, head):
                continue
            # Keep the first partial line so long lines and missing final LF count correctly.
            lines = line_count(head + stream.read())
        if lines > WARN_LINES and path.suffix.lower() in ADVISORY_SUFFIXES:
            advisory.append(
                f"INFO: {name}: {lines} lines; review cohesion, interfaces, complexity and tests (no LOC gate)"
            )
        elif lines > MAX_LINES:
            errors.append(f"RED: {name}: {lines} lines (max {MAX_LINES}); split by responsibility")
        elif lines > WARN_LINES:
            yellow.add(name)
            warnings.append(f"YELLOW: {name}: {lines} lines (TD-005)")
    for name in sorted(yellow - debt):
        errors.append(f"{DEBT}: record owner and follow-up for yellow source {name} under TD-005")
    for name in sorted(debt - yellow):
        errors.append(f"{DEBT}: remove stale TD-005 path: {name}")
    return errors, warnings, sorted(exceptions), advisory


def main():
    errors, warnings, exceptions, advisory = check(Path(__file__).resolve().parents[2])
    for line in warnings:
        print(line)
    for line in advisory:
        print(line)
    for name in exceptions:
        print(f"EXCLUDED: {name}: hash-locked DTS baseline")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"OK: source size gate ({len(warnings)} yellow files recorded under TD-005)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
