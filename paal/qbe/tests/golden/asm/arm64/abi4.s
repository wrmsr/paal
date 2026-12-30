.text
.balign 16
alpha:
	hint	#34
	add	x2, x0, x2
.L1:
	strb	w1, [x0]
	mov	x3, x0
	add	x0, x0, #1
	add	w1, w1, #1
	cmp	x2, x3
	bne	.L1
	strb	wzr, [x2]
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
	stur	x0, [x19, #1]
	add	x0, x29, #28
	add	x0, x0, #9
	ldr	x0, [x0]
	stur	x0, [x19, #9]
	ldr	x19, [x29, 56]
	ldp	x29, x30, [sp], 64
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
