# SPDX-License-Identifier: GPL-2.0-only
"""Validate the context, decision records, archive index and registers."""
from pathlib import Path
import re
from urllib.parse import unquote

from governance_markdown import data_rows, section, table_rows
from governance_files import is_vendor, read

ARCHIVE_INDEX = "docs/archive/README.md"

ADR_STATUS = re.compile(r"^(Proposed|Accepted|Deprecated|Superseded by ADR-\d{4})$")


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
