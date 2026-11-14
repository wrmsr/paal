.text
.balign 16
.globl test
test:
	endbr64
	leal (%rcx, %rdx, 1), %eax
	ret
/* end function test */

