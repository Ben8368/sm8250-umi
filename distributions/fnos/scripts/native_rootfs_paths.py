# SPDX-License-Identifier: GPL-2.0-only
"""Path containment and replacement for the extracted root filesystem."""
import shutil


def inside(root, name):
    path = root / name
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"RootFS path escapes staging: {name}")
    return path


def replace_file(path, text):
    if path.exists() or path.is_symlink():
        path.unlink()  # Do not overwrite through a link or mutate a hardlinked sibling.
    path.write_text(text, encoding="utf-8")


def remove_path(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        raise ValueError(f"Unexpected special file: {path}")
