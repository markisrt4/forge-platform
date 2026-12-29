//! @file cpu_probe.cpp
//! @brief Emit one versioned x86-64 register observation for the parent process.
#include <cpuid.h>
#include <cstdio>

#if !defined(__x86_64__)
#error "forge-cpu-probe requires x86-64"
#endif

//! @brief Read only supported CPUID leaves and OS-enabled extended state.
int main() {
    const unsigned maximum = __get_cpuid_max(0, nullptr);
    if (maximum < 1) {
        return 1;
    }

    unsigned a, b, c, d, ecx1, edx1;
    __cpuid_count(1, 0, a, b, ecx1, edx1);
    unsigned ebx7 = 0, ecx7 = 0, edx7 = 0, eax71 = 0;
    if (maximum >= 7) {
        unsigned last;
        __cpuid_count(7, 0, last, ebx7, ecx7, edx7);
        if (last >= 1) {
            __cpuid_count(7, 1, eax71, b, c, d);
        }
    }

    constexpr unsigned xsave = 1u << 26;
    constexpr unsigned osxsave = 1u << 27;
    unsigned low = 0, high = 0;
    const bool enabled = (ecx1 & (xsave | osxsave)) == (xsave | osxsave);
    if (enabled) {
        __asm__ volatile("xgetbv" : "=a"(low), "=d"(high) : "c"(0));
    }

    std::printf("forge-x86-64-v1 %08x %08x %08x %08x %08x %08x ",
                ecx1, edx1, ebx7, ecx7, edx7, eax71);
    if (enabled) {
        std::printf("%08x%08x\n", high, low);
    } else {
        std::puts("-");
    }
    return 0;
}
