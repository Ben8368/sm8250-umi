#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline documentation governance checks for SM8250-UMI.

The checks validate structure, paths, budgets and explicit machine-readable
records. They do not prove that prose is true or that hardware works.
Standard library only, so it runs on every CI host.
"""
from fnmatch import fnmatchcase
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

from governance_files import is_vendor, read
from governance_records import ARCHIVE_INDEX, check_adr, check_archive, check_context, check_registers
from governance_content import check_sensitive_content
from governance_evidence import check_evidence
from governance_facts import CAPABILITIES, READMES, capabilities, check_facts
from governance_markdown import anchors, data_rows, section, strip_fences, table_rows, ticks


GOVERNANCE = "docs/GOVERNANCE.md"
REQUIRED_DOCS = (
    "AGENTS.md", "README.md", "README.zh-CN.md", "CONTRIBUTING.md", "SECURITY.md", "NOTICE.md",
    ".github/pull_request_template.md",
    "docs/CONTEXT.md", "docs/LESSONS.md", GOVERNANCE, "docs/PRODUCT.md", "docs/ARCHITECTURE.md",
    "docs/AI_RULES.md", "docs/QUALITY.md", "docs/CI.md", "docs/PROVENANCE.md",
    "docs/RISK_REGISTER.md", "docs/TECH_DEBT.md", "docs/implementation-plan.md",
    "docs/ADR/README.md", ARCHIVE_INDEX, CAPABILITIES, "docs/templates/evidence-record.md",
)
BUDGET_REQUIRED = (
    "AGENTS.md", "README.md", "README.zh-CN.md", "CONTRIBUTING.md", "docs/CONTEXT.md", "docs/LESSONS.md",
    GOVERNANCE, "docs/PRODUCT.md", "docs/ARCHITECTURE.md", "docs/AI_RULES.md", "docs/QUALITY.md",
    "docs/CI.md", "docs/PROVENANCE.md", "docs/RISK_REGISTER.md", "docs/TECH_DEBT.md",
    "docs/implementation-plan.md",
)
# A budget edit in GOVERNANCE.md may lower these entry budgets but never raise them.
ENTRY_CEILINGS = {
    "AGENTS.md": (30, 1500), "README.md": (45, 2200), "README.zh-CN.md": (45, 2200),
    "docs/CONTEXT.md": (22, 750), "docs/LESSONS.md": (10, 400),
}
SCOPE_CATEGORIES = ("history", "legacy-ok", "third-party")
TEXT_SUFFIXES = {".md", ".yml", ".yaml", ".json", ".toml", ".lock", ".py", ".sh"}
LOCAL_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:\\[A-Za-z0-9_.\-]|/(?:home|Users)/[A-Za-z0-9_.\-]+/")
REPO_PATH = re.compile(r"^(?:\.github|docs|tools|devices|boot|platforms|distributions|LICENSES)/[^\s*<>${}|]+$")

def list_files(root):
    """Tracked plus untracked-but-not-ignored files; plain walk outside a Git checkout."""
    root = Path(root)
    if (root / ".git").exists():
        out = subprocess.check_output(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
        names = out.decode("utf-8").split("\0")[:-1]
    else:
        names = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]
    return sorted(n for n in set(names) if (root / n).is_file())


class Policy:
    def __init__(self, root, errors):
        self.budgets, self.scopes, self.retired = [], [], []
        path = Path(root) / GOVERNANCE
        if not path.is_file():
            return
        text = path.read_text(encoding="utf-8")
        for title, sink, need in (("预算", self.budgets, 4), ("范围", self.scopes, 3), ("退役路径", self.retired, 2)):
            body = section(text, title)
            if body is None:
                errors.append(f"{GOVERNANCE}: missing policy section '## {title}'")
                continue
            for cells in data_rows(table_rows(body)):
                if len(cells) < need or not ticks(cells[0 if title != "范围" else 1]):
                    errors.append(f"{GOVERNANCE}: malformed {title} row: {'|'.join(cells)}")
                    continue
                if title == "预算":
                    if not (cells[1].isdigit() and cells[2].isdigit()):
                        errors.append(f"{GOVERNANCE}: budget needs integer line/char limits: {cells[0]}")
                        continue
                    sink.extend((pattern, int(cells[1]), int(cells[2])) for pattern in ticks(cells[0]))
                elif title == "范围":
                    if cells[0] not in SCOPE_CATEGORIES:
                        errors.append(f"{GOVERNANCE}: unknown scope category '{cells[0]}'")
                        continue
                    sink.extend((cells[0], pattern) for pattern in ticks(cells[1]))
                else:
                    sink.extend(ticks(cells[0]))

    def scope(self, name, *categories):
        return any(fnmatchcase(name, pattern) for cat, pattern in self.scopes if cat in categories)

    def budget(self, name):
        for pattern, lines, chars in self.budgets:
            if fnmatchcase(name, pattern):
                return lines, chars
        return None


def check_policy(root, files, policy, errors):
    protected = set(REQUIRED_DOCS) | {"CONTRIBUTING.md"}
    for name in sorted(protected):
        allowed = {"NOTICE.md": ("legacy-ok",)}.get(name, ())
        if policy.scope(name, *[c for c in SCOPE_CATEGORIES if c not in allowed]):
            errors.append(f"{name}: governance document must not be placed in an exempt scope")
        if name in BUDGET_REQUIRED and name in files and policy.budget(name) is None:
            errors.append(f"{name}: no line/character budget in {GOVERNANCE}")
    for name, (lines, chars) in ENTRY_CEILINGS.items():
        budget = policy.budget(name)
        if budget and (budget[0] > lines or budget[1] > chars):
            errors.append(f"{name}: budget {budget} exceeds the entry ceiling {(lines, chars)}")


def check_required(root, files, errors):
    for name in REQUIRED_DOCS:
        if name not in files:
            errors.append(f"{name}: required governance document is missing")


def check_encoding(root, files, policy, errors):
    for name in files:
        if is_vendor(name) or Path(name).suffix.lower() not in TEXT_SUFFIXES or policy.scope(name, "third-party"):
            continue
        data = (Path(root) / name).read_bytes()
        if data.startswith(b"\xef\xbb\xbf"):
            errors.append(f"{name}: UTF-8 BOM is not allowed")
        if b"\r" in data:
            errors.append(f"{name}: CR byte found; self-maintained text must use LF")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as error:
            errors.append(f"{name}: not valid UTF-8 ({error.reason})")


def check_budgets(root, files, policy, errors):
    for name in files:
        budget = policy.budget(name)
        if budget is None or is_vendor(name) or policy.scope(name, "history", "third-party"):
            continue
        text = read(root, name)
        lines, chars = len(text.rstrip("\n").split("\n")), len(text)
        if lines > budget[0] or chars > budget[1]:
            errors.append(f"{name}: budget exceeded ({lines} lines/{chars} chars > {budget[0]}/{budget[1]})")


def link_targets(text):
    plain = strip_fences(text)
    inline = [m for m in re.findall(r"\]\(<?([^\s)>]+)>?(?:\s+\"[^\"]*\")?\)", plain)]
    defs = {k.lower(): v for k, v in re.findall(r"^ {0,3}\[([^\]]+)\]:\s*<?(\S+?)>?\s*$", plain, re.M)}
    used = re.findall(r"\]\[([^\]]*)\]", plain)
    return inline, defs, used


def check_links(root, files, policy, errors):
    root = Path(root)
    cache = {}

    def headings(path):
        if path not in cache:
            cache[path] = anchors(path.read_text(encoding="utf-8"))
        return cache[path]

    for name in files:
        if (not name.endswith(".md") or is_vendor(name) or policy.scope(name, "history", "third-party")):
            continue
        text = read(root, name)
        inline, defs, used = link_targets(text)
        for key in used:
            if key and key.lower() not in defs:
                errors.append(f"{name}: undefined link reference [{key}]")
        for link in inline + list(defs.values()):
            try:
                url = urlsplit(link)
            except ValueError:
                errors.append(f"{name}: malformed link target")
                continue
            if url.scheme or url.netloc:
                continue
            target = root / name if not url.path else (root / name).parent / unquote(url.path)
            if url.path.startswith("/"):
                continue
            if not target.exists():
                errors.append(f"{name}: missing link {url.path}")
            elif url.fragment and target.suffix == ".md" and unquote(url.fragment).lower() not in headings(target):
                label = "(query omitted)" if url.query else link
                errors.append(f"{name}: missing anchor {label}")
        if policy.scope(name, "legacy-ok"):
            continue
        plain = strip_fences(text)
        for token in re.findall(r"`([^`\n]+)`", plain):
            token = token.rstrip(".,;:)")
            if REPO_PATH.match(token) and not (root / token).exists():
                errors.append(f"{name}: path `{token}` does not exist")


def check_retired(root, files, policy, errors):
    for name in files:
        if (not name.endswith(".md") or is_vendor(name) or
                policy.scope(name, "history", "legacy-ok", "third-party")):
            continue
        text = read(root, name)
        if name == GOVERNANCE:
            text = text.replace(section(text, "退役路径") or "", "")
        for pattern in policy.retired:
            edge_l = r"(?<![A-Za-z0-9_])" if pattern[0].isalnum() else ""
            edge_r = r"(?![A-Za-z0-9_])" if pattern[-1].isalnum() else ""
            if re.search(edge_l + re.escape(pattern) + edge_r, text):
                errors.append(f"{name}: retired path or entry point '{pattern}' used as a current interface")


def check_local_paths(root, files, policy, errors):
    for name in files:
        if (not name.endswith(".md") or is_vendor(name)
                or policy.scope(name, "third-party", "history")):
            continue
        if LOCAL_PATH.search(read(root, name)):
            errors.append(f"{name}: absolute local path in an active document")


def run(root, files=None):
    root = Path(root)
    files = list_files(root) if files is None else sorted(f for f in files if (root / f).is_file())
    errors = []
    # Do not give other parsers a chance to echo sensitive input in their diagnostics.
    check_sensitive_content(root, files, errors)
    if errors:
        return errors
    present = set(files)
    check_required(root, present, errors)
    policy = Policy(root, errors)
    check_policy(root, present, policy, errors)
    check_encoding(root, files, policy, errors)
    check_budgets(root, files, policy, errors)
    check_links(root, files, policy, errors)
    check_retired(root, files, policy, errors)
    check_local_paths(root, files, policy, errors)
    check_context(root, present, errors)
    check_adr(root, present, errors)
    check_facts(root, present, capabilities(root, present, errors), errors)
    check_evidence(root, (name for name in files if not is_vendor(name)), errors)
    check_archive(root, files, policy, errors)
    check_registers(root, present, errors)
    return errors


def main(argv=None):
    root = Path(argv[0] if argv else Path(__file__).resolve().parents[2])
    errors = run(root)
    if errors:
        print("\n".join(sorted(set(errors))), file=sys.stderr)
        return 1
    print("OK: documentation governance (structure, budgets, links, ADR, evidence records)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
