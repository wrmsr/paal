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
	pushq %r14
	pushq %r15
	movl %edx, %r12d
	movl %esi, %r13d
	movq %rdi, %rbx
	leaq 8(%rbx), %r15
	movq %rbx, %r14
	subq $8, %r14
	subq $16, %rsp
	movq %rsp, %rax
	movq %rbx, %rsi
	subq $8, %rsi
	movq %rsi, 8(%rax)
	leaq 8(%rbx), %rdi
	movq %rdi, 0(%rax)
	movq %rbx, %r9
	movq %rsi, %r8
	movq %rdi, %rcx
	movq %rbx, %rdx
	callq sum8
	movl %r13d, %esi
	movq %rax, %r13
	subq $-16, %rsp
	cmpl $0, %esi
	jnz .Lbb3
	movq %r14, %r15
	subq $16, %rsp
	movq %rsp, %rax
	movq %rbx, 8(%rax)
	leaq 8(%rbx), %rdi
	movq %rdi, 0(%rax)
	movq %rbx, %rdx
	subq $8, %rdx
	movq %rdx, %r9
	movq %rbx, %r8
	movq %rdi, %rcx
	movq %rbx, %rsi
	callq sum8
	subq $-16, %rsp
	jmp .Lbb4
.Lbb3:
	subq $16, %rsp
	movq %rsp, %rax
	leaq 8(%rbx), %rsi
	movq %rsi, 8(%rax)
	movq %rbx, %rdi
	subq $8, %rdi
	movq %rdi, 0(%rax)
	movq %rbx, %r9
	movq %rsi, %r8
	movq %rdi, %rcx
	movq %rbx, %rdx
	callq sum8
	subq $-16, %rsp
.Lbb4:
	leaq (%r13, %rax, 1), %r14
	movl $0, %r13d
.p2align 4
.Lbb6:
	subq $16, %rsp
	movq %rsp, %rax
	movq %r15, 8(%rax)
	movq %rbx, 0(%rax)
	movq %rbx, %rdx
	subq $8, %rdx
	leaq 8(%rbx), %rsi
	movq %rdx, %r9
	movq %rsi, %r8
	movq %rbx, %rcx
	movq %rbx, %rdi
	callq sum8
	movq %r15, %rcx
	subq $-16, %rsp
	leaq (%r14, %rax, 1), %r15
	addl $1, %r13d
	cmpl %r12d, %r13d
	jae .Lbb8
	movq %r15, %r14
	movq %rcx, %r15
	jmp .Lbb6
.Lbb8:
	addq %r14, %rax
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	leave
	ret
.type remat, @function
.size remat, .-remat
/* end function remat */

.section .note.GNU-stack,"",@progbits
