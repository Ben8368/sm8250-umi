# SPDX-License-Identifier: GPL-2.0-only
"""Shared Markdown parsing for offline governance checks."""
import re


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
