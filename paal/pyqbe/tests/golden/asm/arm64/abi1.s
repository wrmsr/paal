.text
.balign 16
alpha:
	hint	#34
	mov	x3, x2
	add	x4, x0, x3
	mov	x2, x0
.L1:
	strb	w1, [x0]
	mov	x5, x0
	add	x0, x0, #1
	add	w1, w1, #1
	cmp	x4, x5
	bne	.L1
	add	x0, x2, x3
	strb	wzr, [x0]
	ret
.type alpha, @function
.size alpha, .-alpha
/* end function alpha */

.text
.balign 16
.globl test
test:
	hint	#34
	stp	x29, x30, [sp, -96]!
	mov	x29, sp
	mov	x2, #16
	movz	w1, #65
	add	x0, x29, #56
	bl	alpha
	mov	x2, #16
	movz	w1, #97
	add	x0, x29, #76
	bl	alpha
	ldrb	w0, [x29, 76]
	strb	w0, [x29, 36]
	add	x0, x29, #76
	add	x0, x0, #1
	ldr	x0, [x0]
	add	x1, x29, #36
	add	x1, x1, #1
	str	x0, [x1]
	add	x0, x29, #76
	add	x0, x0, #9
	ldr	x0, [x0]
	add	x1, x29, #36
	add	x1, x1, #9
	str	x0, [x1]
	ldrb	w0, [x29, 56]
	strb	w0, [x29, 16]
	add	x0, x29, #56
	add	x0, x0, #1
	ldr	x0, [x0]
	add	x1, x29, #16
	add	x1, x1, #1
	str	x0, [x1]
	add	x0, x29, #56
	add	x0, x0, #9
	ldr	x0, [x0]
	add	x1, x29, #16
	add	x1, x1, #9
	str	x0, [x1]
	sub	sp, sp, #32
	add	x1, sp, #16
	add	x0, x29, #36
	str	x0, [x1]
	add	x1, sp, #8
	movz	w0, #9
	str	w0, [x1]
	add	x1, sp, #0
	mov	w0, #8
	str	w0, [x1]
	mov	w7, #7
	mov	w6, #6
	movz	w5, #5
	mov	w4, #4
	mov	w3, #3
	mov	w2, #2
	mov	w1, #1
	add	x0, x29, #16
	bl	fcb
	add	sp, sp, #32
	ldp	x29, x30, [sp], 96
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
