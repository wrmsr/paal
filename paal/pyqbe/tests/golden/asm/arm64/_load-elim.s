.text
.balign 16
.globl f
f:
	hint	#34
	movz	w0, #0
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
