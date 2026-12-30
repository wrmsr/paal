.text
.balign 16
.globl test
test:
	endbr64
	cmpl $1, %ecx
	movl $0, %eax
	seta %al
	ret
/* end function test */

