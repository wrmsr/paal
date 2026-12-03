// same for arm64: x0-x17 and v0-v7, v16-v31 are caller-saved, and of
// v8-v15 only the low 64 bits must be preserved, so trash their top halves
.data
.globl breaker
breaker: .long 1
.balign 8
.globl polls
polls: .quad 0
.text
.globl safepoint
safepoint:
	adrp x9, polls
	add x9, x9, :lo12:polls
	ldr x10, [x9]
	add x10, x10, #1
	str x10, [x9]
	mov x0, #-1
	mov x1, x0
	mov x2, x0
	mov x3, x0
	mov x4, x0
	mov x5, x0
	mov x6, x0
	mov x7, x0
	mov x8, x0
	mov x9, x0
	mov x10, x0
	mov x11, x0
	mov x12, x0
	mov x13, x0
	mov x14, x0
	mov x15, x0
	mov x16, x0
	mov x17, x0
	movi v0.16b, #0xff
	mov v1.16b, v0.16b
	mov v2.16b, v0.16b
	mov v3.16b, v0.16b
	mov v4.16b, v0.16b
	mov v5.16b, v0.16b
	mov v6.16b, v0.16b
	mov v7.16b, v0.16b
	mov v16.16b, v0.16b
	mov v17.16b, v0.16b
	mov v18.16b, v0.16b
	mov v19.16b, v0.16b
	mov v20.16b, v0.16b
	mov v21.16b, v0.16b
	mov v22.16b, v0.16b
	mov v23.16b, v0.16b
	mov v24.16b, v0.16b
	mov v25.16b, v0.16b
	mov v26.16b, v0.16b
	mov v27.16b, v0.16b
	mov v28.16b, v0.16b
	mov v29.16b, v0.16b
	mov v30.16b, v0.16b
	mov v31.16b, v0.16b
	mov v8.d[1], x0
	mov v9.d[1], x0
	mov v10.d[1], x0
	mov v11.d[1], x0
	mov v12.d[1], x0
	mov v13.d[1], x0
	mov v14.d[1], x0
	mov v15.d[1], x0
	ret
