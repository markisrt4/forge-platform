//! @file arm_main.cpp
//! @brief Baseline dispatcher. Python starts a new process for each gated operation.
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/auxv.h>

extern void fp32(), fma32(), fp64(), fma64(), integer(), fp16(), dotprod();

struct Operation {
    const char *name;
    void (*run)();
    unsigned long required;
};

#include "extended.h"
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
    // Linux UAPI asm/hwcap.h. Check the child ABI too, even on direct invocation.
#if defined(__aarch64__)
    const char *abi = "aarch64";
    constexpr unsigned neon = 1u << 1, fp = neon | 1u, fused = fp;
    constexpr unsigned half = fp | (1u << 10), dot = neon | (1u << 20);
#elif defined(__arm__)
    const char *abi = "arm";
    constexpr unsigned neon = 1u << 12, fp = neon | (1u << 6), fused = fp | (1u << 16);
    constexpr unsigned half = fp | (1u << 23), dot = neon | (1u << 24);
#else
#error Unsupported ARM target
#endif
    const Operation tests[] = {
        {"fp32", fp32, fp}, {"fma32", fma32, fused},
#if defined(__aarch64__)
        {"fp64", fp64, fp}, {"fma64", fma64, fused},
#endif
        {"integer", integer, neon}, {"fp16", fp16, half}, {"dotprod", dotprod, dot},
    };
    if (argc == 2) {
        for (const auto &test : tests) {
            if (strcmp(test.name, argv[1]) != 0) continue;
            printf("forge-arm-v1 %s %s ", abi, test.name);
            errno = 0;
            const unsigned long mask = getauxval(AT_HWCAP);
            if (errno != 0) {
                puts("no_mask");
            } else if ((mask & test.required) != test.required) {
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
