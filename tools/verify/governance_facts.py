# SPDX-License-Identifier: GPL-2.0-only
"""Validate capability identities and the two README summaries offline."""
import re

from governance_markdown import section, strip_fences, table_rows

CAPABILITIES = "docs/xiaomi-umi/capabilities.md"
READMES = ("README.md", "README.zh-CN.md")
# Summary responsibilities only. The capability table owns the status values.
SUMMARY_CAPABILITIES = {"abl-linux-boot", "fnos-native-image", "edk2-diagnostics",
                        "uefi-linux-boot", "uboot-native", "debian-ubuntu"}
RELEASE_FACT = "release-current-repo"
RELEASE_VALUES = {"none", "published"}
REQUIRED_FACTS = SUMMARY_CAPABILITIES | {RELEASE_FACT}
STATUS_TOKENS = {
    "已规划": "planned", "实验性": "experimental", "已实现待验证": "implemented",
    "已验证（限定环境）": "verified-scoped", "不支持": "unsupported", "已退役": "retired",
}
FACT_COMMENT = re.compile(r"<!--\s*fact\s*:(.*?)-->", re.I | re.S)
FACT_PAIR = re.compile(r"\s*([a-z0-9]+(?:-[a-z0-9]+)*)\s*=\s*([a-z0-9-]+)\s*")


def read(root, name):
    return (root / name).read_text(encoding="utf-8")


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
        markers = facts[name] = {}
        for comment in FACT_COMMENT.finditer(strip_fences(read(root, name))):
            pair = FACT_PAIR.fullmatch(comment[1])
            if not pair:
                errors.append(f"{name}: malformed fact marker")
                continue
            key, value = pair.groups()
            if key in markers:
                errors.append(f"{name}: duplicate fact marker {key}")
            markers[key] = value
            if key == RELEASE_FACT:
                if value not in RELEASE_VALUES:
                    errors.append(f"{name}: invalid fact value for {key}")
            elif key not in known:
                errors.append(f"{name}: unknown fact ID {key}")
            elif value not in STATUS_TOKENS.values():
                errors.append(f"{name}: invalid fact value for {key}")
            elif known[key] != value:
                errors.append(f"{name}: fact {key}={value} contradicts {CAPABILITIES} ({known[key]})")
        missing = REQUIRED_FACTS - markers.keys()
        if missing:
            errors.append(f"{name}: missing required facts: {', '.join(sorted(missing))}")
    if len(facts) == 2:
        left, right = (facts[n] for n in READMES)
        for key in sorted(left.keys() | right.keys()):
            if left.get(key) != right.get(key):
                errors.append(f"README facts differ for '{key}'")
