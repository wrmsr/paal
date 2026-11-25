.text
.balign 16
.globl test
test:
	endbr64
	testl %ecx, %ecx
	movl $0, %ecx
	movl $1, %eax
	cmovz %ecx, %eax
	ret
/* end function test */

