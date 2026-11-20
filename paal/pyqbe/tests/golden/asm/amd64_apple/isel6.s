.text
.balign 16
.globl _main
_main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq %rsp, %rax
	movq $9223372036854775807, %rcx
	movq %rcx, 16(%rax)
	movq $8, 8(%rax)
	movq $7, 0(%rax)
	movl $6, %r9d
	movl $5, %r8d
	movl $4, %ecx
	movl $3, %edx
	movl $2, %esi
	movl $1, %edi
	callq _myfunc
	subq $-32, %rsp
	xorl %eax, %eax
	leave
	ret
/* end function main */

