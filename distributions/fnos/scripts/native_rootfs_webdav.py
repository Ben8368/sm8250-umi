# SPDX-License-Identifier: GPL-2.0-only
"""Initialize the fnOS WebDAV configuration without replacing existing settings."""
from native_rootfs_paths import inside


WEB_DAV_CONFIG = "usr/trim/etc/webdav.conf"
# share_service opens the file with r+ when saving options. The pinned donor
# does not supply it. The WebUI switch starts the service, but does not enable
# a transport. Offer HTTPS when started and leave cleartext HTTP disabled.
WEB_DAV_DEFAULT = (
    "[server]\n"
    "http = false\n"
    "https = true\n"
    "infinity = false\n"
    "http_port = 5005\n"
    "https_port = 5006\n"
)


def initialize_webdav_config(root):
    path = inside(root, WEB_DAV_CONFIG)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Unexpected WebDAV configuration: {WEB_DAV_CONFIG}")
    if path.exists():
        return
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(WEB_DAV_DEFAULT)
    path.chmod(0o644)
