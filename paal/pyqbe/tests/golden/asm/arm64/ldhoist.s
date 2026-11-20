.text
.balign 16
.globl f
f:
	hint	#34
	movz	w2, #0
.L1:
	sub	w0, w0, #1
	tbnz	w0, #31, .L3
	ldr	w2, [x1]
	b	.L1
.L3:
	mov	w0, w2
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
