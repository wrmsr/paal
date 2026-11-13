.text
.balign 16
.globl _test
_test:
	endbr64
	movl %edi, %eax
	addl %esi, %eax
	ret
/* end function test */

