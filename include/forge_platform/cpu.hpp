/** @file cpu.hpp
 * @brief Dependency-free CPU evidence and thread-local dispatch for C++17.
 */
#pragma once
#include <stdint.h>

namespace forge::platform::cpu {

/// Version of the evidence and acceleration profile contracts.
inline constexpr unsigned schema_version = 1;
enum class Architecture { unknown, arm32, aarch64, x86_64 };
enum class Isa {
    portable, fp, neon, asimd = neon, neon_fp, fma, fp16, dotprod, fcma,
    sve, sve2, sme, sme_f32f32, sse, sse2, sse3, ssse3, sse41, sse42,
    avx, avx2, avx512f
};

/// Raw CPUID leaf/subleaf fields. XCR0 is valid only after guarded XGETBV.
struct Registers {
    unsigned ecx1{}, edx1{}, ebx7{}, ecx7{}, edx7{}, eax71{};
    uint64_t xcr0{};
    bool valid{}, xcr0_valid{};
};

/// Snapshot for one call. Do not cache across thread, affinity or length changes.
struct Capabilities {
    Architecture architecture{Architecture::unknown};
    unsigned long hwcap{}, hwcap2{};
    bool hwcap_valid{}, hwcap2_valid{};
    unsigned sve_bytes{}, sme_bytes{}; ///< Zero means unavailable.
    Registers x86{};
    int single_cpu{-1}; ///< Stable singleton affinity across x86 sampling, otherwise -1.
};

/// @return Current calling-thread evidence, without changing affinity or vector lengths.
[[nodiscard]] Capabilities detect() noexcept;

/// @brief Evaluate instruction prerequisites in a snapshot, including OS state.
/// @warning x86 evidence is local. This does not authorize cross-CPU dispatch.
[[nodiscard]] bool supports(const Capabilities& caps, Isa isa) noexcept;

/// @brief Require local support and safe execution scope. Unknown evidence fails closed.
[[nodiscard]] bool eligible(const Capabilities& caps, Isa isa) noexcept;

/// @brief Recheck on the calling thread immediately before guarded dispatch.
[[nodiscard]] inline bool eligible(Isa isa) noexcept {
    return isa == Isa::portable || eligible(detect(), isa);
}

/// @brief Select a separately compiled implementation or the mandatory baseline.
/// @param isa Required instruction set for the optional implementation.
/// @param baseline Non-null fallback compiled for the deployment baseline.
/// @param optional May be null when the target compiler lacks the variant.
template<class Function>
[[nodiscard]] Function* select(Isa isa, Function* optional, Function* baseline) noexcept {
    return optional && eligible(isa) ? optional : baseline;
}
} // namespace forge::platform::cpu
