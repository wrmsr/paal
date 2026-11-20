.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	movz	x0, #77
	str	x0, [x29, 16]
	ldr	x0, [x29, 16]
	str	x0, [x8]
	ldr	x0, [x29, 24]
	str	x0, [x8, #8]
	add	x0, x29, #16
	add	x0, x0, #16
	ldr	x0, [x0]
	str	x0, [x8, #16]
	add	x0, x29, #16
	add	x0, x0, #24
	ldr	x0, [x0]
	str	x0, [x8, #24]
	ldp	x29, x30, [sp], 32
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
