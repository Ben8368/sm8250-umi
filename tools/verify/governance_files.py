# SPDX-License-Identifier: GPL-2.0-only
"""Common repository file access for documentation checks."""
from pathlib import Path

VENDOR = "platforms/qualcomm/sm8250/sources/"


def read(root, name):
    return (Path(root) / name).read_text(encoding="utf-8")


def is_vendor(name):
    return name.startswith(VENDOR)
