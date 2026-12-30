#include <arm_neon.h>
int accelerated(const int* input) {
    return vgetq_lane_s32(vaddq_s32(vld1q_s32(input), vld1q_s32(input + 8)), 0);
}
