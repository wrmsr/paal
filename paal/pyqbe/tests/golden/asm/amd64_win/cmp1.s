.text
.balign 16
.globl test
test:
	endbr64
	cmpl $1, %ecx
	seta %cl
	movzbl %cl, %ecx
	movl $1, %eax
	cmovbe %ecx, %eax
	ret
/* end function test */

