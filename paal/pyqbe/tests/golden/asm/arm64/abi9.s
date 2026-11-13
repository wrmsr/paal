.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	add	x1, x29, #16
	mov	x0, #77
	str	x0, [x1]
	mov	x1, #0
	add	x0, x29, #16
	add	x0, x0, x1
	ldr	x0, [x0]
	mov	x1, #0
	add	x1, x8, x1
	str	x0, [x1]
	mov	x1, #8
	add	x0, x29, #16
	add	x0, x0, x1
	ldr	x0, [x0]
	mov	x1, #8
	add	x1, x8, x1
	str	x0, [x1]
	mov	x1, #16
	add	x0, x29, #16
	add	x0, x0, x1
	ldr	x0, [x0]
	mov	x1, #16
	add	x1, x8, x1
	str	x0, [x1]
	mov	x1, #24
	add	x0, x29, #16
	add	x0, x0, x1
	ldr	x0, [x0]
	mov	x1, #24
	add	x1, x8, x1
	str	x0, [x1]
	ldp	x29, x30, [sp], 32
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
