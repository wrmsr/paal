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
	movl %edx, %r13d
	movq %rcx, %rsi
	leaq 8(%rsi), %r14
	movq %rsi, %r12
	subq $8, %r12
	subq $64, %rsp
	movq %rsp, %rax
	movq %rsi, %rdx
	subq $8, %rdx
	movq %rdx, 56(%rax)
	leaq 8(%rsi), %rcx
	movq %rcx, 48(%rax)
	movq %rsi, 40(%rax)
	movq %rdx, 32(%rax)
	movq %rcx, %r9
	movq %rsi, %r8
	callq sum8
	movq %rax, %rbx
	subq $-64, %rsp
	cmpl $0, %r13d
	jnz Lbb3
	movq %r12, %r14
	subq $64, %rsp
	movq %rsp, %rax
	movq %rsi, 56(%rax)
	leaq 8(%rsi), %rcx
	movq %rcx, 48(%rax)
	movq %rsi, %r8
	subq $8, %r8
	movq %r8, 40(%rax)
	movq %rsi, 32(%rax)
	movq %rcx, %r9
	movq %rsi, %rdx
	callq sum8
	subq $-64, %rsp
	jmp Lbb4
Lbb3:
	subq $64, %rsp
	movq %rsp, %rax
	leaq 8(%rsi), %rdx
	movq %rdx, 56(%rax)
	movq %rsi, %rcx
	subq $8, %rcx
	movq %rcx, 48(%rax)
	movq %rsi, 40(%rax)
	movq %rdx, 32(%rax)
	movq %rcx, %r9
	movq %rsi, %r8
	callq sum8
	subq $-64, %rsp
Lbb4:
	leaq (%rbx, %rax, 1), %r12
	movl $0, %ebx
Lbb6:
	subq $64, %rsp
	movq %rsp, %rax
	movq %r14, 56(%rax)
	movq %rsi, 48(%rax)
	movq %rsi, %r8
	subq $8, %r8
	movq %r8, 40(%rax)
	leaq 8(%rsi), %rdx
	movq %rdx, 32(%rax)
	movq %rsi, %r9
	movq %rsi, %rcx
	callq sum8
	subq $-64, %rsp
	leaq (%r12, %rax, 1), %r13
	addl $1, %ebx
	cmpl %edi, %ebx
	jae Lbb8
	movq %r13, %r12
	jmp Lbb6
Lbb8:
	addq %r12, %rax
	popq %rdi
	popq %rsi
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	leave
	ret
/* end function remat */

