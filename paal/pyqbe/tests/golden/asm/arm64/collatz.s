.text
.balign 16
.globl test
test:
	hint	#34
	sub	sp, sp, #4000
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	w3, #0
	mov	w1, #1
.L2:
	cmp	w1, #1000
	bge	.L14
	mov	w2, w1
	mov	w0, #0
.L4:
	cmp	w1, #1
	beq	.L11
	cmp	w1, w2
	blt	.L9
	mov	w4, #1
	add	w0, w0, w4
	mov	w4, #1
	and	w4, w1, w4
	cmp	w4, #0
	bne	.L8
	mov	w4, #1
	lsr	w1, w1, w4
	b	.L4
.L8:
	mov	w4, #3
	mul	w1, w1, w4
	mov	w4, #1
	add	w1, w1, w4
	b	.L4
.L9:
	mov	w17, w1
	mov	w1, w2
	mov	w2, w17
	sxtw	x2, w2
	mov	x4, #4
	mul	x4, x2, x4
	add	x2, x29, #16
	add	x2, x2, x4
	ldr	w2, [x2]
	add	w0, w0, w2
	b	.L12
.L11:
	mov	w1, w2
.L12:
	sxtw	x2, w1
	mov	x4, #4
	mul	x4, x2, x4
	add	x2, x29, #16
	add	x2, x2, x4
	str	w0, [x2]
	mov	w2, w1
	mov	w1, #1
	add	w1, w2, w1
	cmp	w3, w0
	bgt	.L2
	mov	w3, w0
	b	.L2
.L14:
	adrp	x0, a
	add	x0, x0, #:lo12:a
	str	w3, [x0]
	ldp	x29, x30, [sp], 16
	add	sp, sp, #4000
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
