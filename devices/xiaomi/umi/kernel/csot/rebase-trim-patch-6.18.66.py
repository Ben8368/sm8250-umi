# SPDX-License-Identifier: GPL-2.0-only
"""Rebase reviewed trim patch contexts first reviewed on Linux 6.18.66 and also used on 6.18.67."""
from pathlib import Path
import re
import sys


def rebase_trimacl(patch):
    hunk_start = patch.index(b"@@ -1660,6 +1695,12 @@ struct super_block {\n")
    hunk_end = patch.index(b"\n@@ ", hunk_start)
    hunk = patch[hunk_start:hunk_end]
    before = b" } __randomize_layout;\n \n static inline struct user_namespace *i_user_ns(const struct inode *inode)"
    after = b" \n #ifdef CONFIG_CGROUP_WRITEBACK\n \t/*"
    if not hunk.endswith(before):
        raise ValueError("Unexpected trimacl super_block hunk context")
    return patch[:hunk_end - len(before)] + after + patch[hunk_end:]



def rebase_btrfs(patch):
    start = patch.index(b"diff --git a/fs/btrfs/zoned.c b/fs/btrfs/zoned.c\n")
    end = patch.index(b"diff --git a/fs/btrfs/zoned.h b/fs/btrfs/zoned.h\n", start)
    zoned = patch[start:end]
    hunk = zoned.index(b"@@ -3170,22 +3177,12 @@")
    next_hunk = zoned.index(b"@@ -3199,3 +3196,58 @@", hunk)
    # Retain the stable metadata write-pointer reset. The trim patch only
    # needs to add diagnostics to the assertion at this site.
    reset = zoned[hunk:next_hunk].splitlines(keepends=True)
    removed = [line for line in reset if line.startswith(b"-")]
    if len(removed) != 12 or removed[-1] != b"-\t\tASSERT(reclaimed == bg->zone_capacity);\n":
        raise ValueError("Unexpected btrfs zone reset hunk")
    reset = [b" " + line[1:] if line in removed[:-1] else line for line in reset]
    reset[0] = reset[0].replace(b"+3177,12", b"+3177,23")
    # 6.18.66 retries failed resets and returns their error. Append the new
    # statistics printer after that function, preserving retry and error handling.
    tail = zoned[next_hunk:]
    marker = b" \n \treturn 0;\n }\n+\n+void btrfs_show_zoned_stats("
    if tail.count(marker) != 1:
        raise ValueError("Unexpected btrfs stats context")
    tail = tail.replace(b"+3196,58", b"+3207,58", 1)
    tail = tail.replace(marker, marker.replace(b"return 0;", b"return ret;"), 1)
    return patch[:start] + zoned[:hunk] + b"".join(reset) + tail + patch[end:]


def edit_hunk(patch, file, header, edit):
    start = patch.index(f"diff --git a/fs/btrfs/{file}.c b/fs/btrfs/{file}.c\n".encode())
    section_end = patch.index(b"\ndiff --git ", start)
    section = patch[start:section_end]
    match, = re.finditer(rb"^@@ " + re.escape(header) + rb" @@[^\n]*\n(?:[ +\\-][^\n]*\n)*",
                         section, re.MULTILINE)
    return patch[:start + match.start()] + edit(match[0]) + patch[start + match.end():]


def replace_once(data, old, new):
    if data.count(old) != 1:
        raise ValueError(f"Unexpected 6.18.67 Btrfs hunk context: {old!r}")
    return data.replace(old, new, 1)


def rebase_btrfs_67(patch):
    patch = rebase_btrfs(patch)
    # Stable already switched the callback to io_tw_req and guards add_rchar
    # against negative errors. Do not put either older hunk back.
    for header in (b"-4659,8 +4533,9", b"-4705,7 +4580,7"):
        patch = edit_hunk(patch, "ioctl", header, lambda h: b"")
    # Keep Stable's shared-source reflink locking and optimistic writeback.
    patch = edit_hunk(patch, "reflink", b"-805,25 +749,34", lambda h: replace_once(
        h, b" static int btrfs_remap_file_range_prep(struct file *file_in, loff_t pos_in,",
        b" static u64 calc_remap_wb_len(struct btrfs_inode *src_inode, loff_t off, loff_t len,"))
    patch = edit_hunk(patch, "reflink", b"-921,6 +878,9", lambda h: replace_once(replace_once(
        h, b"-921,6 +878,9", b"-921,8 +878,11"),
        b" \tint ret;", b" \tu64 wb_start, wb_len;\n \tbool src_downgraded = false;\n \tint ret;"))
    # Device-list rollback still needs a grace period after list_del_rcu().
    return edit_hunk(patch, "volumes", b"-3072,9 +3029,6", lambda h: replace_once(replace_once(
        h, b"-3072,9 +3029,6", b"-3072,10 +3029,7"),
        b" error_trans:", b" \tsynchronize_rcu();\n error_trans:"))


def rebase_btrfs_api_67(patch):
    # 0045's old callback ABI conversion is no longer needed: 6.18.67
    # has the same io_tw_req API as 7.0, plus the guarded accounting.
    for header in (b"-4533,9 +4619,8", b"-4580,7 +4665,7"):
        patch = edit_hunk(patch, "ioctl", header, lambda h: b"")
    return patch


if __name__ == "__main__":
    kind, source, target = sys.argv[1:]
    rebase = {"trimacl": rebase_trimacl, "btrfs": rebase_btrfs, "btrfs-67": rebase_btrfs_67,
              "btrfs-api-67": rebase_btrfs_api_67}[kind]
    Path(target).write_bytes(rebase(Path(source).read_bytes()))
