.text
.balign 16
.globl remat
remat:
	hint	#34
	stp	x29, x30, [sp, -64]!
	mov	x29, sp
	str	x19, [x29, 56]
	str	x20, [x29, 48]
	str	x21, [x29, 40]
	str	x22, [x29, 32]
	str	x23, [x29, 24]
	mov	x3, #8
	add	x22, x0, x3
	mov	x3, #8
	sub	x20, x0, x3
	mov	w21, w1
	mov	x1, #8
	sub	x1, x0, x1
	mov	x19, x0
	mov	x0, #8
	add	x0, x19, x0
	mov	x7, x1
	mov	x6, x0
	mov	x5, x19
	mov	x4, x1
	mov	x3, x0
	mov	w23, w2
	mov	x2, x19
	bl	sum8
	mov	w2, w23
	mov	w1, w21
	mov	x17, x0
	mov	x0, x19
	mov	x19, x17
	cmp	w1, #0
	bne	.L3
	mov	x22, x20
	mov	x20, x0
	mov	x0, #8
	add	x0, x20, x0
	mov	x1, #8
	mov	w21, w2
	sub	x2, x20, x1
	mov	x7, x20
	mov	x6, x0
	mov	x5, x2
	mov	x4, x20
	mov	x3, x0
	mov	x1, x20
	bl	sum8
	mov	w2, w21
	mov	x1, x0
	mov	x0, x20
	b	.L4
.L3:
	mov	x1, #8
	add	x1, x0, x1
	mov	x20, x0
	mov	x0, #8
	sub	x0, x20, x0
	mov	x7, x1
	mov	x6, x0
	mov	x5, x20
	mov	x4, x1
	mov	x3, x0
	mov	w21, w2
	mov	x2, x20
	bl	sum8
	mov	w2, w21
	mov	x1, x0
	mov	x0, x20
.L4:
	add	x20, x19, x1
	mov	w19, #0
.L6:
	mov	x1, #8
	mov	w23, w2
	sub	x2, x0, x1
	mov	x1, #8
	add	x1, x0, x1
	mov	x7, x22
	mov	x6, x0
	mov	x5, x2
	mov	x4, x1
	mov	x3, x0
	mov	x21, x0
	bl	sum8
	mov	w2, w23
	mov	x1, x0
	mov	x0, x21
	add	x21, x20, x1
	mov	w3, #1
	add	w19, w19, w3
	cmp	w19, w2
	bcs	.L8
	mov	x20, x21
	b	.L6
.L8:
	add	x0, x20, x1
	ldr	x19, [x29, 56]
	ldr	x20, [x29, 48]
	ldr	x21, [x29, 40]
	ldr	x22, [x29, 32]
	ldr	x23, [x29, 24]
	ldp	x29, x30, [sp], 64
	ret
.type remat, @function
.size remat, .-remat
/* end function remat */

.section .note.GNU-stack,"",@progbits
