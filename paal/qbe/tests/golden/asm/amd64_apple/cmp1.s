.text
.balign 16
.globl _test
_test:
	endbr64
	cmpl $1, %edi
	seta %cl
	movzbl %cl, %ecx
	movl $1, %eax
	cmovbe %ecx, %eax
	ret
/* end function test */

