//! @file arm_instruction.cpp
//! @brief Compiled once per operation, without LTO or global ISA initializers.
#include <stdio.h>

#if defined(STUB) || (!defined(__aarch64__) && (defined(TEST_fp64) || defined(TEST_fma64)))
void TEST() { printf("uncompiled"); }
#else
#include <arm_neon.h>

// Both inputs and outputs must occupy vector registers across the opaque
// barrier. This prevents constant folding and scalarization of equal lanes.
template <class V> static inline V opaque(V value) {
    __asm__ volatile("" : "+w"(value));
    return value;
}

void TEST() {
#if defined(TEST_fp64) || defined(TEST_fma64)
#ifdef TEST_fma64
    auto result = vfmaq_f64(opaque(vdupq_n_f64(-1.0)), opaque(vdupq_n_f64(1.0 + 0x1p-27)),
                            opaque(vdupq_n_f64(1.0 - 0x1p-27)));
#else
    auto result = vaddq_f64(opaque(vdupq_n_f64(1.5)), opaque(vdupq_n_f64(2.25)));
#endif
    uint64_t lanes[2];
    vst1q_u64(lanes, vreinterpretq_u64_f64(opaque(result)));
    for (auto lane : lanes) printf("%016llx", (unsigned long long)lane);
#elif defined(TEST_fp16)
    auto result = vaddq_f16(opaque(vdupq_n_f16(1.5)), opaque(vdupq_n_f16(2.25)));
    uint16_t lanes[8];
    vst1q_u16(lanes, vreinterpretq_u16_f16(opaque(result)));
    for (auto lane : lanes) printf("%04x", (unsigned)lane);
#else
#if defined(TEST_integer)
    auto words = vaddq_u32(opaque(vdupq_n_u32(17)), opaque(vdupq_n_u32(25)));
#elif defined(TEST_dotprod)
    auto dot = vdotq_s32(opaque(vdupq_n_s32(1)), opaque(vdupq_n_s8(2)), opaque(vdupq_n_s8(-3)));
    auto words = vreinterpretq_u32_s32(dot);
#else
#ifdef TEST_fma32
    auto result = vfmaq_f32(opaque(vdupq_n_f32(-1.0f)), opaque(vdupq_n_f32(1.0f + 0x1p-13f)),
                            opaque(vdupq_n_f32(1.0f - 0x1p-13f)));
#else
    auto result = vaddq_f32(opaque(vdupq_n_f32(1.5f)), opaque(vdupq_n_f32(2.25f)));
#endif
    auto words = vreinterpretq_u32_f32(result);
#endif
    uint32_t lanes[4];
    vst1q_u32(lanes, opaque(words));
    for (auto lane : lanes) printf("%08x", (unsigned)lane);
#endif
}
#endif
