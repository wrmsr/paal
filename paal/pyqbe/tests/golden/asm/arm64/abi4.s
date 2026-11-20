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
	stp	x29, x30, [sp, -64]!
	mov	x29, sp
	str	x19, [x29, 56]
	mov	x19, x8
	mov	x2, #16
	movz	w1, #65
	add	x0, x29, #28
	bl	alpha
	ldrb	w0, [x29, 28]
	strb	w0, [x19]
	add	x0, x29, #28
	add	x0, x0, #1
	ldr	x0, [x0]
	add	x1, x19, #1
	str	x0, [x1]
	add	x0, x29, #28
	add	x0, x0, #9
	ldr	x0, [x0]
	add	x1, x19, #9
	str	x0, [x1]
	ldr	x19, [x29, 56]
	ldp	x29, x30, [sp], 64
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
