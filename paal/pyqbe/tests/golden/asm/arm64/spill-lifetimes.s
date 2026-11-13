.text
.balign 16
.globl spill_lifetimes
spill_lifetimes:
	hint	#34
	stp	x29, x30, [sp, -176]!
	mov	x29, sp
	str	x19, [x29, 168]
	str	x20, [x29, 160]
	str	x21, [x29, 152]
	str	x22, [x29, 144]
	str	x23, [x29, 136]
	str	x24, [x29, 128]
	str	x25, [x29, 120]
	str	x26, [x29, 112]
	str	x27, [x29, 104]
	str	w1, [x29, 16]
	mov	x22, #0
	mov	w19, #0
.L2:
	mov	x20, x22
	mov	w1, #0
	mov	x21, x0
	bl	makel
	str	x0, [x29, 24]
	mov	x0, x21
	mov	x21, x0
	mov	w0, #0
	bl	makew
	str	w0, [x29, 20]
	mov	x0, x21
	mov	w1, #1
	mov	x21, x0
	bl	makel
	str	x0, [x29, 32]
	mov	x0, x21
	mov	x21, x0
	mov	w0, #1
	bl	makew
	str	w0, [x29, 40]
	mov	x0, x21
	mov	w1, #2
	mov	x21, x0
	bl	makel
	str	x0, [x29, 48]
	mov	x0, x21
	mov	x21, x0
	mov	w0, #2
	bl	makew
	str	w0, [x29, 44]
	mov	x0, x21
	mov	w1, #3
	mov	x21, x0
	bl	makel
	str	x0, [x29, 56]
	mov	x0, x21
	mov	x21, x0
	mov	w0, #3
	bl	makew
	str	w0, [x29, 64]
	mov	x0, x21
	mov	w1, #4
	mov	x21, x0
	bl	makel
	str	x0, [x29, 72]
	mov	x0, x21
	mov	x21, x0
	mov	w0, #4
	bl	makew
	str	w0, [x29, 68]
	mov	x0, x21
	mov	w1, #5
	mov	x21, x0
	bl	makel
	mov	x22, x0
	mov	x0, x21
	mov	x21, x0
	mov	w0, #5
	bl	makew
	mov	w23, w0
	mov	x0, x21
	mov	w1, #6
	mov	x21, x0
	bl	makel
	mov	x24, x0
	mov	x0, x21
	mov	x21, x0
	mov	w0, #6
	bl	makew
	mov	w25, w0
	mov	x0, x21
	mov	w1, #7
	mov	x21, x0
	bl	makel
	mov	x26, x0
	mov	x0, x21
	mov	x21, x0
	mov	w0, #7
	bl	makew
	mov	w10, w0
	mov	x0, x21
	ldr	w9, [x29, 68]
	ldr	x8, [x29, 72]
	ldr	w7, [x29, 64]
	ldr	x6, [x29, 56]
	ldr	w5, [x29, 44]
	ldr	x4, [x29, 48]
	ldr	w3, [x29, 40]
	ldr	x2, [x29, 32]
	ldr	w1, [x29, 20]
	mov	x21, x0
	ldr	x0, [x29, 24]
	mov	x11, #64
	sub	sp, sp, x11
	mov	x11, #56
	add	x11, sp, x11
	str	w10, [x11]
	mov	x10, #48
	add	x10, sp, x10
	str	x26, [x10]
	mov	x10, #40
	add	x10, sp, x10
	str	w25, [x10]
	mov	x10, #32
	add	x10, sp, x10
	str	x24, [x10]
	mov	x10, #24
	add	x10, sp, x10
	str	w23, [x10]
	mov	x10, #16
	add	x10, sp, x10
	str	x22, [x10]
	mov	x10, #8
	add	x10, sp, x10
	str	w9, [x10]
	mov	x9, #0
	add	x9, sp, x9
	str	x8, [x9]
	bl	consume
	mov	x17, x0
	mov	x0, x21
	mov	x21, x17
	mov	x1, #64
	add	sp, sp, x1
	mov	w1, #8
	mov	x22, x0
	bl	makel
	str	x0, [x29, 24]
	mov	x0, x22
	mov	x22, x0
	mov	w0, #8
	bl	makew
	str	w0, [x29, 20]
	mov	x0, x22
	mov	w1, #9
	mov	x22, x0
	bl	makel
	str	x0, [x29, 32]
	mov	x0, x22
	mov	x22, x0
	mov	w0, #9
	bl	makew
	str	w0, [x29, 40]
	mov	x0, x22
	mov	w1, #10
	mov	x22, x0
	bl	makel
	str	x0, [x29, 48]
	mov	x0, x22
	mov	x22, x0
	mov	w0, #10
	bl	makew
	str	w0, [x29, 44]
	mov	x0, x22
	mov	w1, #11
	mov	x22, x0
	bl	makel
	str	x0, [x29, 56]
	mov	x0, x22
	mov	x22, x0
	mov	w0, #11
	bl	makew
	str	w0, [x29, 64]
	mov	x0, x22
	mov	w1, #12
	mov	x22, x0
	bl	makel
	str	x0, [x29, 72]
	mov	x0, x22
	mov	x22, x0
	mov	w0, #12
	bl	makew
	str	w0, [x29, 68]
	mov	x0, x22
	mov	w1, #13
	mov	x22, x0
	bl	makel
	str	x0, [x29, 80]
	mov	x0, x22
	mov	x22, x0
	mov	w0, #13
	bl	makew
	mov	w24, w0
	mov	x0, x22
	mov	w1, #14
	mov	x22, x0
	bl	makel
	mov	x25, x0
	mov	x0, x22
	mov	x22, x0
	mov	w0, #14
	bl	makew
	mov	w26, w0
	mov	x0, x22
	mov	w1, #15
	mov	x22, x0
	bl	makel
	mov	x27, x0
	mov	x0, x22
	mov	x22, x0
	mov	w0, #15
	bl	makew
	mov	w11, w0
	mov	x0, x22
	ldr	x10, [x29, 80]
	ldr	w9, [x29, 68]
	ldr	x8, [x29, 72]
	ldr	w7, [x29, 64]
	ldr	x6, [x29, 56]
	ldr	w5, [x29, 44]
	ldr	x4, [x29, 48]
	ldr	w3, [x29, 40]
	ldr	x2, [x29, 32]
	ldr	w1, [x29, 20]
	mov	x22, x0
	ldr	x0, [x29, 24]
	ldr	w23, [x29, 16]
	mov	x12, #64
	sub	sp, sp, x12
	mov	x12, #56
	add	x12, sp, x12
	str	w11, [x12]
	mov	x11, #48
	add	x11, sp, x11
	str	x27, [x11]
	mov	x11, #40
	add	x11, sp, x11
	str	w26, [x11]
	mov	x11, #32
	add	x11, sp, x11
	str	x25, [x11]
	mov	x11, #24
	add	x11, sp, x11
	str	w24, [x11]
	mov	x11, #16
	add	x11, sp, x11
	str	x10, [x11]
	mov	x10, #8
	add	x10, sp, x10
	str	w9, [x10]
	mov	x9, #0
	add	x9, sp, x9
	str	x8, [x9]
	bl	consume
	mov	w1, w23
	mov	x2, x0
	mov	x0, x22
	mov	x3, #64
	add	sp, sp, x3
	add	x3, x21, x2
	add	x22, x20, x3
	mov	w4, #1
	add	w19, w19, w4
	cmp	w19, w1
	bcc	.L2
	add	x0, x20, x3
	ldr	x19, [x29, 168]
	ldr	x20, [x29, 160]
	ldr	x21, [x29, 152]
	ldr	x22, [x29, 144]
	ldr	x23, [x29, 136]
	ldr	x24, [x29, 128]
	ldr	x25, [x29, 120]
	ldr	x26, [x29, 112]
	ldr	x27, [x29, 104]
	ldp	x29, x30, [sp], 176
	ret
.type spill_lifetimes, @function
.size spill_lifetimes, .-spill_lifetimes
/* end function spill_lifetimes */

.section .note.GNU-stack,"",@progbits
