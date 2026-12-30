.text
.balign 16
.globl test
test:
	endbr64
	cmpl $1, %edi
	movl $0, %eax
	seta %al
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
