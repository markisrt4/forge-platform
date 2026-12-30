//! @file fcma.S
//! @brief Complex FP32 product. Count is a multiple of four float words.
.arch armv8.3-a
.text
.global ext_fcma
.type ext_fcma,%function
ext_fcma:
1:  ldr q0, [x1], #16
    ldr q1, [x2], #16
    movi v2.4s, #0
    fcmla v2.4s, v0.4s, v1.4s, #0
    fcmla v2.4s, v0.4s, v1.4s, #90
    str q2, [x3], #16
    subs w0, w0, #4
    b.ne 1b
    ret
.section .note.GNU-stack,"",%progbits
