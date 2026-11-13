.text
.balign 16
alpha:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x3, x0
	add	x4, x3, x2
	mov	x0, x3
.L2:
	strb	w1, [x0]
	mov	x5, x0
	mov	x0, #1
	add	x0, x5, x0
	mov	w6, #1
	add	w1, w1, w6
	cmp	x4, x5
	bne	.L2
	add	x1, x3, x2
	mov	w0, #0
	strb	w0, [x1]
	ldp	x29, x30, [sp], 16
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
	mov	w1, #65
	add	x0, x29, #28
	bl	alpha
	mov	x8, x19
	mov	x1, #0
	add	x0, x29, #28
	add	x0, x0, x1
	ldrb	w0, [x0]
	mov	x1, #0
	add	x1, x8, x1
	strb	w0, [x1]
	mov	x1, #1
	add	x0, x29, #28
	add	x0, x0, x1
	ldr	x0, [x0]
	mov	x1, #1
	add	x1, x8, x1
	str	x0, [x1]
	mov	x1, #9
	add	x0, x29, #28
	add	x0, x0, x1
	ldr	x0, [x0]
	mov	x1, #9
	add	x1, x8, x1
	str	x0, [x1]
	ldr	x19, [x29, 56]
	ldp	x29, x30, [sp], 64
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
