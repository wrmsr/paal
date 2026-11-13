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
	pushq %rsi
	pushq %rdi
	movq %r8, 56(%rsp)
	movq %rdx, %rax
	movq (%rcx), %rdx
	andq $3, %rdx
	cmpq $1, %rdx
	setnz %sil
	movzbl %sil, %esi
	cmpl $0, %esi
	setnz %sil
	movzbq %sil, %rsi
	movq %rsi, 64(%rsp)
	cmpq $3, %rdx
	setnz %dl
	movzbl %dl, %edx
	movl %edx, 72(%rsp)
	movq (%rax), %rax
	addq %rax, %rsi
	movq %rsi, (%rcx)
	addl $7, %edx
	movl %edx, (%rcx)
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
Lbb2:
	movq %r13, 80(%rsp)
	cmpq 56(%rsp), %r13
	jge Lbb5
	movq 80(%rsp), %r13
	addq $1, %r13
	movq %r13, 80(%rsp)
	movq %rax, %r13
	addq %r14, %r13
	movq %r13, 88(%rsp)
	addq %rdx, %rax
	movq %rax, 96(%rsp)
	movq 80(%rsp), %rax
	addq %rcx, %rdx
	movq %rdx, 80(%rsp)
	movq %rcx, %rdx
	movq 88(%rsp), %rcx
	addq %rsi, %rdx
	movq %rdx, 88(%rsp)
	movq 96(%rsp), %rdx
	addq %rdi, %rsi
	movq %rsi, 96(%rsp)
	movq 80(%rsp), %rsi
	addq %r8, %rdi
	movq %rdi, 80(%rsp)
	movq 88(%rsp), %rdi
	addq %r9, %r8
	movq %r8, 88(%rsp)
	movq 96(%rsp), %r8
	addq %r10, %r9
	movq %r9, 96(%rsp)
	movq 80(%rsp), %r9
	addq %r11, %r10
	movq %r10, 80(%rsp)
	movq 88(%rsp), %r10
	addq %rbx, %r11
	movq %r11, 88(%rsp)
	movq 96(%rsp), %r11
	movq %rbx, %r13
	addq %r12, %r13
	movq %r13, 96(%rsp)
	movq 80(%rsp), %rbx
	addq %r15, %r12
	movq %r12, 80(%rsp)
	movq 96(%rsp), %r13
	movq 88(%rsp), %r12
	addq %r14, %r15
	movq 80(%rsp), %r14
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
	jmp Lbb2
Lbb5:
	movq %rdx, %r13
	movq %rcx, %rdx
	movq 64(%rsp), %rcx
	imulq %rax, %rcx
	movq %rcx, 56(%rsp)
	movl 72(%rsp), %ecx
	addq 56(%rsp), %r13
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
	popq %rdi
	popq %rsi
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	addq $48, %rsp
	ret
/* end function f */

