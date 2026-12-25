.text
.balign 16
.globl _test
_test:
	endbr64
	subq $24, %rsp
	leaq 0(%rsp), %rax
	addq $8, %rax
	movl $16, %ecx
	cltd
	idivl %ecx
	movl %edx, 8(%rsp)
	movl %edx, _a(%rip)
	addq $24, %rsp
	ret
/* end function test */

