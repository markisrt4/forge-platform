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
    }
    return 2;
}
