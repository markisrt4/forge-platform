#!/usr/bin/env bash
set -euo pipefail

recipe=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(git -C "$recipe" rev-parse --show-toplevel)
source "$root/deploy/kernels/common/build.sh"
kernel="$root/sources/libretech-linux"
pin=$(cat "$recipe/bundle/source.commit")
forge_verify_kernel_inputs "$kernel" "$pin" "$recipe/bundle"

work=$(mktemp -d "${TMPDIR:-${PREFIX:?Run this from Termux}/tmp}/renegade-r1.XXXXXXXX")
source_dir="$work/source"
output="$work/output"
mkdir "$source_dir" "$output"
printf 'Build directory: %s\n' "$work"

forge_export_kernel_source "$kernel" "$pin" "$source_dir"
git -C "$source_dir" apply "$recipe/bundle/vepu2.patch"
git -C "$source_dir" apply "$recipe/termux-host-tools.patch"
python3 "$recipe/apply-dma-policy.py" "$source_dir"
python3 "$recipe/apply-mpp-safety.py" "$source_dir"
python3 "$recipe/apply-mpp-runtime.py" "$source_dir"

cp "$recipe/bundle/kernel.config" "$output/.config"
bash "$source_dir/scripts/config" --file "$output/.config" \
    --disable IOMMU_DEFAULT_DMA_STRICT \
    --disable IOMMU_DEFAULT_DMA_LAZY \
    --enable IOMMU_DEFAULT_PASSTHROUGH \
    --disable ROCKCHIP_MPP_SERVICE \
    --disable ROCKCHIP_MPP_VEPU2 \
    --set-str LOCALVERSION "-forge-foundation-r1"
cp "$output/.config" "$output/config.input"

build() {
    make -C "$source_dir" O="$output" ARCH=arm64 LLVM=1 LOCALVERSION= "$@"
}

build olddefconfig
python3 - "$output/config.input" "$output/.config" <<'PY'
import sys
from pathlib import Path

def enabled(path):
    return dict(
        line.split("=", 1)
        for line in Path(path).read_text().splitlines()
        if line.startswith("CONFIG_") and line.endswith(("=y", "=m"))
    )

expected, actual = map(enabled, sys.argv[1:])
allowed = {
    "CONFIG_GCC_PLUGINS", "CONFIG_CC_CAN_LINK", "CONFIG_CC_CAN_LINK_STATIC",
    "CONFIG_AS_IS_GNU", "CONFIG_CC_HAS_MIN_FUNCTION_ALIGNMENT", "CONFIG_CC_IS_GCC",
    "CONFIG_CC_NO_ARRAY_BOUNDS", "CONFIG_CC_NO_STRINGOP_OVERFLOW",
    "CONFIG_GCC_SUPPORTS_DYNAMIC_FTRACE_WITH_ARGS", "CONFIG_LD_IS_BFD",
}
if actual.get("CONFIG_IOMMU_DEFAULT_PASSTHROUGH") != "y":
    sys.exit("Required IOMMU passthrough configuration lost")
lost = sorted(k for k, v in expected.items() if actual.get(k) != v and k not in allowed)
if lost:
    sys.exit("Unexpected R1 config changes:\n" + "\n".join(lost))
PY

build -j"${JOBS:-2}" Image modules dtbs 2>&1 | tee "$work/compile.log"
image=arch/arm64/boot/Image
dtb=arch/arm64/boot/dts/rockchip/rk3328-roc-cc.dtb
release=$(cat "$output/include/config/kernel.release")
test "$release" = 6.12.73-forge-foundation-r1
test -s "$output/$image"
test -s "$output/$dtb"
test ! -e "$output/drivers/video/rockchip/mpp/rk_vcodec.ko"

forge_stage_kernel_modules "$output" "$release" build
printf '%s\n' "$release" > "$output/kernel.release"
printf '%s\n' foundation > "$output/kernel.mode"
forge_checksum_kernel_artifacts "$output" \
    .config kernel.release kernel.mode "$image" "$dtb" Module.symvers System.map
python3 "$recipe/validate-artifacts.py" "$output"
printf 'Validated R1 build output: %s\n' "$output"
