.text
.balign 16
.globl test
test:
	endbr64
	cmpl $1, %edi
	seta %cl
	movzbl %cl, %ecx
	movl $1, %eax
	cmovbe %ecx, %eax
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
