#include <immintrin.h>
int accelerated(const int* input) {
    auto p = reinterpret_cast<const __m256i*>(input);
    auto sum = _mm256_add_epi32(_mm256_loadu_si256(p), _mm256_loadu_si256(p + 1));
    return _mm256_extract_epi32(sum, 0);
}
