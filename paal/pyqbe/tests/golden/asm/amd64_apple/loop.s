.text
.balign 16
.globl _test
_test:
	endbr64
	movl $100, %ecx
	xorl %eax, %eax
.p2align 4
Lbb1:
	addl %ecx, %eax
	subl $1, %ecx
	jnz Lbb1
	movl %eax, _a(%rip)
	ret
/* end function test */

