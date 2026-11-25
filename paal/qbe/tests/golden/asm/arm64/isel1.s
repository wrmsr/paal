.text
.balign 16
.globl f
f:
	hint	#34
	lsl	x0, x0, #3
	adrp	x2, a
	add	x2, x2, #:lo12:a
	add	x0, x0, x2
	lsl	x1, x1, #2
	add	x0, x0, x1
	ldr	w0, [x0]
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
