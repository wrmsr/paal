.text
.balign 16
.globl f
f:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	w0, #-128
	str	w0, [x29, 44]
	mov	w0, #-56
	str	w0, [x29, 40]
	add	x0, x29, #48
	add	x1, x0, #192
	str	x1, [x29, 32]
	add	x1, x0, #64
	add	x0, x0, #192
	stp	x0, x1, [x29, #16]
	ldrsw	x1, [x29, 40]
	tbnz	w1, #31, .L2
	ldr	x0, [x29, 16]
	add	x1, x0, #8
	str	x1, [x29, 16]
	b	.L3
.L2:
	ldr	x0, [x29, 24]
	add	x0, x0, x1
	add	w1, w1, #8
	str	w1, [x29, 40]
.L3:
	ldrsw	x1, [x29, 44]
	tbnz	w1, #31, .L5
	ldr	x0, [x29, 16]
	add	x1, x0, #8
	str	x1, [x29, 16]
	ldr	d0, [x0]
	ldp	x29, x30, [sp], 240
	ret
.L5:
	ldr	x0, [x29, 32]
	add	x0, x0, x1
	add	w1, w1, #16
	str	w1, [x29, 44]
.L6:
	ldr	d0, [x0]
	ldp	x29, x30, [sp], 240
	ret
.type f, @function
.size f, .-f
/* end function f */

.text
.balign 16
.globl g
g:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	w1, #-128
	str	w1, [x29, 44]
	mov	w1, #-56
	str	w1, [x29, 40]
	add	x1, x29, #48
	add	x2, x1, #192
	str	x2, [x29, 32]
	add	x2, x1, #64
	add	x1, x1, #192
	stp	x1, x2, [x29, #16]
	add	x1, x29, #16
	bl	print
	ldp	x29, x30, [sp], 240
	ret
.type g, @function
.size g, .-g
/* end function g */

.section .note.GNU-stack,"",@progbits
