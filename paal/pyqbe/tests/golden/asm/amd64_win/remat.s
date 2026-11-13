.text
.balign 16
.globl remat
remat:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %rsi
	pushq %rdi
	movq %rcx, %r12
	addq $8, %r12
	movq %rcx, %rdi
	subq $8, %rdi
	subq $64, %rsp
	movq %rsp, %rax
	movl %edx, %ebx
	movq %rcx, %rdx
	subq $8, %rdx
	movq %rdx, 56(%rax)
	movq %rcx, %rsi
	addq $8, %rcx
	movq %rcx, 48(%rax)
	movq %rsi, 40(%rax)
	movq %rdx, 32(%rax)
	movq %rcx, %r9
	movl %r8d, %r13d
	movq %rsi, %r8
	callq sum8
	movl %r13d, %r8d
	movl %ebx, %edx
	movq %rsi, %rcx
	movq %rax, %rsi
	subq $-64, %rsp
	cmpl $0, %edx
	jnz Lbb3
	movq %rdi, %r12
	subq $64, %rsp
	movq %rsp, %rax
	movq %rcx, 56(%rax)
	movq %rcx, %rdi
	addq $8, %rcx
	movq %rcx, 48(%rax)
	movl %r8d, %ebx
	movq %rdi, %r8
	subq $8, %r8
	movq %r8, 40(%rax)
	movq %rdi, 32(%rax)
	movq %rcx, %r9
	movq %rdi, %rdx
	callq sum8
	movl %ebx, %r8d
	movq %rdi, %rcx
	subq $-64, %rsp
	jmp Lbb4
Lbb3:
	subq $64, %rsp
	movq %rsp, %rax
	movq %rcx, %rdx
	addq $8, %rdx
	movq %rdx, 56(%rax)
	movq %rcx, %rdi
	subq $8, %rcx
	movq %rcx, 48(%rax)
	movq %rdi, 40(%rax)
	movq %rdx, 32(%rax)
	movq %rcx, %r9
	movl %r8d, %ebx
	movq %rdi, %r8
	callq sum8
	movl %ebx, %r8d
	movq %rdi, %rcx
	subq $-64, %rsp
Lbb4:
	movq %rsi, %rdi
	addq %rax, %rdi
	movl $0, %esi
Lbb6:
	subq $64, %rsp
	movq %rsp, %rax
	movq %r12, 56(%rax)
	movq %rcx, 48(%rax)
	movl %r8d, %r13d
	movq %rcx, %r8
	subq $8, %r8
	movq %r8, 40(%rax)
	movq %rcx, %rdx
	addq $8, %rdx
	movq %rdx, 32(%rax)
	movq %rcx, %r9
	movq %rcx, %rbx
	callq sum8
	movl %r13d, %r8d
	movq %rbx, %rcx
	subq $-64, %rsp
	movq %rdi, %rbx
	addq %rax, %rbx
	addl $1, %esi
	cmpl %r8d, %esi
	jae Lbb8
	movq %rbx, %rdi
	jmp Lbb6
Lbb8:
	addq %rdi, %rax
	popq %rdi
	popq %rsi
	popq %r13
	popq %r12
	popq %rbx
	leave
	ret
/* end function remat */

