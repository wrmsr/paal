.text
.balign 16
.globl f
f:
	hint	#34
	lsl	x0, x0, #3
	adrp	x2, a
	add	x2, x2, #:lo12:a
	add	x0, x0, x2
	ldr	w0, [x0, x1, lsl #2]
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
