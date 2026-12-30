.text
.balign 16
.globl _test
_test:
	endbr64
	cmpl $1, %edi
	movl $0, %eax
	seta %al
	ret
/* end function test */

