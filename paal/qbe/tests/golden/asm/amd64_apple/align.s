.text
.balign 16
.globl _test
_test:
	endbr64
	subq $24, %rsp
	leaq 0(%rsp), %rax
	addq $8, %rax
	movl %eax, %ecx
	sarl $3, %ecx
	shrl $28, %ecx
	addl %eax, %ecx
	andl $4294967280, %ecx
	subl %ecx, %eax
	movl %eax, 8(%rsp)
	movl %eax, _a(%rip)
	addq $24, %rsp
	ret
/* end function test */

