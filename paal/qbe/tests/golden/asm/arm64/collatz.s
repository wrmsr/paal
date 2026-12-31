.text
.balign 16
.globl test
test:
	hint	#34
	sub	sp, sp, #4000
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	movz	w3, #0
	mov	w1, #1
.L1:
	cmp	w1, #1000
	bge	.L12
	mov	w2, w1
	movz	w0, #0
.L3:
	cmp	w1, #1
	beq	.L9
	cmp	w1, w2
	blt	.L8
	add	w0, w0, #1
	tbnz	w1, #0, .L7
	lsr	w1, w1, #1
	b	.L3
.L7:
	lsl	w4, w1, #1
	add	w1, w4, w1
	add	w1, w1, #1
	b	.L3
.L8:
	mov	w17, w1
	mov	w1, w2
	mov	w2, w17
	sxtw	x2, w2
	lsl	x4, x2, #2
	add	x2, x29, #16
	add	x2, x2, x4
	ldr	w2, [x2]
	add	w0, w0, w2
	b	.L10
.L9:
	mov	w1, w2
.L10:
	sxtw	x2, w1
	lsl	x4, x2, #2
	add	x2, x29, #16
	add	x2, x2, x4
	str	w0, [x2]
	mov	w2, w1
	add	w1, w1, #1
	cmp	w3, w0
	bgt	.L1
	mov	w3, w0
	b	.L1
.L12:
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
