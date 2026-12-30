//! @file benchmark_kernel.cpp
//! @brief FP32 benchmark fixtures. The driver guarantees multiples of 8 floats.
#if defined(SIMD) || defined(FUSED)
#if defined(__x86_64__)
#include <immintrin.h>
#else
#include <arm_neon.h>
#endif
#endif

//! @brief One complete pass. Separate objects and disabled LTO preserve repeated calls.
void KERNEL(char op, int n, const float *__restrict a, const float *__restrict b,
            float *__restrict out) {
#if defined(SIMD) || defined(FUSED)
#if defined(__x86_64__)
    for (int i = 0; i < n; i += 8) {
        const __m256 x = _mm256_loadu_ps(a + i);
        const __m256 y = _mm256_loadu_ps(b + i);
#ifdef FUSED
        (void)op;
        _mm256_storeu_ps(out + i, _mm256_fmadd_ps(x, y, x));
#else
        if (op == 'c') {
            const __m256 swapped = _mm256_permutevar8x32_ps(y, _mm256_setr_epi32(1,0,3,2,5,4,7,6));
            const __m256 re = _mm256_mul_ps(_mm256_moveldup_ps(x), y);
            const __m256 im = _mm256_mul_ps(_mm256_movehdup_ps(x), swapped);
            _mm256_storeu_ps(out + i, _mm256_addsub_ps(re, im));
        } else {
            _mm256_storeu_ps(out + i, _mm256_add_ps(_mm256_mul_ps(x, y), x));
        }
#endif
    }
#else
#ifdef FUSED
    (void)op;
    for (int i = 0; i < n; i += 4) {
        const auto x = vld1q_f32(a + i);
        vst1q_f32(out + i, vfmaq_f32(x, x, vld1q_f32(b + i)));
    }
#else
    if (op == 'c') {
        for (int i = 0; i < n; i += 8) {
            const auto x = vld2q_f32(a + i);
            const auto y = vld2q_f32(b + i);
            float32x4x2_t z;
            z.val[0] = vsubq_f32(vmulq_f32(x.val[0], y.val[0]), vmulq_f32(x.val[1], y.val[1]));
            z.val[1] = vaddq_f32(vmulq_f32(x.val[0], y.val[1]), vmulq_f32(x.val[1], y.val[0]));
            vst2q_f32(out + i, z);
        }
    } else {
        for (int i = 0; i < n; i += 4) {
            const auto x = vld1q_f32(a + i);
            vst1q_f32(out + i, vaddq_f32(vmulq_f32(x, vld1q_f32(b + i)), x));
        }
    }
#endif
#endif
#else
    if (op == 'c') {
        for (int i = 0; i < n; i += 2) {
            out[i] = a[i]*b[i] - a[i+1]*b[i+1];
            out[i+1] = a[i]*b[i+1] + a[i+1]*b[i];
        }
    } else if (op == 'm') {
#ifdef SCALAR
        volatile float *dest = out; // Disallow substitution of an optimized libc copy.
#else
        float *dest = out;
#endif
        for (int i = 0; i < n; ++i) dest[i] = a[i];
    } else {
        for (int i = 0; i < n; ++i) out[i] = a[i]*b[i] + a[i];
    }
#endif
}

#if !defined(SIMD) && !defined(FUSED)
#include <stdint.h>
//! @brief Signed Q15 with rounding toward positive infinity at ties.
void FIXED(int n, const int16_t *__restrict a, const int16_t *__restrict b,
            int16_t *__restrict out) {
    for (int i=0; i<n; ++i) {
        int value = (a[i]*b[i]+16384)>>15;
        out[i] = value > 32767 ? 32767 : value;
    }
}

//! @brief Dense row-major C = transpose(A) * B.
void MATRIX(int n, const float *__restrict a, const float *__restrict b,
            float *__restrict out) {
    for (int i=0; i<n; ++i) {
        for (int j=0; j<n; ++j) out[i*n+j] = 0;
        for (int k=0; k<n; ++k)
            for (int j=0; j<n; ++j)
                out[i*n+j] += a[k*n+i]*b[k*n+j];
    }
}
#ifdef SCALAR
void empty_call(int, const void *, const void *, void *) {}
#endif
#endif
