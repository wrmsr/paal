.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x2, x0
	mov	x0, #42
.L2:
	mov	x1, x0
	mov	x0, #1
	sub	x0, x2, x0
	cmp	w1, #0
	bne	.L5
	mov	x3, #1
	sub	x2, x2, x3
	cmp	w2, #0
	beq	.L7
	mov	x2, x0
	b	.L2
.L5:
	mov	x3, #1
	sub	x2, x2, x3
	cmp	w2, #0
	beq	.L7
	mov	x2, x0
	b	.L2
.L7:
	mov	x0, x1
	ldp	x29, x30, [sp], 16
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
