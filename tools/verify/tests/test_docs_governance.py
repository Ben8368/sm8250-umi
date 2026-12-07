# SPDX-License-Identifier: GPL-2.0-only
"""Positive and negative tests for the documentation governance checker.

The fixture is an offline copy of this repository's own files. Each test makes one
change, runs the checker and expects (or does not expect) a specific finding.
"""
import contextlib
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve()
REPO = HERE.parents[3]
sys.path.insert(0, str(HERE.parents[1]))
import docs_governance as dg  # noqa: E402
import governance_evidence as evidence  # noqa: E402

GOOD_RECORD = {
    "level": "L2", "claim": "c", "result": "PASS", "date": "2026-12-07", "environment": "e",
    "origin": "ci", "repository": "o/r", "branch": "main", "source_sha": "a" * 40, "linux_sha": "b" * 40,
    "profile": "csot-90", "toolchain": "t", "config": "k", "artifact_sha256": "c" * 64,
    "commands": "x", "exit": "0", "scope": "s", "not_covered": "n", "ci_run_id": "1", "ci_attempt": "1",
}


def record_errors(**changes):
    record = {k: v for k, v in {**GOOD_RECORD, **changes}.items() if v is not None}
    errors = []
    evidence.check_record("test", record, errors)
    return errors


class FixtureCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="docs-governance-")
        cls.root = Path(cls.tmp)
        for name in dg.list_files(REPO):
            source = REPO / name
            if source.is_file():
                target = cls.root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.saved = {}

    def tearDown(self):
        for name, data in self.saved.items():
            path = self.root / name
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        for directory in sorted((self.root / "docs").rglob("*"), reverse=True):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()

    def remember(self, name):
        if name not in self.saved:
            path = self.root / name
            self.saved[name] = path.read_bytes() if path.exists() else None

    def read(self, name):
        return (self.root / name).read_text(encoding="utf-8")

    def write(self, name, text):
        self.remember(name)
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def append(self, name, text):
        self.write(name, self.read(name) + text)

    def replace(self, name, old, new, count=1):
        text = self.read(name)
        self.assertIn(old, text, f"fixture drifted: {old!r} not in {name}")
        self.write(name, text.replace(old, new, count))

    def delete(self, name):
        self.remember(name)
        (self.root / name).unlink()

    def errors(self):
        return dg.run(self.root)

    def assertRejected(self, fragment):
        errors = self.errors()
        self.assertTrue(any(fragment in e for e in errors), f"expected '{fragment}' in {errors}")

    def assertNoneMention(self, fragment):
        errors = [e for e in self.errors() if fragment in e]
        self.assertEqual([], errors)


class RealRepository(unittest.TestCase):
    def test_repository_passes(self):
        self.assertEqual([], dg.run(REPO))

    def test_command_line_succeeds(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, dg.main([str(REPO)]))

    def test_template_lists_every_evidence_field(self):
        text = (REPO / "docs/templates/evidence-record.md").read_text(encoding="utf-8")
        block = text.split("```umi-evidence-template\n", 1)[1].split("```", 1)[0]
        fields = {line.split(":", 1)[0] for line in block.splitlines() if ":" in line}
        self.assertEqual(set(evidence.EVIDENCE_FIELDS), fields)


class EvidenceRecords(unittest.TestCase):
    def test_valid_record(self):
        self.assertEqual([], record_errors())

    def test_not_run_needs_no_hashes(self):
        self.assertEqual([], record_errors(result="NOT RUN", source_sha=None, artifact_sha256=None))

    def test_missing_common_field(self):
        self.assertTrue(any("missing" in e for e in record_errors(not_covered=None)))

    def test_unknown_result_word(self):
        self.assertTrue(any("invalid result" in e for e in record_errors(result="OK")))

    def test_pass_requires_level_fields(self):
        self.assertTrue(any("requires artifact_sha256" in e for e in record_errors(artifact_sha256=None)))

    def test_short_digest(self):
        self.assertTrue(any("artifact_sha256" in e for e in record_errors(artifact_sha256="c" * 63)))

    def test_ci_origin_needs_run_and_attempt(self):
        self.assertTrue(any("ci_run_id" in e for e in record_errors(ci_run_id=None)))

    def test_emulator_is_not_l3(self):
        errors = record_errors(level="L3", environment="QEMU 9.0", device="umi", variant="csot",
                               authorization="record")
        self.assertTrue(any("emulator" in e for e in errors))

    def test_l2_needs_linux_or_firmware_sha(self):
        self.assertTrue(any("linux_sha or firmware_sha" in e for e in record_errors(linux_sha=None)))

    def test_bad_exit_value(self):
        self.assertTrue(any("exit must" in e for e in record_errors(exit="ok")))


class DocumentRules(FixtureCase):
    def test_fixture_is_clean(self):
        self.assertEqual([], self.errors())

    def test_missing_required_document(self):
        self.delete("docs/QUALITY.md")
        self.assertRejected("docs/QUALITY.md: required governance document is missing")

    def test_broken_link(self):
        self.append("docs/PRODUCT.md", "\n[x](missing-target.md)\n")
        self.assertRejected("missing link missing-target.md")

    def test_broken_anchor(self):
        self.append("docs/PRODUCT.md", "\n[x](GOVERNANCE.md#no-such-heading)\n")
        self.assertRejected("missing anchor")

    def test_missing_repository_path(self):
        self.append("docs/PRODUCT.md", "\nSee `tools/verify/no-such-tool.py`.\n")
        self.assertRejected("does not exist")

    def test_entry_budget(self):
        self.append("docs/CONTEXT.md", "x\n" * 40)
        self.assertRejected("docs/CONTEXT.md: budget exceeded")

    def test_budget_cannot_exceed_entry_ceiling(self):
        self.replace("docs/GOVERNANCE.md", "| `AGENTS.md` | 45 | 2200 |", "| `AGENTS.md` | 90 | 2200 |")
        self.assertRejected("exceeds the entry ceiling")

    def test_governance_document_cannot_be_exempted(self):
        self.replace("docs/GOVERNANCE.md", "| third-party |", "| history | `docs/CONTEXT.md` | x |\n| third-party |")
        self.assertRejected("must not be placed in an exempt scope")

    def test_more_than_three_priorities(self):
        self.append("docs/CONTEXT.md", "4. 第四项\n")
        self.assertRejected("needs 1-3 recent priorities")

    def test_retired_path_in_active_document(self):
        self.append("docs/PRODUCT.md", "\nBuild with renas.\n")
        self.assertRejected("retired path or entry point 'renas'")

    def test_retired_path_allowed_in_legacy_document(self):
        self.append("docs/umi-trimafs-vm.md", "\nrenas and rekernel are history.\n")
        self.assertNoneMention("docs/umi-trimafs-vm.md")

    def test_local_path_in_active_document(self):
        self.append("docs/PRODUCT.md", "\nSee D:\\work\\private\\log.txt\n")
        self.assertRejected("absolute local path in an active document")

    def test_local_path_allowed_in_history_and_local_scope(self):
        self.append("docs/archive/reviews/2026-12-07-docs-governance-audit.md", "\nD:\\work\\old\n")
        self.append("docs/xiaomi-umi/native-ota.md", "\nD:\\work\\old\n")
        self.assertNoneMention("absolute local path")

    def test_signed_url(self):
        self.append("docs/PRODUCT.md", "\nhttps://example.test/x?X-Amz-Signature=abc\n")
        self.assertRejected("signed or credential-bearing URL")

    def test_binary_artifact(self):
        self.write("boot/blob.img", "x")
        self.assertRejected("binary/firmware artifacts must not be tracked")

    def test_byte_order_mark(self):
        self.write("docs/PRODUCT.md", "\ufeff" + self.read("docs/PRODUCT.md"))
        self.assertRejected("UTF-8 BOM is not allowed")

    def test_carriage_return(self):
        self.write("docs/PRODUCT.md", self.read("docs/PRODUCT.md").replace("\n", "\r\n", 1))
        self.assertRejected("CR byte found")

    def test_third_party_snapshot_is_exempt(self):
        self.write("platforms/qualcomm/sm8250/sources/x/README.md", "[x](missing.md)\r\nD:\\a\\b\r\n")
        self.assertNoneMention("sources/x/README.md")


class AdrRules(FixtureCase):
    def test_duplicate_number(self):
        first = sorted(p.name for p in (self.root / "docs/ADR").glob("0001-*.md"))[0]
        self.write("docs/ADR/0001-copy.md", self.read(f"docs/ADR/{first}"))
        self.assertRejected("duplicate ADR number 0001")

    def test_invalid_status(self):
        name = sorted(p.name for p in (self.root / "docs/ADR").glob("0001-*.md"))[0]
        self.replace(f"docs/ADR/{name}", "- 状态：Accepted", "- 状态：Maybe")
        self.assertRejected("invalid 状态")

    def test_index_without_file(self):
        name = sorted(p.name for p in (self.root / "docs/ADR").glob("0002-*.md"))[0]
        self.delete(f"docs/ADR/{name}")
        self.assertRejected("indexed ADR 0002 has no file")

    def test_unindexed_adr(self):
        text = self.read("docs/ADR/0001-documentation-governance-ssot.md")
        self.write("docs/ADR/0009-extra.md", text.replace("0001", "0009"))
        self.assertRejected("ADR 0009 is not indexed")

    def test_missing_section(self):
        name = sorted(p.name for p in (self.root / "docs/ADR").glob("0001-*.md"))[0]
        self.replace(f"docs/ADR/{name}", "## 后果", "## 其他")
        self.assertRejected("missing section '## 后果'")


class CapabilityAndFactRules(FixtureCase):
    def test_invalid_status_word(self):
        self.replace("docs/xiaomi-umi/capabilities.md", "| 已规划 |", "| 计划中 |")
        self.assertRejected("invalid status")

    def test_duplicate_identifier(self):
        self.replace("docs/xiaomi-umi/capabilities.md", "| abl-linux-boot |",
                     "| uboot-native | x | 已规划 | y | z |\n| abl-linux-boot |")
        self.assertRejected("duplicate capability ID uboot-native")

    def test_invalid_identifier(self):
        self.replace("docs/xiaomi-umi/capabilities.md", "| abl-linux-boot |", "| ABL Linux | ")
        self.assertRejected("invalid capability ID")

    def test_verified_needs_evidence_and_boundary(self):
        self.replace("docs/xiaomi-umi/capabilities.md", "| abl-linux-boot |",
                     "| tmp-cap | x | 已验证（限定环境） | 无 |  |\n| abl-linux-boot |")
        self.assertRejected("verified capability tmp-cap needs an evidence link and a boundary")

    def test_readme_fact_contradicts_capability_table(self):
        for name in dg.READMES:
            self.replace(name, "uboot-native=planned", "uboot-native=verified-scoped")
        self.assertRejected("contradicts")

    def test_translations_must_agree(self):
        self.replace("README.zh-CN.md", "uboot-native=planned", "uboot-native=unsupported")
        self.assertRejected("README facts differ for 'uboot-native'")

    def test_invalid_fact_value(self):
        for name in dg.READMES:
            self.replace(name, "uboot-native=planned", "uboot-native=done")
        self.assertRejected("invalid fact value")

    def test_missing_fact_markers(self):
        self.write("README.md", "# x\n")
        self.assertRejected("no fact markers")


class RecordRules(FixtureCase):
    def test_emulator_l3_claim_in_document(self):
        block = ("\n```umi-evidence\nlevel: L3\nclaim: c\nresult: PASS\ndate: 2026-12-07\nenvironment: QEMU\n"
                 "origin: local\nrepository: o/r\nbranch: b\nsource_sha: " + "a" * 40 + "\nlinux_sha: " + "b" * 40 +
                 "\nprofile: p\ntoolchain: t\nconfig: c\ndevice: d\nvariant: v\nauthorization: a\n"
                 "artifact_sha256: " + "c" * 64 + "\ncommands: x\nexit: 0\nscope: s\nnot_covered: n\n```\n")
        self.append("docs/PRODUCT.md", block)
        self.assertRejected("an emulator run cannot be L3")

    def test_unknown_field_in_document(self):
        self.append("docs/PRODUCT.md", "\n```umi-evidence\nlevel: L0\nmystery: 1\n```\n")
        self.assertRejected("unrecognized line")

    def test_duplicate_risk_identifier(self):
        self.append("docs/RISK_REGISTER.md", "| R-001 | 重复 | 影响 | 条件 |\n")
        self.assertRejected("duplicate ID R-001")

    def test_identifier_in_wrong_register(self):
        self.append("docs/RISK_REGISTER.md", "| TD-900 | x | y | z |\n")
        self.assertRejected("belongs in the other register")


class ArchiveRules(FixtureCase):
    def test_undated_archive_record(self):
        self.write("docs/archive/reviews/undated.md", "# 无日期\n")
        self.assertRejected("archive record needs '日期：YYYY-MM-DD'")

    def test_unindexed_history_document(self):
        self.write("docs/xiaomi-umi/evidence/new-record/README.md", "# 记录\n")
        self.assertRejected("not listed in docs/archive/README.md")

    def test_index_entry_needs_date(self):
        self.replace("docs/archive/README.md", "| 2026-11-26 | [Btrfs P0 RAM 验收]", "| 无 | [Btrfs P0 RAM 验收]")
        self.assertRejected("needs a date")


if __name__ == "__main__":
    unittest.main()
