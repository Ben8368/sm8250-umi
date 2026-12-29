# Contributing

Use a reviewable topic branch and keep one concern per pull request. State the affected layer (platform, device, boot, distribution or tools), source and patch pins, and license provenance. Keep functional changes separate from vendor snapshot imports, hardware evidence and documentation restructuring.

## Local checks

Follow the [language boundaries](docs/ARCHITECTURE.md) and [source size gate](docs/QUALITY.md).

On Linux install Python 3.11+, PyYAML, a host C compiler, `patch`, Git and `device-tree-compiler`, then run:

```bash
bash tools/verify/ci-check.sh
python -B tools/verify/docs_governance.py
python -B tools/verify/source_size.py
python -B -m unittest discover -v -s tools/verify/tests
```

Run the relevant builder or distribution regression as well. The guestfs tests need a bootable host appliance; run the [fixture workflow command](.github/workflows/build-fnos-image.yml) on a qualified Linux host. Record PASS, FAIL, BLOCKED, NOT RUN or NOT APPLICABLE for each check with its exit result. A missing tool is BLOCKED, not PASS. See [docs/CI.md](docs/CI.md).

## Documentation

Every fact has one authoritative document ([docs/GOVERNANCE.md](docs/GOVERNANCE.md)); other documents link to it instead of repeating it. Change the authority in the same pull request that changes behavior. Capability status lives only in the [capability table](docs/xiaomi-umi/capabilities.md), and evidence is graded L0 to L3 by [docs/QUALITY.md](docs/QUALITY.md). Add a dated record under `docs/archive/` instead of rewriting history. Record unproven assumptions in the [risk register](docs/RISK_REGISTER.md) and deliberate compromises in the [technical debt register](docs/TECH_DEBT.md). Durable decisions get an [ADR](docs/ADR/README.md).

## Pull requests

Pull requests are merged with Squash and merge only; write the PR title and description as the final commit message. Fill in the pull request template. Checked boxes state what you did; they do not show that a feature works, that CI passed, or that merging is authorized. Report kernel, fnOS userspace and OTA results separately, and never present QEMU, host tests or compilation as device acceptance.

## Limits

Do not upload vendor donor files, firmware, device identifiers, private logs, signed URLs or credentials. Any physical validation needs separate explicit approval and a matching stock DTBO preflight. See [device acceptance](docs/xiaomi-umi/device-acceptance.md), [architecture](docs/ARCHITECTURE.md) and [NOTICE](NOTICE.md). Preserve SPDX and copyright notices in every file you touch.
