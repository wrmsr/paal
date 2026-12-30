.text
.balign 16
.globl f
f:
	hint	#34
	movz	x1, #42
.L1:
	sub	x0, x0, #1
	cbnz	w1, .L4
	cbz	w0, .L6
	mov	x1, x0
	b	.L1
.L4:
	cbz	w0, .L6
	mov	x1, x0
	b	.L1
.L6:
	mov	x0, x1
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
