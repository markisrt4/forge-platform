//! @file arm_main.cpp
//! @brief Baseline dispatcher. Python starts a new process for each gated operation.
#include "extended.h"
#include <stdio.h>
#include <string.h>

extern void fp32(), fma32(), fp64(), fma64(), integer(), fp16(), dotprod();

struct Operation {
    const char *name;
    void (*run)();
    cpu::Isa required;
};

#ifdef __aarch64__
//! @brief Exercise the same isolated entry points as the timed implementations.
static int extended(const char *name) {
    char op = !strcmp(name,"fcma") ? 'c' : !strcmp(name,"sve") ? 'r' :
              !strcmp(name,"sve2") ? 'f' : !strcmp(name,"sme") ? 'g' : 0;
    if (!op) return 2;
    int vl = 0;
    bool missing = false;
    Extended *fn = resolve(op, name, vl, missing);
    printf("forge-arm-v1 aarch64 %s ",name);
    if (!fn) {
        puts(missing ? "uncompiled" : "rejected");
        return 0;
    }
    if (op == 'f') {
        int16_t a[8], out[8] = {};
        for (auto &v : a) v = 16384;
        fn(8,a,a,out);
        for (auto value : out) printf("%04x",unsigned(uint16_t(value)));
    } else {
        float a[4] = {1,2,3,4}, b[4] = {2,1,4,3}, out[4] = {};
        fn(op == 'g' ? 2 : 4,a,b,out);
        for (auto value : out) {
            uint32_t bits;
            memcpy(&bits,&value,4);
            printf("%08x",bits);
        }
    }
    if (vl) printf(" vl=%d",vl);
    putchar('\n');
    return 0;
}
#endif

int main(int argc, char **argv) {
    using cpu::Isa;
#if defined(__aarch64__)
    const char *abi = "aarch64";
#else
    const char *abi = "arm";
#endif
    const Operation tests[] = {
        {"fp32", fp32, Isa::neon_fp}, {"fma32", fma32, Isa::fma},
#if defined(__aarch64__)
        {"fp64", fp64, Isa::neon_fp}, {"fma64", fma64, Isa::fma},
#endif
        {"integer", integer, Isa::neon}, {"fp16", fp16, Isa::fp16}, {"dotprod", dotprod, Isa::dotprod},
    };
    if (argc == 2) {
        for (const auto &test : tests) {
            if (strcmp(test.name, argv[1]) != 0) continue;
            printf("forge-arm-v1 %s %s ", abi, test.name);
            const auto caps = cpu::detect();
            if (!caps.hwcap_valid) {
                puts("no_mask");
            } else if (!cpu::eligible(caps, test.required)) {
                puts("rejected");
            } else {
                test.run();
                putchar('\n');
            }
            return 0;
        }
#ifdef __aarch64__
        return extended(argv[1]);
#endif
    }
    return 2;
}
