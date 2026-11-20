.text
.balign 16
.globl f
f:
	endbr64
	subq $48, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %r15
	movq %rdx, 64(%rsp)
	movq (%rdi), %rax
	andl $3, %eax
	cmpq $1, %rax
	setnz %cl
	movzbl %cl, %ecx
	testl %ecx, %ecx
	setnz %dl
	movzbl %dl, %edx
	movq %rdx, 72(%rsp)
	cmpq $3, %rax
	setnz %cl
	movzbl %cl, %ecx
	movl %ecx, 80(%rsp)
	movq (%rsi), %rax
	addq %rax, %rdx
	movq %rdx, (%rdi)
	addl $7, %ecx
	movl %ecx, (%rdi)
	movq %rax, %r14
	movq %rax, %r15
	movq %rax, %r12
	movq %rax, %rbx
	movq %rax, %r11
	movq %rax, %r10
	movq %rax, %r9
	movq %rax, %r8
	movq %rax, %rdi
	movq %rax, %rsi
	movq %rax, %rcx
	movq %rax, %rdx
	xorl %r13d, %r13d
.p2align 4
.Lbb1:
	movq %r13, 40(%rsp)
	cmpq 64(%rsp), %r13
	jge .Lbb3
	movq 40(%rsp), %r13
	addq $1, %r13
	movq %r13, 40(%rsp)
	leaq (%rax, %r14, 1), %r13
	movq %r13, 48(%rsp)
	addq %rdx, %rax
	movq %rax, 56(%rsp)
	movq 40(%rsp), %rax
	addq %rcx, %rdx
	movq %rdx, 40(%rsp)
	movq %rcx, %rdx
	movq 48(%rsp), %rcx
	addq %rsi, %rdx
	movq %rdx, 48(%rsp)
	movq 56(%rsp), %rdx
	addq %rdi, %rsi
	movq %rsi, 56(%rsp)
	movq 40(%rsp), %rsi
	addq %r8, %rdi
	movq %rdi, 40(%rsp)
	movq 48(%rsp), %rdi
	addq %r9, %r8
	movq %r8, 48(%rsp)
	movq 56(%rsp), %r8
	addq %r10, %r9
	movq %r9, 56(%rsp)
	movq 40(%rsp), %r9
	addq %r11, %r10
	movq %r10, 40(%rsp)
	movq 48(%rsp), %r10
	addq %rbx, %r11
	movq %r11, 48(%rsp)
	movq 56(%rsp), %r11
	leaq (%rbx, %r12, 1), %r13
	movq %r13, 56(%rsp)
	movq 40(%rsp), %rbx
	addq %r15, %r12
	movq %r12, 40(%rsp)
	movq 56(%rsp), %r13
	movq 48(%rsp), %r12
	addq %r14, %r15
	movq 40(%rsp), %r14
	xchgq %r15, %r14
	xchgq %rcx, %rax
	xchgq %rsi, %rcx
	xchgq %rdi, %rsi
	xchgq %r8, %rdi
	xchgq %r9, %r8
	xchgq %r10, %r9
	xchgq %r11, %r10
	xchgq %rbx, %r11
	xchgq %r12, %rbx
	xchgq %r13, %r12
	jmp .Lbb1
.Lbb3:
	movq %rdx, %r13
	movq %rcx, %rdx
	movq 72(%rsp), %rcx
	imulq %rax, %rcx
	movq %rcx, 40(%rsp)
	movl 80(%rsp), %ecx
	addq 40(%rsp), %r13
	addq %r13, %rdx
	addq %rsi, %rdx
	addq %rdi, %rdx
	addq %r8, %rdx
	addq %r9, %rdx
	addq %r10, %rdx
	addq %r11, %rdx
	addq %rbx, %rdx
	addq %r12, %rdx
	addq %r15, %rdx
	addq %r14, %rdx
	addq %rdx, %rax
	addl $1, %ecx
	movl %ecx, %ecx
	addq %rcx, %rax
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	addq $48, %rsp
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
