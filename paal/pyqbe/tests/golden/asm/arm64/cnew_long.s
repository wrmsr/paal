.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	str	x19, [x29, 24]
	ldr	x3, [x0]
	mov	x4, #3
	and	x3, x3, x4
	cmp	x3, #1
	cset	w4, ne
	cmp	w4, #0
	cset	x15, ne
	cmp	x3, #3
	cset	w16, ne
	ldr	x1, [x1]
	add	x3, x15, x1
	str	x3, [x0]
	mov	w3, #7
	add	w3, w16, w3
	str	w3, [x0]
	mov	x14, x1
	mov	x19, x1
	mov	x13, x1
	mov	x12, x1
	mov	x11, x1
	mov	x10, x1
	mov	x9, x1
	mov	x8, x1
	mov	x7, x1
	mov	x6, x1
	mov	x5, x1
	mov	x4, x1
	mov	x0, #0
.L2:
	cmp	x0, x2
	bge	.L5
	mov	x3, #1
	add	x0, x0, x3
	mov	x3, x1
	add	x1, x1, x14
	add	x3, x3, x4
	add	x4, x4, x5
	add	x5, x5, x6
	add	x6, x6, x7
	add	x7, x7, x8
	add	x8, x8, x9
	add	x9, x9, x10
	add	x10, x10, x11
	add	x11, x11, x12
	add	x12, x12, x13
	add	x13, x13, x19
	add	x14, x19, x14
	mov	x19, x13
	mov	x13, x12
	mov	x12, x11
	mov	x11, x10
	mov	x10, x9
	mov	x9, x8
	mov	x8, x7
	mov	x7, x6
	mov	x6, x5
	mov	x5, x4
	mov	x4, x3
	b	.L2
.L5:
	mul	x0, x15, x1
	add	x0, x4, x0
	add	x0, x5, x0
	add	x0, x6, x0
	add	x0, x7, x0
	add	x0, x8, x0
	add	x0, x9, x0
	add	x0, x10, x0
	add	x0, x11, x0
	add	x0, x12, x0
	add	x0, x13, x0
	add	x0, x19, x0
	add	x0, x14, x0
	add	x0, x1, x0
	mov	w1, #1
	add	w1, w16, w1
	mov	w1, w1
	add	x0, x0, x1
	ldr	x19, [x29, 24]
	ldp	x29, x30, [sp], 32
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
