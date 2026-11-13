.text
.balign 16
.globl test
test:
	endbr64
	movl %ecx, %eax
	addl %edx, %eax
	ret
/* end function test */

