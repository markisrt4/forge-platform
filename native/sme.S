//! @file sme.S
//! @brief Private ZA in fresh non-streaming helpers. Preserve AAPCS64 D8-D15.
.arch armv9-a+sme
.text
.macro enter
    stp d8,d9,[sp,#-64]!
    stp d10,d11,[sp,#16]
    stp d12,d13,[sp,#32]
    stp d14,d15,[sp,#48]
    smstart
.endm
.macro leave
    smstop
    ldp d14,d15,[sp,#48]
    ldp d12,d13,[sp,#32]
    ldp d10,d11,[sp,#16]
    ldp d8,d9,[sp],#64
    ret
.endm
.global ext_transition
.type ext_transition,%function
ext_transition:
    enter
    leave

// C = A^T B. Independent predicates handle short rows and columns.
.global ext_sme
.type ext_sme,%function
ext_sme:
    mov w0,w0
    enter
    cntw x4
    mov x5,#0
.Lrow:
    whilelo p0.s,x5,x0
    mov x6,#0
.Lcol:
    whilelo p1.s,x6,x0
    zero {za}
    add x9,x1,x5,lsl #2
    add x10,x2,x6,lsl #2
    mov x11,x0
.Ldot:
    ld1w {z0.s},p0/z,[x9]
    ld1w {z1.s},p1/z,[x10]
    fmopa za0.s,p0/m,p1/m,z0.s,z1.s
    add x9,x9,x0,lsl #2
    add x10,x10,x0,lsl #2
    subs x11,x11,#1
    b.ne .Ldot
    mov x12,#0
.Lstore:
    add x8,x5,x12
    madd x9,x8,x0,x6
    add x9,x3,x9,lsl #2
    st1w {za0h.s[w12,0]},p1,[x9]
    add x12,x12,#1
    add x8,x8,#1
    cmp x8,x0
    b.hs .Lnext
    cmp x12,x4
    b.lo .Lstore
.Lnext:
    add x6,x6,x4
    cmp x6,x0
    b.lo .Lcol
    add x5,x5,x4
    cmp x5,x0
    b.lo .Lrow
    leave
.section .note.GNU-stack,"",%progbits
