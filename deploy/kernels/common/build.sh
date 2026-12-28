#!/usr/bin/env bash
# Shared helpers for building and staging Linux kernel artifacts.

forge_verify_kernel_inputs() {
    local kernel=$1 pin=$2 bundle=$3
    test "$(git -C "$kernel" rev-parse HEAD)" = "$pin"
    test -z "$(git -C "$kernel" status --porcelain)"
    (cd "$bundle" && sha256sum -c SHA256SUMS)
}

forge_export_kernel_source() {
    local kernel=$1 pin=$2 destination=$3
    git -C "$kernel" archive "$pin" | tar -x -C "$destination"
}

forge_stage_kernel_modules() {
    local output=$1 release=$2 kbuild=$3
    mkdir "$output/module-stage"
    "$kbuild" INSTALL_MOD_PATH="$output/module-stage" DEPMOD=true modules_install
    rm -f -- "$output/module-stage/lib/modules/$release/build" \
        "$output/module-stage/lib/modules/$release/source"
}

forge_checksum_kernel_artifacts() (
    local output=$1
    shift
    cd "$output"
    find module-stage -type f -print0 | LC_ALL=C sort -z |
        xargs -0 -r sha256sum > modules.SHA256SUMS
    test -s modules.SHA256SUMS
    sha256sum "$@" modules.SHA256SUMS > SHA256SUMS
)
