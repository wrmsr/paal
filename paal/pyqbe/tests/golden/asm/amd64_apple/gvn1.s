.text
.balign 16
.globl _test
_test:
	endbr64
	leal (%rdi, %rsi, 1), %eax
	ret
/* end function test */

