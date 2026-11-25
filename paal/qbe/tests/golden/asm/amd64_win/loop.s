.text
.balign 16
.globl test
test:
	endbr64
	movl $100, %ecx
	xorl %eax, %eax
Lbb1:
	addl %ecx, %eax
	subl $1, %ecx
	jnz Lbb1
	movl %eax, a(%rip)
	ret
/* end function test */

