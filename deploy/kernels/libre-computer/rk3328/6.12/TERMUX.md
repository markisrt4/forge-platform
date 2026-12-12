# Build Renegade R1 on Termux

Run from the Forge Platform checkout. Install the tools once:

    pkg install git python curl clang lld llvm make bc bison flex openssl libelf pkg-config

Initialize the pinned kernel source and build R1:

    git submodule update --init -- sources/libretech-linux
    bash deploy/kernels/libre-computer/rk3328/6.12/build-termux-r1.sh

For compiler caching, install ccache and set FORGE_CCACHE=1 when running
the kernel script. Set CCACHE_DIR to a persistent cache directory.

To build RTL8852CU, use the validated kernel output path printed by the
kernel script. The driver script checks the pinned package SHA-256 and
extracts it without installing it:

    work=$(mktemp -d "${TMPDIR:-$PREFIX/tmp}/rtl8852cu-input.XXXXXXXX")
    curl -fL https://linux.brostrend.com/rtl8852cu-dkms.deb -o "$work/rtl8852cu-dkms.deb"
    bash deploy/drivers/realtek/rtl8852cu/build-termux.sh "$work/rtl8852cu-dkms.deb" "$out"

Set out to the validated kernel output directory before running the driver
command. Keep its sibling source directory if you want to rebuild the
driver without compiling the kernel again.

The saved GitHub prerelease is renegade-r1-termux-1fb94f8. Download the
archive and checksum from the release and run sha256sum -c on the checksum
before removing local copies. Keep the Forge Platform checkout and its
kernel submodule for future builds.
