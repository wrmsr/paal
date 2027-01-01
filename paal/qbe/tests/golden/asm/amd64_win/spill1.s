.text
.balign 16
.globl f
f:
	endbr64
	subq $32, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %r15
	pushq %rsi
	pushq %rdi
	subq $16, %rsp
	movups %xmm15, (%rsp)
	movl %ecx, %r14d
	movl $0, 84(%rsp)
	movl $0, 80(%rsp)
	movl $0, 72(%rsp)
	movl $0, 76(%rsp)
	xorl %r13d, %r13d
	xorl %r12d, %r12d
	xorl %ebx, %ebx
	xorl %r11d, %r11d
	xorl %r10d, %r10d
	xorl %r9d, %r9d
	xorl %r8d, %r8d
	xorl %edi, %edi
	xorl %esi, %esi
	xorl %edx, %edx
	xorl %ecx, %ecx
	xorl %eax, %eax
Lbb1:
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
	movl 76(%rsp), %r15d
	addl $13, %r15d
	movl %r15d, 92(%rsp)
	movl 72(%rsp), %r15d
	addl $14, %r15d
	movl %r15d, 72(%rsp)
	movl 80(%rsp), %r15d
	addl $15, %r15d
	movl %r15d, 76(%rsp)
	movl 84(%rsp), %r15d
	addl $16, %r15d
	movl %r15d, 80(%rsp)
	subl $1, %r14d
	movl %r14d, 88(%rsp)
	movl 72(%rsp), %r15d
	movl 92(%rsp), %r14d
	jz Lbb3
	movss 80(%rsp), %xmm15
	movss %xmm15, 84(%rsp)
	movss 76(%rsp), %xmm15
	movss %xmm15, 80(%rsp)
	movl %r15d, 72(%rsp)
	movl %r14d, 76(%rsp)
	movl 88(%rsp), %r14d
	jmp Lbb1
Lbb3:
	addl %ecx, %eax
	movl %eax, 84(%rsp)
	movl 80(%rsp), %r15d
	movl 76(%rsp), %eax
	movl 72(%rsp), %ecx
	addl 84(%rsp), %edx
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
	movups (%rsp), %xmm15
	addq $16, %rsp
	popq %rdi
	popq %rsi
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	addq $32, %rsp
	ret
/* end function f */

