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
	str	x24, [x29, 16]
	mov	w20, w2
	mov	w23, w1
	mov	x19, x0
	mov	x0, #8
	add	x24, x19, x0
	mov	x0, #8
	sub	x22, x19, x0
	mov	x0, #8
	sub	x1, x19, x0
	mov	x0, #8
	add	x0, x19, x0
	mov	x7, x1
	mov	x6, x0
	mov	x5, x19
	mov	x4, x1
	mov	x3, x0
	mov	x2, x19
	bl	sum8
	mov	x21, x0
	cmp	w23, #0
	bne	.L3
	mov	x24, x22
	mov	x0, #8
	add	x0, x19, x0
	mov	x1, #8
	sub	x2, x19, x1
	mov	x7, x19
	mov	x6, x0
	mov	x5, x2
	mov	x4, x19
	mov	x3, x0
	mov	x1, x19
	bl	sum8
	b	.L4
.L3:
	mov	x0, #8
	add	x1, x19, x0
	mov	x0, #8
	sub	x0, x19, x0
	mov	x7, x1
	mov	x6, x0
	mov	x5, x19
	mov	x4, x1
	mov	x3, x0
	mov	x2, x19
	bl	sum8
.L4:
	add	x22, x21, x0
	mov	w21, #0
.L6:
	mov	x0, #8
	sub	x2, x19, x0
	mov	x0, #8
	add	x1, x19, x0
	mov	x7, x24
	mov	x6, x19
	mov	x5, x2
	mov	x4, x1
	mov	x3, x19
	mov	x0, x19
	bl	sum8
	add	x23, x22, x0
	mov	w1, #1
	add	w21, w21, w1
	cmp	w21, w20
	bcs	.L8
	mov	x22, x23
	b	.L6
.L8:
	add	x0, x22, x0
	ldr	x19, [x29, 56]
	ldr	x20, [x29, 48]
	ldr	x21, [x29, 40]
	ldr	x22, [x29, 32]
	ldr	x23, [x29, 24]
	ldr	x24, [x29, 16]
	ldp	x29, x30, [sp], 64
	ret
.type remat, @function
.size remat, .-remat
/* end function remat */

.section .note.GNU-stack,"",@progbits
