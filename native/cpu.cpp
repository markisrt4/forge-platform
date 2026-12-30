//! @file cpu.cpp
//! @brief Baseline-only CPU detection shared by the SDK and diagnostic executables.
#include <forge_platform/cpu.hpp>
#if defined(__linux__) && defined(__x86_64__)
#include <cpuid.h>
#include <sched.h>
#elif defined(__linux__) && (defined(__arm__) || defined(__aarch64__))
#include <errno.h>
#include <sys/auxv.h>
#include <sys/prctl.h>
#endif

namespace forge::platform::cpu {
namespace {
constexpr unsigned bit(unsigned i) { return 1u << i; }
constexpr unsigned save = bit(26) | bit(27);

#if defined(__linux__) && defined(__x86_64__)
int singleton() noexcept {
    cpu_set_t mask;
    CPU_ZERO(&mask);
    if (sched_getaffinity(0, sizeof(mask), &mask) || CPU_COUNT(&mask) != 1) return -1;
    for (int i = 0; i < CPU_SETSIZE; ++i)
        if (CPU_ISSET(i, &mask)) return i;
    return -1;
}
#endif

#if defined(__linux__) && defined(__aarch64__)
unsigned length(int option) noexcept {
    int raw = prctl(option, 0UL, 0UL, 0UL, 0UL);
    unsigned bytes = raw & 0xffff;
    return raw >= 0 && bytes <= 256 && bytes % 16 == 0 ? bytes : 0;
}
#endif
} // namespace

Capabilities detect() noexcept {
    Capabilities caps;
#if defined(__linux__) && defined(__x86_64__)
    caps.architecture = Architecture::x86_64;
    const int first = singleton();
    const unsigned maximum = __get_cpuid_max(0, nullptr);
    if (!maximum) return caps;
    Registers& r = caps.x86;
    unsigned a, b, c, d;
    __cpuid_count(1, 0, a, b, r.ecx1, r.edx1);
    r.valid = true;
    if (maximum >= 7) {
        __cpuid_count(7, 0, a, r.ebx7, r.ecx7, r.edx7);
        if (a >= 1) __cpuid_count(7, 1, r.eax71, b, c, d);
    }
    if ((r.ecx1 & save) == save) {
        __asm__ volatile("xgetbv" : "=a"(a), "=d"(d) : "c"(0));
        r.xcr0 = (uint64_t(d) << 32) | a;
        r.xcr0_valid = true;
    }
    if (first >= 0 && singleton() == first) caps.single_cpu = first;
#elif defined(__linux__) && (defined(__arm__) || defined(__aarch64__))
    const int saved = errno;
    errno = 0;
    caps.hwcap = getauxval(AT_HWCAP);
    caps.hwcap_valid = errno == 0;
    errno = 0;
    caps.hwcap2 = getauxval(AT_HWCAP2);
    caps.hwcap2_valid = errno == 0;
#if defined(__aarch64__)
    caps.architecture = Architecture::aarch64;
    // Linux PR_SVE_GET_VL and PR_SME_GET_VL, independently per calling thread.
    if (caps.hwcap_valid && (caps.hwcap & bit(22))) caps.sve_bytes = length(51);
    if (caps.hwcap2_valid && (caps.hwcap2 & bit(23))) caps.sme_bytes = length(64);
#else
    caps.architecture = Architecture::arm32;
#endif
    errno = saved;
#endif
    return caps;
}

bool supports(const Capabilities& caps, Isa isa) noexcept {
    if (isa == Isa::portable) return true;
    if (caps.architecture == Architecture::x86_64) {
        const Registers& r = caps.x86;
        if (!r.valid || !(r.edx1 & bit(25))) return false;
        if (isa == Isa::sse) return true;
        if (!(r.edx1 & bit(26))) return false;
        switch (isa) {
        case Isa::sse2: return true;
        case Isa::sse3: return r.ecx1 & bit(0);
        case Isa::ssse3: return r.ecx1 & bit(9);
        case Isa::sse41: return r.ecx1 & bit(19);
        case Isa::sse42: return r.ecx1 & bit(20);
        default: break;
        }
        constexpr unsigned avx = save | bit(28);
        if ((r.ecx1 & avx) != avx || !r.xcr0_valid || (r.xcr0 & 6) != 6) return false;
        switch (isa) {
        case Isa::avx: return true;
        case Isa::avx2: return r.ebx7 & bit(5);
        case Isa::fma: return r.ecx1 & bit(12);
        case Isa::avx512f: return (r.ebx7 & bit(16)) && (r.xcr0 & 0xe6) == 0xe6;
        default: return false;
        }
    }
    const bool wide = caps.architecture == Architecture::aarch64;
    if (!wide && caps.architecture != Architecture::arm32) return false;
    const auto h = caps.hwcap_valid ? caps.hwcap : 0;
    const auto h2 = caps.hwcap2_valid ? caps.hwcap2 : 0;
    const bool fp = h & bit(wide ? 0 : 6);
    const bool neon = h & bit(wide ? 1 : 12);
    const auto valid_length = [](unsigned value) {
        return value >= 16 && value <= 256 && value % 16 == 0;
    };
    const bool sve = wide && fp && (h & bit(22)) && valid_length(caps.sve_bytes);
    const bool sme = wide && (h2 & bit(23)) && valid_length(caps.sme_bytes);
    switch (isa) {
    case Isa::fp: return fp;
    case Isa::neon: return neon;
    case Isa::neon_fp: return neon && fp;
    case Isa::fma: return neon && fp && (wide || (h & bit(16)));
    case Isa::fp16: return neon && fp && (h & bit(wide ? 10 : 23));
    case Isa::dotprod: return neon && (h & bit(wide ? 20 : 24));
    case Isa::fcma: return wide && neon && fp && (h & bit(14));
    case Isa::sve: return sve;
    case Isa::sve2: return sve && (h2 & bit(1));
    case Isa::sme: return sme;
    case Isa::sme_f32f32: return sme && fp && (h2 & bit(29));
    default: return false;
    }
}

bool eligible(const Capabilities& caps, Isa isa) noexcept {
    return isa == Isa::portable ||
           ((caps.architecture != Architecture::x86_64 || caps.single_cpu >= 0) &&
            supports(caps, isa));
}
} // namespace forge::platform::cpu
