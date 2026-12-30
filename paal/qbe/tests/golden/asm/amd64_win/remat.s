.text
.balign 16
.globl remat
remat:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %rsi
	pushq %rdi
	movl %r8d, %edi
	movl %edx, %r14d
	movq %rcx, %rsi
	leaq 8(%rsi), %r13
	leaq -8(%rsi), %rbx
	subq $64, %rsp
	movq %rsp, %rax
	leaq -8(%rsi), %rdx
	movq %rdx, 56(%rax)
	leaq 8(%rsi), %rcx
	movq %rcx, 48(%rax)
	movq %rsi, 40(%rax)
	movq %rdx, 32(%rax)
	movq %rcx, %r9
	movq %rsi, %r8
	callq sum8
	movq %rax, %r12
	subq $-64, %rsp
	testl %r14d, %r14d
	jnz Lbb2
	movq %rbx, %r13
	subq $64, %rsp
	movq %rsp, %rax
	movq %rsi, 56(%rax)
	leaq 8(%rsi), %rcx
	movq %rcx, 48(%rax)
	leaq -8(%rsi), %r8
	movq %r8, 40(%rax)
	movq %rsi, 32(%rax)
	movq %rcx, %r9
	movq %rsi, %rdx
	callq sum8
	subq $-64, %rsp
	jmp Lbb3
Lbb2:
	subq $64, %rsp
	movq %rsp, %rax
	leaq 8(%rsi), %rdx
	movq %rdx, 56(%rax)
	leaq -8(%rsi), %rcx
	movq %rcx, 48(%rax)
	movq %rsi, 40(%rax)
	movq %rdx, 32(%rax)
	movq %rcx, %r9
	movq %rsi, %r8
	callq sum8
	subq $-64, %rsp
Lbb3:
	addq %rax, %r12
	xorl %ebx, %ebx
Lbb4:
	subq $64, %rsp
	movq %rsp, %rax
	movq %r13, 56(%rax)
	movq %rsi, 48(%rax)
	leaq -8(%rsi), %r8
	movq %r8, 40(%rax)
	leaq 8(%rsi), %rdx
	movq %rdx, 32(%rax)
	movq %rsi, %r9
	movq %rsi, %rcx
	callq sum8
	subq $-64, %rsp
	addq %rax, %r12
	addl $1, %ebx
	cmpl %edi, %ebx
	jb Lbb4
	movq %r12, %rsi
	movq %rsi, %rax
	popq %rdi
	popq %rsi
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	leave
	ret
/* end function remat */

