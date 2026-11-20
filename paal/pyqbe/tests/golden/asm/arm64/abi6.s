.data
.balign 8
dfmt:
	.ascii "double: %g\n"
	.byte 0
/* end data */

.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -64]!
	mov	x29, sp
	stp	d9, d8, [x29, #48]
	ldr	d8, [x29, 80]
	fmov	d9, d6
	str	s5, [x29, 40]
	str	s4, [x29, 36]
	str	s3, [x29, 32]
	str	s2, [x29, 24]
	str	s1, [x29, 20]
	str	s0, [x29, 16]
	ldr	s2, [x29, 24]
	ldr	s1, [x29, 20]
	ldr	s0, [x29, 16]
	bl	phfa3
	ldr	s2, [x29, 40]
	ldr	s1, [x29, 36]
	ldr	s0, [x29, 32]
	bl	phfa3
	add	x0, x29, #64
	add	x0, x0, #8
	ldr	s2, [x0]
	add	x0, x29, #64
	add	x0, x0, #4
	ldr	s1, [x0]
	add	x0, x29, #64
	add	x0, x0, #0
	ldr	s0, [x0]
	bl	phfa3
	fmov	d0, d9
	adrp	x0, dfmt
	add	x0, x0, #:lo12:dfmt
	bl	printf
	fmov	d0, d8
	adrp	x0, dfmt
	add	x0, x0, #:lo12:dfmt
	bl	printf
	ldp	d9, d8, [x29, #48]
	ldp	x29, x30, [sp], 64
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
