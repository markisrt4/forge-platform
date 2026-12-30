//! @file extended.h
//! @brief Baseline child gate for optional AArch64 translation units.
#pragma once
#include <forge_platform/cpu.hpp>
#include <stdint.h>
#include <string.h>

namespace cpu = forge::platform::cpu;
using Extended = void(int, const void *, const void *, void *);
#ifdef __aarch64__

extern "C" {
extern Extended ext_fcma, ext_sve, ext_sve2, ext_transition, ext_sme;
}
#pragma weak ext_fcma
#pragma weak ext_sve
#pragma weak ext_sve2
#pragma weak ext_transition
#pragma weak ext_sme

//! @brief Resolve only a matching workload and check this process and thread.
//! @param missing True when the assembler could not build the requested object.
static Extended *resolve(char op, const char *name, int &vl, bool &missing) {
    struct Entry {
        char op;
        const char *name;
        Extended *kernel;
        cpu::Isa isa;
    };
    using cpu::Isa;
    const Entry entries[] = {
        {'c', "fcma", ext_fcma, Isa::fcma},
        {'r', "sve", ext_sve, Isa::sve},
        {'f', "sve2", ext_sve2, Isa::sve2},
        {'g', "sme", ext_sme, Isa::sme_f32f32},
        {'t', "sme", ext_transition, Isa::sme},
    };
    for (const auto &entry : entries) {
        if (entry.op != op || strcmp(name, entry.name)) continue;
        missing = !entry.kernel;
        const auto caps = cpu::detect();
        if (missing || !cpu::eligible(caps, entry.isa)) return nullptr;
        if (entry.isa == Isa::sve || entry.isa == Isa::sve2) vl = caps.sve_bytes;
        if (entry.isa == Isa::sme || entry.isa == Isa::sme_f32f32) vl = caps.sme_bytes;
        return entry.kernel;
    }
    return nullptr;
}
#endif
