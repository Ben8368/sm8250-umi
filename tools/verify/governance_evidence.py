# SPDX-License-Identifier: GPL-2.0-only
"""Check explicit evidence records without asserting real-world results."""
from datetime import date
import re


RESULTS = ("PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE", "UNKNOWN")
DIGESTS = {"source_sha": 40, "linux_sha": 40, "firmware_sha": 40, "artifact_sha256": 64}
# A positive decimal ID/attempt, bounded to signed 64/32 bits respectively.
CI_NUMBERS = {"ci_run_id": 2**63 - 1, "ci_attempt": 2**31 - 1}
NON_DEVICE = re.compile(r"\b(?:qemu\w*|emulat\w*|simulat\w*|wsl\d*|host[- ]only|"
                        r"host[- ](?:test|fixture|regression)\w*|synthetic)\b|模拟器|主机(?:测试|回归)", re.I)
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
                    errors.append(f"{where}: unrecognized line")
                elif match.group(1) in record:
                    errors.append(f"{where}: duplicate field {match.group(1)}")
                else:
                    record[match.group(1)] = match.group(2).strip()
            check_record(where, record, errors)


def na(value):
    match = re.fullmatch(r"NOT APPLICABLE: (.+)", value)
    return bool(match and meaningful(match[1]))


def meaningful(value):
    value = value.strip().upper()
    return value not in {"", "UNKNOWN", "N/A", "NA", "NONE", "TBD", "-"} and not value.startswith("NOT APPLICABLE")


def digest(key, value):
    return bool(re.fullmatch(rf"[0-9a-f]{{{DIGESTS[key]}}}", value) and value.strip("0"))


def check_exit(where, result, value, errors):
    if not re.fullmatch(r"-?[0-9]+", value):
        if not na(value):
            errors.append(f"{where}: exit must be an integer or NOT APPLICABLE: <reason>")
    elif result in {"NOT RUN", "NOT APPLICABLE"}:
        errors.append(f"{where}: {result} requires NOT APPLICABLE: <reason> for exit")
    elif result == "PASS" and value.lstrip("-").strip("0"):
        errors.append(f"{where}: PASS requires exit 0 or NOT APPLICABLE: <reason>")


def check_ci(where, record, errors):
    origin = record.get("origin")
    if origin is not None and origin not in {"ci", "local"}:
        errors.append(f"{where}: origin must be 'ci' or 'local'")
    for key, limit in CI_NUMBERS.items():
        if origin == "ci":
            value = record.get(key, "")
            if not re.fullmatch(rf"[1-9][0-9]{{0,{len(str(limit)) - 1}}}", value) or int(value) > limit:
                errors.append(f"{where}: CI origin requires positive decimal {key} <= {limit}")
        elif key in record:
            errors.append(f"{where}: {key} requires CI origin")


def check_record(where, record, errors):
    level = record.get("level")
    if level not in EVIDENCE_PASS:
        errors.append(f"{where}: level must be L0-L3")
        return
    missing = [k for k in EVIDENCE_COMMON if not record.get(k, "").strip()]
    if missing:
        errors.append(f"{where}: missing {', '.join(missing)}")
    result = record.get("result")
    if result not in RESULTS:
        errors.append(f"{where}: invalid result")
    if "date" in record:
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", record["date"]):
                raise ValueError
            date.fromisoformat(record["date"])
        except ValueError:
            errors.append(f"{where}: invalid date")
    if "exit" in record:
        check_exit(where, result, record["exit"], errors)
    check_ci(where, record, errors)
    if level == "L3" and any(NON_DEVICE.search(record.get(k, "")) for k in ("environment", "device")):
        errors.append(f"{where}: an emulator run or host-only test cannot be L3")
    for key in DIGESTS.keys() & record.keys():
        value = record[key]
        if not (digest(key, value) or na(value) or (result != "PASS" and value == "UNKNOWN")):
            errors.append(f"{where}: {key} must be a full lowercase hex digest or NOT APPLICABLE: <reason>")
    if result != "PASS":
        return
    for key in EVIDENCE_PASS[level]:
        valid = digest(key, record.get(key, "")) if key in DIGESTS else meaningful(record.get(key, ""))
        if not valid:
            errors.append(f"{where}: PASS at {level} requires {key}")
    if level in ("L2", "L3") and not any(digest(key, record.get(key, "")) for key in ("linux_sha", "firmware_sha")):
        errors.append(f"{where}: PASS at {level} requires linux_sha or firmware_sha as a full SHA")
