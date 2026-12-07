# SPDX-License-Identifier: GPL-2.0-only
"""Check explicit evidence records without asserting real-world results."""
import re


RESULTS = ("PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE", "UNKNOWN")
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


def evidence_blocks(text):
    return [m for m in re.finditer(r"^```umi-evidence\n(.*?)^```", text, re.M | re.S)]


def check_evidence(root, files, errors):
    for name in files:
        if not name.endswith(".md") or name.startswith("docs/templates/"):
            continue
        text = (root / name).read_text(encoding="utf-8")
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
