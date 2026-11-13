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
	movq %rdi, %r14
	addq $8, %r14
	movq %rdi, %r12
	subq $8, %r12
	subq $16, %rsp
	movq %rsp, %rax
	movl %esi, %r13d
	movq %rdi, %rsi
	subq $8, %rsi
	movq %rsi, 8(%rax)
	movq %rdi, %rbx
	addq $8, %rdi
	movq %rdi, 0(%rax)
	movq %rbx, %r9
	movq %rsi, %r8
	movq %rdi, %rcx
	movl %edx, %r15d
	movq %rbx, %rdx
	callq sum8
	movl %r15d, %edx
	movl %r13d, %esi
	movq %rbx, %rdi
	movq %rax, %rbx
	subq $-16, %rsp
	cmpl $0, %esi
	jnz .Lbb3
	movq %r12, %r14
	subq $16, %rsp
	movq %rsp, %rax
	movq %rdi, 8(%rax)
	movq %rdi, %r12
	addq $8, %rdi
	movq %rdi, 0(%rax)
	movl %edx, %r13d
	movq %r12, %rdx
	subq $8, %rdx
	movq %rdx, %r9
	movq %r12, %r8
	movq %rdi, %rcx
	movq %r12, %rsi
	callq sum8
	movl %r13d, %edx
	movq %r12, %rdi
	subq $-16, %rsp
	jmp .Lbb4
.Lbb3:
	subq $16, %rsp
	movq %rsp, %rax
	movq %rdi, %rsi
	addq $8, %rsi
	movq %rsi, 8(%rax)
	movq %rdi, %r12
	subq $8, %rdi
	movq %rdi, 0(%rax)
	movq %r12, %r9
	movq %rsi, %r8
	movq %rdi, %rcx
	movl %edx, %r13d
	movq %r12, %rdx
	callq sum8
	movl %r13d, %edx
	movq %r12, %rdi
	subq $-16, %rsp
.Lbb4:
	movq %rbx, %r12
	addq %rax, %r12
	movl $0, %ebx
.p2align 4
.Lbb6:
	subq $16, %rsp
	movq %rsp, %rax
	movq %r14, 8(%rax)
	movq %rdi, 0(%rax)
	movl %edx, %r15d
	movq %rdi, %rdx
	subq $8, %rdx
	movq %rdi, %rsi
	addq $8, %rsi
	movq %rdx, %r9
	movq %rsi, %r8
	movq %rdi, %rcx
	movq %rdi, %r13
	callq sum8
	movl %r15d, %edx
	movq %r13, %rdi
	subq $-16, %rsp
	movq %r12, %r13
	addq %rax, %r13
	addl $1, %ebx
	cmpl %edx, %ebx
	jae .Lbb8
	movq %r13, %r12
	jmp .Lbb6
.Lbb8:
	addq %r12, %rax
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
