//! @file extended.h
//! @brief Baseline child gate for optional AArch64 translation units.
#pragma once
#include <string.h>
#include <stdint.h>
using Extended = void(int, const void *, const void *, void *);
#ifdef __aarch64__
#include <sys/auxv.h>
#include <sys/prctl.h>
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
        unsigned long hwcap, hwcap2;
        int get_vl;
    };
    // Linux asm/hwcap.h and prctl.h. Do not use SET_VL in diagnostics.
    constexpr unsigned long fp = 1, neon = 2, fcma = 1u << 14, sve = 1u << 22;
    constexpr unsigned long sve2 = 2, sme = 1u << 23, f32f32 = 1u << 29;
    constexpr int sve_get_vl = 51, sme_get_vl = 64;
    const Entry entries[] = {
        {'c', "fcma", ext_fcma, fp | neon | fcma, 0, 0},
        {'r', "sve", ext_sve, fp | sve, 0, sve_get_vl},
        {'f', "sve2", ext_sve2, fp | sve, sve2, sve_get_vl},
        {'g', "sme", ext_sme, fp, sme | f32f32, sme_get_vl},
        {'t', "sme", ext_transition, 0, sme, sme_get_vl},
    };
    for (const auto &entry : entries) {
        if (entry.op != op || strcmp(name, entry.name)) continue;
        missing = !entry.kernel;
        if (missing || (getauxval(AT_HWCAP) & entry.hwcap) != entry.hwcap ||
            (getauxval(AT_HWCAP2) & entry.hwcap2) != entry.hwcap2) return nullptr;
        if (entry.get_vl) {
            int raw = prctl(entry.get_vl, 0UL, 0UL, 0UL, 0UL);
            vl = raw & 65535;
            if (raw < 0 || !vl || vl > 256 || vl%16) return nullptr;
        }
        return entry.kernel;
    }
    return nullptr;
}
#endif
