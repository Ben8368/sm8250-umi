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

VENDOR = "platforms/qualcomm/sm8250/sources/"
GOVERNANCE = "docs/GOVERNANCE.md"
ARCHIVE_INDEX = "docs/archive/README.md"
CAPABILITIES = "docs/xiaomi-umi/capabilities.md"
READMES = ("README.md", "README.zh-CN.md")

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
    "AGENTS.md": (45, 2200), "README.md": (45, 2200), "README.zh-CN.md": (45, 2200),
    "docs/CONTEXT.md": (25, 1200), "docs/LESSONS.md": (12, 600),
}
SCOPE_CATEGORIES = ("history", "legacy-ok", "local-path", "third-party")
TEXT_SUFFIXES = {".md", ".yml", ".yaml", ".json", ".toml", ".lock", ".py", ".sh"}
FORBIDDEN_ARTIFACTS = {".img", ".mbn", ".apk", ".zip", ".xz", ".7z", ".elf", ".ko", ".fd", ".fv", ".bin"}
SIGNED_URL = re.compile(r"X-Amz-Signature|X-Goog-Signature|[?&](?:Signature|access_token|sig)=", re.I)
LOCAL_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:\\[A-Za-z0-9_.\-]|/(?:home|Users)/[A-Za-z0-9_.\-]+/")
REPO_PATH = re.compile(r"^(?:\.github|docs|tools|devices|boot|platforms|distributions|LICENSES)/[^\s*<>${}|]+$")

STATUS_TOKENS = {
    "已规划": "planned", "实验性": "experimental", "已实现待验证": "implemented",
    "已验证（限定环境）": "verified-scoped", "不支持": "unsupported", "已退役": "retired",
}
FACT_VALUES = set(STATUS_TOKENS.values()) | {"none", "not-verified"}
RESULTS = ("PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE", "UNKNOWN")
ADR_STATUS = re.compile(r"^(Proposed|Accepted|Deprecated|Superseded by ADR-\d{4})$")

EVIDENCE_FIELDS = (
    "level", "claim", "result", "date", "environment", "origin", "repository", "branch", "source_sha",
    "linux_sha", "firmware_sha", "profile", "toolchain", "config", "device", "variant", "authorization",
    "artifact_sha256", "commands", "exit", "scope", "not_covered", "ci_run_id", "ci_attempt",
)
EVIDENCE_COMMON = ("level", "claim", "result", "date", "environment", "commands", "exit", "scope", "not_covered")
EVIDENCE_PASS = {
    "L0": (),
    "L1": ("source_sha",),
    "L2": ("origin", "repository", "branch", "source_sha", "profile", "toolchain", "config", "artifact_sha256"),
    "L3": ("origin", "repository", "branch", "source_sha", "profile", "toolchain", "config", "artifact_sha256",
           "device", "variant", "authorization"),
}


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


def read(root, name):
    return (Path(root) / name).read_text(encoding="utf-8")


def strip_fences(text):
    """Return text with fenced code block bodies removed (fence lines kept out too)."""
    out, fence = [], None
    for line in text.split("\n"):
        stripped = line.lstrip()
        marker = stripped[:3] if stripped[:3] in ("```", "~~~") else None
        if fence is None and marker:
            fence = marker
            continue
        if fence is not None:
            if marker == fence:
                fence = None
            continue
        out.append(line)
    return "\n".join(out)


def table_rows(text):
    """Cells of every pipe-table row (header and separator rows included)."""
    rows = []
    for line in strip_fences(text).split("\n"):
        line = line.strip()
        if line.startswith("|") and line.endswith("|"):
            rows.append([c.strip() for c in line[1:-1].split("|")])
    return rows


def data_rows(rows):
    """Body rows only: drop each header row (the one before a separator) and the separators."""
    def separator(row):
        return bool(row) and all(re.fullmatch(r":?-{2,}:?", c) for c in row if c) and any(row)

    return [row for i, row in enumerate(rows)
            if not separator(row) and not (i + 1 < len(rows) and separator(rows[i + 1]))]


def section(text, title):
    """Body of the H2 section called title, or None."""
    lines, body, active = strip_fences(text).split("\n"), [], False
    for line in lines:
        if line.startswith("## "):
            if active:
                break
            active = line[3:].strip() == title
            continue
        if active:
            body.append(line)
    return "\n".join(body) if active else None


def ticks(cell):
    return re.findall(r"`([^`]+)`", cell)


def slug(heading):
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    text = re.sub(r"[`*~]", "", text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text, flags=re.UNICODE)
    return text.replace(" ", "-")


def anchors(text):
    seen, found = {}, set()
    for line in strip_fences(text).split("\n"):
        match = re.match(r"^ {0,3}#{1,6}\s+(.*?)\s*#*\s*$", line)
        if match:
            base = slug(match.group(1))
            count = seen.get(base, 0)
            seen[base] = count + 1
            found.add(base if count == 0 else f"{base}-{count}")
    return found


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


def is_vendor(name):
    return name.startswith(VENDOR)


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
        if is_vendor(name) or Path(name).suffix not in TEXT_SUFFIXES or policy.scope(name, "third-party"):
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
        if (not name.endswith(".md") or is_vendor(name) or policy.scope(name, "third-party")):
            continue
        text = read(root, name)
        inline, defs, used = link_targets(text)
        for key in used:
            if key and key.lower() not in defs:
                errors.append(f"{name}: undefined link reference [{key}]")
        for link in inline + list(defs.values()):
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            target = root / name if not url.path else (root / name).parent / unquote(url.path)
            if url.path.startswith("/"):
                continue
            if not target.exists():
                errors.append(f"{name}: missing link {link}")
            elif url.fragment and target.suffix == ".md" and unquote(url.fragment).lower() not in headings(target):
                errors.append(f"{name}: missing anchor {link}")
        if policy.scope(name, "history", "legacy-ok"):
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
        if is_vendor(name) or policy.scope(name, "third-party"):
            continue
        suffix = Path(name).suffix
        if suffix in FORBIDDEN_ARTIFACTS:
            errors.append(f"{name}: binary/firmware artifacts must not be tracked")
        if suffix not in TEXT_SUFFIXES and suffix not in {".lock", ".txt"}:
            continue
        try:
            text = read(root, name)
        except UnicodeDecodeError:
            continue
        if suffix not in {".py", ".sh"} and SIGNED_URL.search(text):
            errors.append(f"{name}: signed or credential-bearing URL query")
        if suffix == ".md" and not policy.scope(name, "history", "local-path") and LOCAL_PATH.search(text):
            errors.append(f"{name}: absolute local path in an active document")


def check_context(root, files, errors):
    if "docs/CONTEXT.md" not in files:
        return
    text = read(root, "docs/CONTEXT.md")
    body = section(text, "近期优先级")
    if body is None:
        errors.append("docs/CONTEXT.md: missing '## 近期优先级'")
        return
    items = [l for l in body.split("\n") if re.match(r"^\s*(?:\d+[.)]|[-*])\s+\S", l)]
    if not 1 <= len(items) <= 3:
        errors.append(f"docs/CONTEXT.md: needs 1-3 recent priorities, found {len(items)}")
    if not re.search(r"^核对日期：\d{4}-\d{2}-\d{2}$", text, re.M):
        errors.append("docs/CONTEXT.md: missing '核对日期：YYYY-MM-DD'")


def check_adr(root, files, errors):
    adrs = {}
    for name in files:
        match = re.fullmatch(r"docs/ADR/(\d{4})-[a-z0-9-]+\.md", name)
        if not match:
            continue
        number = match.group(1)
        if number in adrs:
            errors.append(f"{name}: duplicate ADR number {number}")
        adrs.setdefault(number, name)
    meta = {}
    for number, name in adrs.items():
        text = read(root, name)
        heading = re.match(r"# ADR-(\d{4}): \S", text)
        if not heading or heading.group(1) != number:
            errors.append(f"{name}: heading must be '# ADR-{number}: title'")
        fields = dict(re.findall(r"^- (编号|日期|状态|替代)：(.+)$", text, re.M))
        for key in ("编号", "日期", "状态", "替代"):
            if key not in fields:
                errors.append(f"{name}: missing field '{key}'")
        if fields.get("编号") not in (None, number):
            errors.append(f"{name}: 编号 does not match the file name")
        if "日期" in fields and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields["日期"]):
            errors.append(f"{name}: invalid 日期")
        if "状态" in fields and not ADR_STATUS.match(fields["状态"]):
            errors.append(f"{name}: invalid 状态 '{fields['状态']}'")
        for title in ("背景", "决策", "后果"):
            if section(text, title) is None:
                errors.append(f"{name}: missing section '## {title}'")
        meta[number] = fields
    for number, fields in meta.items():
        status = fields.get("状态", "")
        if status.startswith("Superseded by ADR-"):
            newer = status[-4:]
            if newer not in adrs:
                errors.append(f"{adrs[number]}: superseding ADR-{newer} does not exist")
            elif f"ADR-{number}" not in meta[newer].get("替代", ""):
                errors.append(f"{adrs[newer]}: 替代 must list ADR-{number}")
        replaced = re.findall(r"ADR-(\d{4})", fields.get("替代", ""))
        for old in replaced:
            if old not in adrs:
                errors.append(f"{adrs[number]}: replaced ADR-{old} does not exist")
            elif meta[old].get("状态") != f"Superseded by ADR-{number}":
                errors.append(f"{adrs[old]}: 状态 must be 'Superseded by ADR-{number}'")
    index = "docs/ADR/README.md"
    if index not in files:
        return
    listed = {}
    for cells in data_rows(table_rows(read(root, index))):
        match = re.search(r"\[(\d{4})\]\(([^)]+)\)", cells[0]) if cells else None
        if match and len(cells) >= 4:
            if match.group(1) in listed:
                errors.append(f"{index}: ADR {match.group(1)} is listed twice")
            listed[match.group(1)] = (match.group(2), cells[2])
    for number in sorted(set(adrs) | set(listed)):
        if number not in listed:
            errors.append(f"{index}: ADR {number} is not indexed")
        elif number not in adrs:
            errors.append(f"{index}: indexed ADR {number} has no file")
        else:
            link, status = listed[number]
            if Path(adrs[number]).name != Path(link).name:
                errors.append(f"{index}: ADR {number} links to the wrong file")
            if status != meta[number].get("状态"):
                errors.append(f"{index}: ADR {number} status '{status}' differs from the ADR file")


def capabilities(root, files, errors):
    """Return {id: status token} from the authoritative device capability table."""
    found = {}
    if CAPABILITIES not in files:
        return found
    body = section(read(root, CAPABILITIES), "能力表")
    if body is None:
        errors.append(f"{CAPABILITIES}: missing '## 能力表' section")
        return found
    rows = table_rows(body)
    header = None
    for cells in rows:
        if cells and cells[0] == "ID" and "状态" in cells:
            header = cells
            continue
        if header is None or all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        record = dict(zip(header, cells))
        ident, status = record.get("ID", ""), record.get("状态", "")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", ident):
            errors.append(f"{CAPABILITIES}: invalid capability ID '{ident}'")
            continue
        if ident in found:
            errors.append(f"{CAPABILITIES}: duplicate capability ID {ident}")
        if status not in STATUS_TOKENS:
            errors.append(f"{CAPABILITIES}: invalid status '{status}' for {ident}")
            continue
        found[ident] = STATUS_TOKENS[status]
        evidence, bounds = record.get("证据", ""), record.get("边界", "")
        if status == "已验证（限定环境）" and (not re.search(r"\]\([^)]+\)", evidence) or not bounds):
            errors.append(f"{CAPABILITIES}: verified capability {ident} needs an evidence link and a boundary")
    if header is None:
        errors.append(f"{CAPABILITIES}: missing capability table with 'ID' and '状态' columns")
    return found


def check_facts(root, files, known, errors):
    facts = {}
    for name in READMES:
        if name not in files:
            continue
        pairs = re.findall(r"<!--\s*fact:\s*([a-z0-9-]+)\s*=\s*([a-z0-9-]+)\s*-->", read(root, name))
        facts[name] = dict(pairs)
        if len(pairs) != len(facts[name]):
            errors.append(f"{name}: duplicate fact marker")
        if not pairs:
            errors.append(f"{name}: no fact markers")
        for key, value in pairs:
            if value not in FACT_VALUES:
                errors.append(f"{name}: invalid fact value {key}={value}")
            elif key in known and known[key] != value:
                errors.append(f"{name}: fact {key}={value} contradicts {CAPABILITIES} ({known[key]})")
    if len(facts) == 2 and facts[READMES[0]] != facts[READMES[1]]:
        for key in sorted(set(facts[READMES[0]]) | set(facts[READMES[1]])):
            left, right = (facts[n].get(key) for n in READMES)
            if left != right:
                errors.append(f"README facts differ for '{key}': {left} vs {right}")


def evidence_blocks(text):
    return [m for m in re.finditer(r"^```umi-evidence\n(.*?)^```", text, re.M | re.S)]


def check_evidence(root, files, errors):
    for name in files:
        if (not name.endswith(".md") or is_vendor(name) or name.startswith("docs/templates/")):
            continue
        text = read(root, name)
        for block in evidence_blocks(text):
            where = f"{name}: evidence record at line {text[:block.start()].count(chr(10)) + 1}"
            record = {}
            for line in block.group(1).split("\n"):
                if not line.strip():
                    continue
                match = re.fullmatch(r"([a-z0-9_]+): (.+)", line)
                if not match or match.group(1) not in EVIDENCE_FIELDS:
                    errors.append(f"{where}: unrecognized line '{line}'")
                elif match.group(1) in record:
                    errors.append(f"{where}: duplicate field {match.group(1)}")
                else:
                    record[match.group(1)] = match.group(2).strip()
            check_record(where, record, errors)


def na(value):
    return value.startswith("NOT APPLICABLE")


def check_record(where, record, errors):
    level = record.get("level")
    if level not in EVIDENCE_PASS:
        errors.append(f"{where}: level must be L0-L3")
        return
    missing = [k for k in EVIDENCE_COMMON if k not in record]
    if missing:
        errors.append(f"{where}: missing {', '.join(missing)}")
    if record.get("result") not in RESULTS:
        errors.append(f"{where}: invalid result '{record.get('result')}'")
    if "date" in record and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", record["date"]):
        errors.append(f"{where}: invalid date")
    if "exit" in record and not (re.fullmatch(r"-?\d+", record["exit"]) or na(record["exit"])):
        errors.append(f"{where}: exit must be an integer or NOT APPLICABLE")
    if level == "L3" and re.search(r"qemu|emulat", record.get("environment", ""), re.I):
        errors.append(f"{where}: an emulator run cannot be L3")
    if record.get("result") != "PASS":
        return
    for key in EVIDENCE_PASS[level]:
        if key not in record:
            errors.append(f"{where}: PASS at {level} requires {key}")
    for key, pattern in (("source_sha", r"[0-9a-f]{40}"), ("linux_sha", r"[0-9a-f]{40}"),
                         ("firmware_sha", r"[0-9a-f]{40}"), ("artifact_sha256", r"[0-9a-f]{64}")):
        if key in record and not (re.fullmatch(pattern, record[key]) or na(record[key])):
            errors.append(f"{where}: {key} must be a full lowercase hex digest or NOT APPLICABLE")
    if level in ("L2", "L3") and "linux_sha" not in record and "firmware_sha" not in record:
        errors.append(f"{where}: PASS at {level} requires linux_sha or firmware_sha")
    if record.get("origin") == "ci":
        for key in ("ci_run_id", "ci_attempt"):
            if not re.fullmatch(r"\d+", record.get(key, "")):
                errors.append(f"{where}: CI origin requires integer {key}")
    elif "origin" in record and record["origin"] != "local":
        errors.append(f"{where}: origin must be 'ci' or 'local'")


def check_archive(root, files, policy, errors):
    if ARCHIVE_INDEX not in files:
        return
    indexed = {}
    for cells in data_rows(table_rows(read(root, ARCHIVE_INDEX))):
        row = "|".join(cells)
        dated = re.search(r"\d{4}-\d{2}(?:-\d{2})?", row) is not None
        for link in re.findall(r"\]\(([^)#\s]+)", row):
            target = (Path(ARCHIVE_INDEX).parent / unquote(link)).as_posix()
            parts = []
            for part in target.split("/"):
                if part == "..":
                    if parts:
                        parts.pop()
                elif part != ".":
                    parts.append(part)
            indexed["/".join(parts)] = dated
    for name in files:
        if not name.endswith(".md") or name == ARCHIVE_INDEX:
            continue
        if name.startswith("docs/archive/"):
            head = "\n".join(read(root, name).split("\n")[:12])
            if not re.search(r"^日期：\d{4}-\d{2}-\d{2}$", head, re.M) or not re.search(r"^范围：\S", head, re.M):
                errors.append(f"{name}: archive record needs '日期：YYYY-MM-DD' and '范围：' near the top")
        elif policy.scope(name, "history") and not is_vendor(name):
            if name not in indexed:
                errors.append(f"{name}: historical document is not listed in {ARCHIVE_INDEX}")
            elif not indexed[name]:
                errors.append(f"{ARCHIVE_INDEX}: entry for {name} needs a date")


def check_registers(root, files, errors):
    seen = {}
    sources = [n for n in ("docs/RISK_REGISTER.md", "docs/TECH_DEBT.md") if n in files]
    sources += [n for n in files if n.startswith("docs/archive/") and n.endswith(".md")]
    for name in sources:
        for cells in table_rows(read(root, name)):
            if cells and re.fullmatch(r"(?:R|TD)-\d{3}", cells[0]):
                if cells[0] in seen:
                    errors.append(f"{name}: duplicate ID {cells[0]} (also in {seen[cells[0]]})")
                seen.setdefault(cells[0], name)
    for name, prefix in (("docs/RISK_REGISTER.md", "R-"), ("docs/TECH_DEBT.md", "TD-")):
        if name in files:
            for cells in table_rows(read(root, name)):
                if cells and re.fullmatch(r"(?:R|TD)-\d{3}", cells[0]) and not cells[0].startswith(prefix):
                    errors.append(f"{name}: ID {cells[0]} belongs in the other register")


def run(root, files=None):
    root = Path(root)
    files = list_files(root) if files is None else sorted(f for f in files if (root / f).is_file())
    errors = []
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
    check_evidence(root, files, errors)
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
