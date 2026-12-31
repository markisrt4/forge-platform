#include <forge_platform/identity.hpp>
#include <forge_platform/cpu.hpp>
namespace cpu = forge::platform::cpu;
static_assert(cpu::schema_version == 1);
static int baseline(const int* x) { return x[0] + x[8]; }
#if defined(FORGE_PLATFORM_BUILT_AVX2) || defined(FORGE_PLATFORM_BUILT_NEON)
extern int accelerated(const int*);
#endif
int main() {
    auto id = cpu::deployment_identity(cpu::discover_identity());
    if ((id.state == cpu::IdentityState::complete) != !id.fingerprint.empty()) return 2;
    int values[16] = {1};
    auto fn = baseline;
#ifdef FORGE_PLATFORM_BUILT_AVX2
    fn = cpu::select(cpu::Isa::avx2, accelerated, baseline);
#elif defined(FORGE_PLATFORM_BUILT_NEON)
    fn = cpu::select(cpu::Isa::neon, accelerated, baseline);
#endif
    return cpu::eligible(cpu::detect(), cpu::Isa::portable) && fn(values) == 1 ? 0 : 1;
}
