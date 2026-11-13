.text
.balign 16
.globl _test
_test:
	endbr64
	movl $100, %ecx
	movl $0, %eax
.p2align 4
Lbb2:
	addl %ecx, %eax
	subl $1, %ecx
	jnz Lbb2
	movl %eax, _a(%rip)
	ret
/* end function test */

