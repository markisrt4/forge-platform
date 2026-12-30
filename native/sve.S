//! @file sve.S
//! @brief Predicated FP32 a*b+a, including the final partial vector.
.arch armv8-a+sve
.text
.global ext_sve
.type ext_sve,%function
ext_sve:
    mov w4, wzr
1:  whilelo p0.s, w4, w0
    ld1w {z0.s}, p0/z, [x1,x4,lsl #2]
    ld1w {z1.s}, p0/z, [x2,x4,lsl #2]
    fmul z2.s, z0.s, z1.s
    fadd z2.s, z2.s, z0.s
    st1w {z2.s}, p0, [x3,x4,lsl #2]
    incw x4
    cmp w4, w0
    b.lo 1b
    ret
.section .note.GNU-stack,"",%progbits
