.text
.balign 16
.globl _test
_test:
	endbr64
	cmpl $0, %edi
	movl $0, %ecx
	movl $1, %eax
	cmovz %ecx, %eax
	ret
/* end function test */

