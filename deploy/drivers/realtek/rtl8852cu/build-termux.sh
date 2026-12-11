#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 ]]; then
    echo "Usage: $0 DRIVER.deb R1_KERNEL_OUTPUT" >&2
    exit 2
fi

package=$(realpath "$1")
kernel_out=$(realpath "$2")
expected_sha=18477df16e40a4d1559e6ea5d70f0868868de4b59aa13f85e303866526f0e54f
release=6.12.73-forge-foundation-r1

printf '%s  %s\n' "$expected_sha" "$package" | sha256sum -c -
test "$(dpkg-deb -f "$package" Package)" = rtl8852cu-dkms
test "$(dpkg-deb -f "$package" Version)" = 1.19.22-103b4
test "$(cat "$kernel_out/include/config/kernel.release")" = "$release"
test -s "$kernel_out/Module.symvers"

work=$(mktemp -d "${TMPDIR:-${PREFIX:?Run this from Termux}/tmp}/rtl8852cu-r1.XXXXXXXX")
printf 'Driver build directory: %s\n' "$work"
dpkg-deb -x "$package" "$work/extracted"
driver="$work/extracted/usr/src/rtl8852cu-1.19.22"
test -f "$driver/Makefile"

python3 - "$driver" <<'PY'
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
flags = {
    "-Wno-enum-int-mismatch",
    "-Wno-old-style-declaration",
    "-Wno-restrict",
    "-Wno-discarded-qualifiers",
}
pattern = re.compile(r"(?<!\S)(?:" + "|".join(map(re.escape, sorted(flags))) + r")(?!\S)")
changes = {}
found = set()
for path in sorted(set(root.rglob("Makefile")) | set(root.rglob("*.mk"))):
    text = path.read_text()
    found.update(pattern.findall(text))
    updated = pattern.sub("", text)
    if updated != text:
        changes[path] = updated

if found != flags:
    sys.exit("Expected GCC-only flags not found: " + ", ".join(sorted(flags - found)))
for path, updated in changes.items():
    path.write_text(updated)
PY

make -C "$driver" -j"${JOBS:-2}" all \
    KVER="$release" KSRC="$kernel_out" \
    ARCH=arm64 LLVM=1 CC=clang HOSTCC=clang \
    2>&1 | tee "$work/build.log"

module="$driver/8852cu.ko"
test -s "$module"
header=$(LC_ALL=C llvm-readelf -h "$module")
grep -Eq 'Class:[[:space:]]+ELF64$' <<< "$header"
grep -Eq 'Machine:[[:space:]]+AArch64$' <<< "$header"
metadata=$(llvm-readelf -p .modinfo "$module")
grep -Eq 'vermagic=6\.12\.73-forge-foundation-r1([[:space:]]|$)' <<< "$metadata"
grep -Eq 'name=8852cu[[:space:]]*$' <<< "$metadata"
grep -Fiq 'alias=usb:v0BDApC832d*dc*dsc*dp*icFFiscFFipFFin*' <<< "$metadata"

printf 'Built module: %s\n' "$module"
