.text
.balign 16
.globl remat
remat:
	hint	#34
	stp	x29, x30, [sp, -64]!
	mov	x29, sp
	stp	x20, x19, [x29, #48]
	stp	x22, x21, [x29, #32]
	stp	x24, x23, [x29, #16]
	mov	w20, w2
	mov	w24, w1
	mov	x19, x0
	add	x23, x19, #8
	sub	x22, x19, #8
	sub	x1, x19, #8
	add	x0, x19, #8
	mov	x7, x1
	mov	x6, x0
	mov	x5, x19
	mov	x4, x1
	mov	x3, x0
	mov	x2, x19
	bl	sum8
	mov	x21, x0
	cbnz	w24, .L2
	mov	x23, x22
	add	x0, x19, #8
	sub	x2, x19, #8
	mov	x7, x19
	mov	x6, x0
	mov	x5, x2
	mov	x4, x19
	mov	x3, x0
	mov	x1, x19
	bl	sum8
	b	.L3
.L2:
	add	x1, x19, #8
	sub	x0, x19, #8
	mov	x7, x1
	mov	x6, x0
	mov	x5, x19
	mov	x4, x1
	mov	x3, x0
	mov	x2, x19
	bl	sum8
.L3:
	add	x22, x21, x0
	movz	w21, #0
.L4:
	sub	x2, x19, #8
	add	x1, x19, #8
	mov	x7, x23
	mov	x6, x19
	mov	x5, x2
	mov	x4, x1
	mov	x3, x19
	mov	x0, x19
	bl	sum8
	add	x22, x22, x0
	add	w21, w21, #1
	cmp	w21, w20
	bcc	.L4
	mov	x19, x22
	mov	x0, x19
	ldp	x20, x19, [x29, #48]
	ldp	x22, x21, [x29, #32]
	ldp	x24, x23, [x29, #16]
	ldp	x29, x30, [sp], 64
	ret
.type remat, @function
.size remat, .-remat
/* end function remat */

.section .note.GNU-stack,"",@progbits
