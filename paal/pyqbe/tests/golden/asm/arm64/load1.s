.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	str	wzr, [x29, 24]
	cbnz	w0, .L2
	add	x1, x29, #28
	b	.L3
.L2:
	add	x1, x29, #24
.L3:
	mov	w0, #1
	str	w0, [x1]
	ldr	w0, [x29, 24]
	ldp	x29, x30, [sp], 32
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
