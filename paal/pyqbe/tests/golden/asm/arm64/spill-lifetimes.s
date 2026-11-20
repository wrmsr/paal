.text
.balign 16
.globl spill_lifetimes
spill_lifetimes:
	hint	#34
	stp	x29, x30, [sp, -176]!
	mov	x29, sp
	stp	x20, x19, [x29, #160]
	stp	x22, x21, [x29, #144]
	stp	x24, x23, [x29, #128]
	stp	x26, x25, [x29, #112]
	stp	x28, x27, [x29, #96]
	str	w1, [x29, 68]
	mov	x19, x0
	movz	x23, #0
	movz	w21, #0
.L1:
	mov	x22, x23
	movz	w1, #0
	mov	x0, x19
	bl	makel
	str	x0, [x29, 72]
	movz	w0, #0
	bl	makew
	str	w0, [x29, 64]
	mov	w1, #1
	mov	x0, x19
	bl	makel
	str	x0, [x29, 56]
	mov	w0, #1
	bl	makew
	str	w0, [x29, 44]
	mov	w1, #2
	mov	x0, x19
	bl	makel
	str	x0, [x29, 48]
	mov	w0, #2
	bl	makew
	str	w0, [x29, 40]
	mov	w1, #3
	mov	x0, x19
	bl	makel
	str	x0, [x29, 32]
	mov	w0, #3
	bl	makew
	str	w0, [x29, 20]
	mov	w1, #4
	mov	x0, x19
	bl	makel
	str	x0, [x29, 24]
	mov	w0, #4
	bl	makew
	str	w0, [x29, 16]
	movz	w1, #5
	mov	x0, x19
	bl	makel
	mov	x20, x0
	movz	w0, #5
	bl	makew
	mov	w23, w0
	mov	w1, #6
	mov	x0, x19
	bl	makel
	mov	x24, x0
	mov	w0, #6
	bl	makew
	mov	w25, w0
	mov	w1, #7
	mov	x0, x19
	bl	makel
	mov	x26, x0
	mov	w0, #7
	bl	makew
	mov	w10, w0
	ldr	w9, [x29, 16]
	ldr	x8, [x29, 24]
	ldr	w7, [x29, 20]
	ldr	x6, [x29, 32]
	ldr	w5, [x29, 40]
	ldr	x4, [x29, 48]
	ldr	w3, [x29, 44]
	ldr	x2, [x29, 56]
	ldr	w1, [x29, 64]
	ldr	x0, [x29, 72]
	sub	sp, sp, #64
	add	x11, sp, #56
	str	w10, [x11]
	add	x10, sp, #48
	str	x26, [x10]
	add	x10, sp, #40
	str	w25, [x10]
	add	x10, sp, #32
	str	x24, [x10]
	add	x10, sp, #24
	str	w23, [x10]
	add	x10, sp, #16
	str	x20, [x10]
	add	x10, sp, #8
	str	w9, [x10]
	add	x9, sp, #0
	str	x8, [x9]
	bl	consume
	str	x0, [x29, 80]
	add	sp, sp, #64
	mov	w1, #8
	mov	x0, x19
	bl	makel
	str	x0, [x29, 72]
	mov	w0, #8
	bl	makew
	str	w0, [x29, 64]
	movz	w1, #9
	mov	x0, x19
	bl	makel
	str	x0, [x29, 56]
	movz	w0, #9
	bl	makew
	str	w0, [x29, 44]
	movz	w1, #10
	mov	x0, x19
	bl	makel
	str	x0, [x29, 48]
	movz	w0, #10
	bl	makew
	str	w0, [x29, 40]
	movz	w1, #11
	mov	x0, x19
	bl	makel
	str	x0, [x29, 32]
	movz	w0, #11
	bl	makew
	str	w0, [x29, 20]
	mov	w1, #12
	mov	x0, x19
	bl	makel
	str	x0, [x29, 24]
	mov	w0, #12
	bl	makew
	str	w0, [x29, 16]
	movz	w1, #13
	mov	x0, x19
	bl	makel
	mov	x24, x0
	movz	w0, #13
	bl	makew
	mov	w25, w0
	mov	w1, #14
	mov	x0, x19
	bl	makel
	mov	x26, x0
	mov	w0, #14
	bl	makew
	mov	w27, w0
	mov	w1, #15
	mov	x0, x19
	bl	makel
	mov	x28, x0
	mov	w0, #15
	bl	makew
	mov	w10, w0
	ldr	w9, [x29, 16]
	ldr	x8, [x29, 24]
	ldr	w7, [x29, 20]
	ldr	x6, [x29, 32]
	ldr	w5, [x29, 40]
	ldr	x4, [x29, 48]
	ldr	w3, [x29, 44]
	ldr	x2, [x29, 56]
	ldr	w1, [x29, 64]
	ldr	x0, [x29, 72]
	ldr	x23, [x29, 80]
	ldr	w20, [x29, 68]
	sub	sp, sp, #64
	add	x11, sp, #56
	str	w10, [x11]
	add	x10, sp, #48
	str	x28, [x10]
	add	x10, sp, #40
	str	w27, [x10]
	add	x10, sp, #32
	str	x26, [x10]
	add	x10, sp, #24
	str	w25, [x10]
	add	x10, sp, #16
	str	x24, [x10]
	add	x10, sp, #8
	str	w9, [x10]
	add	x9, sp, #0
	str	x8, [x9]
	bl	consume
	add	sp, sp, #64
	add	x0, x23, x0
	add	x23, x22, x0
	add	w21, w21, #1
	cmp	w21, w20
	bcc	.L1
	add	x0, x22, x0
	ldp	x20, x19, [x29, #160]
	ldp	x22, x21, [x29, #144]
	ldp	x24, x23, [x29, #128]
	ldp	x26, x25, [x29, #112]
	ldp	x28, x27, [x29, #96]
	ldp	x29, x30, [sp], 176
	ret
.type spill_lifetimes, @function
.size spill_lifetimes, .-spill_lifetimes
/* end function spill_lifetimes */

.section .note.GNU-stack,"",@progbits
