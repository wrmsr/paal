.text
.balign 16
.globl f
f:
	endbr64
	subq $144, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %r15
	movq %rdx, 64(%rsp)
	movq (%rdi), %rax
	andq $3, %rax
	cmpq $1, %rax
	setnz %cl
	movzbl %cl, %ecx
	cmpl $0, %ecx
	setnz %dl
	movzbq %dl, %rdx
	movq %rdx, 48(%rsp)
	cmpq $3, %rax
	setnz %cl
	movzbl %cl, %ecx
	movl %ecx, 56(%rsp)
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
	movl $0, %r13d
.p2align 4
.Lbb2:
	movq %r13, 176(%rsp)
	cmpq 64(%rsp), %r13
	jge .Lbb5
	movq 176(%rsp), %r13
	addq $1, %r13
	movq %r13, 168(%rsp)
	movq %rax, %r13
	addq %r14, %r13
	movq %r13, 160(%rsp)
	addq %rdx, %rax
	movq %rax, 152(%rsp)
	movq 168(%rsp), %rax
	addq %rcx, %rdx
	movq %rdx, 144(%rsp)
	movq %rcx, %rdx
	movq 160(%rsp), %rcx
	addq %rsi, %rdx
	movq %rdx, 136(%rsp)
	movq 152(%rsp), %rdx
	addq %rdi, %rsi
	movq %rsi, 128(%rsp)
	movq 144(%rsp), %rsi
	addq %r8, %rdi
	movq %rdi, 120(%rsp)
	movq 136(%rsp), %rdi
	addq %r9, %r8
	movq %r8, 112(%rsp)
	movq 128(%rsp), %r8
	addq %r10, %r9
	movq %r9, 104(%rsp)
	movq 120(%rsp), %r9
	addq %r11, %r10
	movq %r10, 96(%rsp)
	movq 112(%rsp), %r10
	addq %rbx, %r11
	movq %r11, 80(%rsp)
	movq 104(%rsp), %r11
	movq %rbx, %r13
	addq %r12, %r13
	movq %r13, 88(%rsp)
	movq 96(%rsp), %rbx
	addq %r15, %r12
	movq %r12, 72(%rsp)
	movq 88(%rsp), %r13
	movq 80(%rsp), %r12
	addq %r14, %r15
	movq 72(%rsp), %r14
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
	jmp .Lbb2
.Lbb5:
	movq %rdx, %r13
	movq %rcx, %rdx
	movq 48(%rsp), %rcx
	imulq %rax, %rcx
	movq %rcx, 40(%rsp)
	movl 56(%rsp), %ecx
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
	addq $144, %rsp
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
