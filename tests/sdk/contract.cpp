//! @file contract.cpp
//! @brief Synthetic contracts. No optional instruction is executed.
#include <forge_platform/cpu.hpp>
using namespace forge::platform::cpu;
#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (false)

int main() {
    Capabilities c;
    CHECK(eligible(c, Isa::portable) && !eligible(c, Isa::avx));
    c.architecture = Architecture::arm32;
    c.hwcap = 3;
    c.hwcap_valid = true;
    CHECK(!eligible(c, Isa::neon));
    c.hwcap = (1u << 12) | (1u << 6);
    CHECK(eligible(c, Isa::neon_fp) && !eligible(c, Isa::fma));
    c.architecture = Architecture::aarch64;
    c.hwcap = 3 | (1u << 22);
    c.hwcap2 = 2 | (1u << 23);
    CHECK(eligible(c, Isa::asimd) && !eligible(c, Isa::sve));
    c.sve_bytes = 48;
    CHECK(eligible(c, Isa::sve) && !eligible(c, Isa::sve2));
    c.hwcap2_valid = true;
    CHECK(eligible(c, Isa::sve2) && !eligible(c, Isa::sme));
    c.sme_bytes = 64;
    CHECK(eligible(c, Isa::sme) && !eligible(c, Isa::sme_f32f32));
    c.hwcap2 |= 1u << 29;
    CHECK(eligible(c, Isa::sme_f32f32));
    c.architecture = Architecture::x86_64;
    c.x86.valid = true;
    c.x86.edx1 = 3u << 25;
    c.x86.ecx1 = 7u << 26;
    c.x86.ebx7 = (1u << 5) | (1u << 16);
    CHECK(!supports(c, Isa::avx2));
    c.x86.xcr0_valid = true;
    c.x86.xcr0 = 6;
    CHECK(supports(c, Isa::avx2) && !eligible(c, Isa::avx2));
    c.single_cpu = 0;
    CHECK(eligible(c, Isa::avx2) && !eligible(c, Isa::avx512f));
    CHECK(!eligible(c, Isa::fma));
    c.x86.xcr0 = 0xe6;
    CHECK(eligible(c, Isa::avx512f));
    c.x86.ecx1 &= ~(1u << 27);
    CHECK(!eligible(c, Isa::avx));
    return 0;
}
