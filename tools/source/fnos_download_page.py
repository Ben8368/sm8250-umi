# SPDX-License-Identifier: GPL-2.0-only
"""Discover the current UEFI ISO from the official fnOS download page."""
import json
import re
import urllib.request
from urllib.parse import urlsplit

DOWNLOAD_PAGE = "https://fnnas.com/download-arm"


def discover_latest(page):
    """Read the ISO entry from the official page's Next.js download list."""
    pattern = r'self\.__next_f\.push\(\[1,("(?:\\.|[^"\\])*")\]\)'
    entries = {}
    for match in re.finditer(pattern, page):
        chunk = json.loads(match.group(1))
        for marker in re.finditer(r'"downloadLinks":', chunk):
            links, _ = json.JSONDecoder().raw_decode(chunk[marker.end():].lstrip())
            if not isinstance(links, list):
                continue
            for item in links:
                url = item.get("url", "")
                parsed = urlsplit(url)
                if not (item.get("name", "").startswith("UEFI ARM") and
                        parsed.scheme == "https" and parsed.netloc == "iso.liveupdate.fnnas.com"
                        and parsed.path.startswith("/arm/iso/") and parsed.path.endswith(".iso")
                        and not parsed.query and not parsed.fragment):
                    continue
                filename = parsed.path.rsplit("/", 1)[-1]
                md5 = item.get("hash", "").lower()
                if not re.fullmatch(r"[A-Za-z0-9_.-]+\.iso", filename) or not re.fullmatch(r"[0-9a-f]{32}", md5):
                    raise ValueError("Invalid official ISO metadata")
                entries[url] = {"direct_url": url, "artifact": filename, "official_md5": md5}
    if len(entries) != 1:
        raise ValueError("Expected exactly one current official UEFI ARM ISO")
    return next(iter(entries.values()))


def fetch_latest_metadata():
    with urllib.request.urlopen(DOWNLOAD_PAGE, timeout=30) as response:
        page = response.read(4 * 1024 * 1024 + 1)
    if len(page) > 4 * 1024 * 1024:
        raise ValueError("Official download page exceeds size limit")
    return discover_latest(page.decode("utf-8"))
