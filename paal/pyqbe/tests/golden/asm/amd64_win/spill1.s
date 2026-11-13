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
	movl %ecx, %r14d
	movl $0, 80(%rsp)
	movl $0, 84(%rsp)
	movl $0, 88(%rsp)
	movl $0, 92(%rsp)
	movl $0, %r13d
	movl $0, %r12d
	movl $0, %ebx
	movl $0, %r11d
	movl $0, %r10d
	movl $0, %r9d
	movl $0, %r8d
	movl $0, %edi
	movl $0, %esi
	movl $0, %edx
	movl $0, %ecx
	movl $0, %eax
Lbb2:
	addl $1, %eax
	addl $2, %ecx
	addl $3, %edx
	addl $4, %esi
	addl $5, %edi
	addl $6, %r8d
	addl $7, %r9d
	addl $8, %r10d
	addl $9, %r11d
	addl $10, %ebx
	addl $11, %r12d
	addl $12, %r13d
	movl 92(%rsp), %r15d
	addl $13, %r15d
	movl %r15d, 76(%rsp)
	movl 88(%rsp), %r15d
	addl $14, %r15d
	movl %r15d, 60(%rsp)
	movl 84(%rsp), %r15d
	addl $15, %r15d
	movl %r15d, 64(%rsp)
	movl 80(%rsp), %r15d
	addl $16, %r15d
	movl %r15d, 68(%rsp)
	subl $1, %r14d
	movl %r14d, 72(%rsp)
	movl 60(%rsp), %r15d
	movl 76(%rsp), %r14d
	jz Lbb4
	movss 68(%rsp), %xmm15
	movss %xmm15, 80(%rsp)
	movss 64(%rsp), %xmm15
	movss %xmm15, 84(%rsp)
	movl %r15d, 88(%rsp)
	movl %r14d, 92(%rsp)
	movl 72(%rsp), %r14d
	jmp Lbb2
Lbb4:
	addl %ecx, %eax
	movl %eax, 56(%rsp)
	movl 68(%rsp), %r15d
	movl 64(%rsp), %eax
	movl 60(%rsp), %ecx
	addl 56(%rsp), %edx
	addl %esi, %edx
	addl %edi, %edx
	addl %r8d, %edx
	addl %r9d, %edx
	addl %r10d, %edx
	addl %r11d, %edx
	addl %ebx, %edx
	addl %r12d, %edx
	addl %r13d, %edx
	addl %r14d, %edx
	addl %edx, %ecx
	addl %ecx, %eax
	addl %r15d, %eax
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

