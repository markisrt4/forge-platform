//! @file sve2.S
//! @brief Predicated rounded saturating Q15 product, including the final partial vector.
.arch armv8-a+sve2
.text
.global ext_sve2
.type ext_sve2,%function
ext_sve2:
    mov w4, wzr
1:  whilelo p0.h, w4, w0
    ld1h {z0.h}, p0/z, [x1,x4,lsl #1]
    ld1h {z1.h}, p0/z, [x2,x4,lsl #1]
    sqrdmulh z2.h, z0.h, z1.h
    st1h {z2.h}, p0, [x3,x4,lsl #1]
    inch x4
    cmp w4, w0
    b.lo 1b
    ret
.section .note.GNU-stack,"",%progbits
