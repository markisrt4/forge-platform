//! @file cpu_probe.cpp
//! @brief Emit the existing register protocol from the shared SDK implementation.
#include <forge_platform/cpu.hpp>
#include <cstdio>

int main() {
    const auto r = forge::platform::cpu::detect().x86;
    if (!r.valid) return 1;
    std::printf("forge-x86-64-v1 %08x %08x %08x %08x %08x %08x ",
                r.ecx1, r.edx1, r.ebx7, r.ecx7, r.edx7, r.eax71);
    if (r.xcr0_valid) std::printf("%016llx\n", static_cast<unsigned long long>(r.xcr0));
    else std::puts("-");
    return 0;
}
