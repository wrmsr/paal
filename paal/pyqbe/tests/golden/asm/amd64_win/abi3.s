.data
.balign 8
z:
	.int 0
/* end data */

.text
.balign 16
.globl test
test:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $40, %rsp
	pushq %rsi
	movl z(%rip), %eax
	movl %eax, %esi
	addl %eax, %esi
	movslq %esi, %rax
	movq $4, -16(%rbp)
	movl $5, -4(%rbp)
	leaq F(%rip), %rcx
	addq %rcx, %rax
	subq $48, %rsp
	movq %rsp, %rdx
	movq $6, 40(%rdx)
	leaq -32(%rbp), %rcx
	movq %rcx, 32(%rdx)
	movq -16(%rbp), %rcx
	movq %rcx, -32(%rbp)
	movq -8(%rbp), %rcx
	movq %rcx, -24(%rbp)
	movl $3, %r9d
	movl $2, %r8d
	movl $1, %edx
	movl %esi, %ecx
	callq *%rax
	subq $-48, %rsp
	addl %esi, %eax
	movl %eax, a(%rip)
	popq %rsi
	leave
	ret
/* end function test */

