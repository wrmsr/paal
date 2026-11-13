.text
.balign 16
.globl f
f:
	endbr64
	movl $0, %eax
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
