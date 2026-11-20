.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $80, %rsp
	movq %rsp, %rax
	movq $9223372036854775807, %rcx
	movq %rcx, 64(%rax)
	movq $8, 56(%rax)
	movq $7, 48(%rax)
	movq $6, 40(%rax)
	movq $5, 32(%rax)
	movl $4, %r9d
	movl $3, %r8d
	movl $2, %edx
	movl $1, %ecx
	callq myfunc
	subq $-80, %rsp
	xorl %eax, %eax
	leave
	ret
/* end function main */

