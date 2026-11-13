.text
.balign 16
.globl test
test:
	endbr64
	movl %edi, %eax
	addl %esi, %eax
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
