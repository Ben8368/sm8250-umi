#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build the pinned VA-API driver against the builder's Debian ARM64 libraries.
set -euo pipefail
export LC_ALL=C
[[ $# == 2 ]] || { echo "Usage: $0 SOURCE_ARCHIVE OUTPUT_DIR" >&2; exit 2; }
archive=$(realpath -e -- "$1")
output=$(realpath -m -- "$2")
[[ ! -e $output ]] || { echo 'Output must be new.' >&2; exit 2; }
sha=4d41db75958ef89bec9ecad6e75f6934d36936d78d813879d0d273e0e4c5c8ce
printf '%s  %s\n' "$sha" "$archive" | sha256sum --check --status || {
    echo 'qcom-va-driver source SHA-256 mismatch.' >&2; exit 1;
}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/source"
tar -xzf "$archive" -C "$work/source" --strip-components=1
source=$work/source
patch_file=$(dirname -- "${BASH_SOURCE[0]}")/0001-allow-display-order-with-older-iris.patch
printf '%s  %s\n' a29faa971942d712ffbb0e8310bee6c83c89d130cc9213c386559587673a404a "$patch_file" |
    sha256sum --check --status || { echo 'qcom-va-driver patch SHA-256 mismatch.' >&2; exit 1; }
patch --directory "$source" --strip 1 --fuzz 0 --batch --forward < "$patch_file"
cross=()
compiler=c++
case $(uname -m) in
    aarch64) ;;
    x86_64)
        compiler=aarch64-linux-gnu-g++
        cat > "$work/cross.ini" <<'EOF'
[binaries]
c = 'aarch64-linux-gnu-gcc'
cpp = 'aarch64-linux-gnu-g++'
ar = 'aarch64-linux-gnu-ar'
strip = 'aarch64-linux-gnu-strip'
pkgconfig = 'pkg-config'
[host_machine]
system = 'linux'
cpu_family = 'aarch64'
cpu = 'aarch64'
endian = 'little'
[properties]
pkg_config_libdir = ['/usr/lib/aarch64-linux-gnu/pkgconfig', '/usr/share/pkgconfig']
[built-in options]
c_args = ['-isystem', '/usr/include/aarch64-linux-gnu', '-isystem', '/usr/include']
cpp_args = ['-isystem', '/usr/include/aarch64-linux-gnu', '-isystem', '/usr/include']
EOF
        cross=(--cross-file "$work/cross.ini")
        ;;
    *) echo 'Use an ARM64 or x86_64 Linux builder.' >&2; exit 2 ;;
esac
meson setup "$work/build" "$source" "${cross[@]}" --prefix /usr \
    -Dlibdir=lib/aarch64-linux-gnu -Dbuildtype=release \
    -Dgpu_copy=enabled -Dvulkan_vpp=enabled -Dcdsp_vpp=disabled
meson compile -C "$work/build"
install -d -m755 -- "$output"
install -m644 -- "$work/build/qcom_drv_video.so" "$output/qcom_drv_video.so"
install -m644 -- "$source/LICENSE" "$output/LICENSE"
python3 - "$output" "$sha" "$work/build" "$compiler" <<'PY'
import hashlib, json, pathlib, subprocess, sys
root = pathlib.Path(sys.argv[1])
dependencies = json.loads(subprocess.check_output(
    ["meson", "introspect", "--dependencies", sys.argv[3]], text=True))
import re
versions = subprocess.check_output(
    ["readelf", "--version-info", str(root / "qcom_drv_video.so")], text=True)
limits = {"GLIBC": (2, 36), "GLIBCXX": (3, 4, 30), "CXXABI": (1, 3, 13)}
abi = sorted(set(re.findall(r"Name: ((?:GLIBC|GLIBCXX|CXXABI)_[^\s]+)", versions)))
for name in abi:
    family, number = name.split("_", 1)
    if not re.fullmatch(r"\d+(?:\.\d+)*", number) or tuple(map(int, number.split("."))) > limits[family]:
        raise SystemExit(f"qcom-va-driver requires unsupported fnOS ABI: {name}")
data = {"version": "1.2.0", "source_sha256": sys.argv[2],
        "patch_sha256": "a29faa971942d712ffbb0e8310bee6c83c89d130cc9213c386559587673a404a",
        "gpu_copy": True, "vulkan_vpp": True, "cdsp_vpp": False,
        "compiler": subprocess.check_output([sys.argv[4], "--version"], text=True).splitlines()[0],
        "meson": subprocess.check_output(["meson", "--version"], text=True).strip(),
        "abi": abi,
        "dependencies": {d["name"]: d.get("version", "") for d in dependencies},
        "files": {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                  for name in ("qcom_drv_video.so", "LICENSE")}}
(root / "build.json").write_text(json.dumps(data, indent=2) + "\n")
PY
