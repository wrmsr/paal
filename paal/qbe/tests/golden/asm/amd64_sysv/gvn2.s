.text
.balign 16
.globl test
test:
	endbr64
	testl %edi, %edi
	movl $0, %ecx
	movl $1, %eax
	cmovz %ecx, %eax
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
